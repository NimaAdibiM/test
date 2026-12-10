import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import pandas as pd
from sklearn.linear_model import SGDRegressor

from phase3.contracts import CATS, DATES, KEY, SYN, keyed, raw_features, read_json, read_table
from phase3.evaluation import baselines, metrics, paired, predictions
from phase3.linear import proposals, train_candidate
from phase3.model_input import arm_table, fit, partition, read_label_partition, transform
from phase3.split import optimize
from phase3.synthetic import generate
from phase3.__main__ import main


class MetricsTest(unittest.TestCase):
    def setUp(self):
        rows=[(c,f"p{i}",0.0) for c in CATS for i in range(3 if c==CATS[-1] else 1)]
        self.y=keyed(pd.DataFrame(rows,columns=KEY+["y"]))
        self.pred=predictions(self.y.index,[0,0,0,1.25,1.25,1.25],"validation","ST","r1",SYN)

    def test_micro_macro_rmse_clip_and_undefined(self):
        report=metrics(self.pred,self.y)
        after=report["clipped_prediction"]
        self.assertEqual(after["micro_mae"],0.5)
        self.assertEqual(after["macro_mae"],0.25)
        self.assertAlmostEqual(after["pooled"]["rmse"],np.sqrt(.5))
        self.assertEqual(after["pooled"]["signed_error"],.5)
        self.assertEqual(report["outside_fraction"],.5)
        self.assertEqual(report["raw_prediction"]["micro_mae"],.625)
        self.assertIsNone(after["pooled"]["r2"])
        self.assertEqual(after["by_category"][CATS[0]]["r2_reason"],"fewer_than_two")
        self.assertEqual(after["by_category"][CATS[-1]]["r2_reason"],"constant_target")
        self.assertIsNone(metrics(self.pred.iloc[1:],self.y.iloc[1:])["clipped_prediction"]["macro_mae"])
        raw=predictions(self.y.index,[-.2,.135,0,0,0,2],"validation","B2","x",SYN)
        self.assertEqual(list(raw.clipped_prediction),[0,.135,0,0,0,1])

    def test_paired_direction_labels_identity_split_and_valid_r2(self):
        good=self.pred.assign(raw_prediction=0.,clipped_prediction=0.,arm="B2+T")
        diff=paired(self.pred,self.y,good.iloc[::-1],self.y.iloc[::-1])
        self.assertEqual(diff["macro"],.25)
        self.assertEqual(diff["micro"],.5)
        y=self.y.copy()
        y.iloc[-1]=1.
        exact=self.pred.assign(raw_prediction=y.y,clipped_prediction=y.y)
        self.assertEqual(metrics(exact,y)["clipped_prediction"]["pooled"]["r2"],1)
        for right,truth in [(good,y),(good.iloc[1:],self.y.iloc[1:]),(good.assign(split="train"),self.y)]:
            with self.assertRaises(ValueError):
                paired(self.pred,self.y,right,truth)
        with self.assertRaisesRegex(ValueError,"clipping"):
            metrics(self.pred.assign(clipped_prediction=.2),self.y)


class TrainingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=TemporaryDirectory()
        path=Path(cls.tmp.name)/"small"
        end,_=generate(path)
        clock=path/"labels.csv.gz"
        cls.split,info=optimize(read_table(clock,KEY+DATES),end)
        cls.raw=raw_features(read_table(path/"features.csv.gz"))
        cls.table=arm_table(cls.raw,"B2")
        cls.state=fit(cls.table,cls.split,CATS[0],"B2","linear","fixture")
        cls.labels={s:read_label_partition(clock,cls.split,s) for s in ("train","validation")}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_b0_median_by_category_b1_raw_and_lock(self):
        y=self.labels["train"].copy()
        for i,c in enumerate(CATS):
            idx=y.xs(c,drop_level=False).index
            y.loc[idx,"y"]=i/10
            y.loc[idx[-1],"y"]=1.
        result=baselines(self.raw,y,self.split,"validation","fixture",SYN)
        for i,c in enumerate(CATS):
            self.assertTrue((result["B0"].xs(c).raw_prediction==i/10).all())
            self.assertTrue(np.array_equal(result["B1"].xs(c).raw_prediction,
                                          partition(self.raw,self.split,c,"validation").early_low_star_share))
        with self.assertRaisesRegex(ValueError,"Test locked"):
            baselines(self.raw,y,self.split,"test","fixture",SYN)
        with self.assertRaisesRegex(ValueError,"Test locked"):
            transform(self.table,self.split,self.state,"test")

    def test_proposal_prefix_and_penalty(self):
        configs=list(proposals(42,20))
        self.assertEqual(configs[:8],list(proposals(42,8)))
        self.assertEqual(configs[0]["alpha"],0)
        self.assertTrue(all(1e-6<=c["alpha"]<=1 and 1e-4<=c["eta0"]<=1e-2 for c in configs[1:]))
        self.assertNotEqual(configs[1],list(proposals(43,2))[1])
        model,info=train_candidate(self.table,self.labels,self.split,self.state,configs[1],42,2)
        self.assertEqual((model.loss,model.epsilon,model.penalty,model.learning_rate,model.fit_intercept),
                         ("epsilon_insensitive",0.0,"l2","invscaling",True))
        self.assertFalse(model.early_stopping)

    def test_checkpoint_restored_and_val_never_partial_fit(self):
        labels={s:y.copy() for s,y in self.labels.items()}
        labels["train"]["y"]=1.
        labels["validation"]["y"]=0.
        config={"alpha":0., "eta0":.01}
        original=SGDRegressor.partial_fit
        logged=[]
        def record(model,x,y):
            logged.append((x.copy(),y.copy()))
            return original(model,x,y)
        with patch.object(SGDRegressor,"partial_fit",record):
            winner,info=train_candidate(self.table,labels,self.split,self.state,config,42)
        self.assertEqual(info["best_epoch"],1)
        self.assertEqual(info["stop"],"patience")
        self.assertGreater(info["history"][-1]["validation_clipped_mae"],info["validation_mae"])
        self.assertEqual(len(logged),11)
        self.assertTrue(all(np.all(y==1) and len(y)==14 for x,y in logged))
        first,_=train_candidate(self.table,labels,self.split,self.state,config,42,1)
        np.testing.assert_array_equal(winner.coef_,first.coef_)
        np.testing.assert_array_equal(winner.intercept_,first.intercept_)
        xv,_=transform(self.table,self.split,self.state,"validation")
        self.assertAlmostEqual(np.mean(winner.predict(xv.to_numpy()).clip(0,1)),info["validation_mae"])
        labels["validation"]["y"]=.9
        altered,_=train_candidate(self.table,labels,self.split,self.state,config,42,1)
        np.testing.assert_array_equal(altered.coef_,first.coef_)

    def test_tiny_real_improvement_saved_below_patience_threshold(self):
        labels={s:y.assign(y=1.) for s,y in self.labels.items()}
        def tiny_steps(model,x):
            steps = round((model.t_ - 1)/14)
            return np.full(len(x), 0.5 + steps/1000000)
        with patch.object(SGDRegressor,"predict",tiny_steps):
            model,info=train_candidate(self.table,labels,self.split,self.state,dict(alpha=0.,eta0=.0001),42)
        losses=[h["validation_clipped_mae"] for h in info["history"]]
        self.assertLess(losses[0]-losses[-1],1e-4)
        self.assertLess(losses[-1],losses[0])
        self.assertEqual(info["stop"],"patience")
        self.assertEqual(info["best_epoch"],11)
        self.assertEqual(info["validation_mae"],min(losses))

    def test_end_to_end_and_stable_saved_checkpoint(self):
        with TemporaryDirectory() as temp:
            path=Path(temp)/"SYNTHETIC_TEST_ONLY"
            self.assertEqual(main(["demo","--out",str(path)]),0)
            report=read_json(path/"validation_metrics.json")
            self.assertEqual(report["scope"],SYN)
            self.assertEqual(set(report["metrics"]),{"B0","B1","B2"})
            for c in CATS:
                stored=read_json(path/"linear"/(c+".json"))
                state=read_json(path/"fit"/c/"B2.json")
                val,_=transform(self.table,self.split,state,"validation")
                pred=val.to_numpy() @ np.array(stored["coef"]) + stored["intercept"][0]
                table=keyed(read_table(path/"B2_validation.csv")).xs(c)
                np.testing.assert_allclose(pred,table.raw_prediction.astype(float))
                self.assertEqual(set(table.split),{"validation"})
                self.assertAlmostEqual(stored["trials"][stored["winner"]]["validation_mae"],
                                       report["metrics"]["B2"]["clipped_prediction"]["by_category"][c]["mae"])
