import csv
from pathlib import Path
from statistics import pstdev
from tempfile import TemporaryDirectory
import unittest

import numpy as np
import pandas as pd

from phase3.audit import compare_ids, inspect, overlap, verify_contract, verify_manifest, verify_tables
from phase3.contracts import *
from phase3.model_input import arm_table, fit, load_e5, partition, read_label_partition, transform
from phase3.split import optimize
from phase3.synthetic import generate
from phase3.__main__ import main


class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.root = Path(cls.tmp.name)/"داده با فاصله"
        cls.end, cls.hashes = generate(cls.root)
        cls.times = read_table(cls.root/"labels.csv.gz", KEY+DATES)
        cls.split, cls.manifest = optimize(cls.times, cls.end)
        cls.raw = raw_features(read_table(cls.root/"features.csv.gz"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_bad_keys_clocks_and_targets(self):
        for field,value in (("category","x"),("parent_asin"," "),("t5_utc_ms","1.5"),
                            ("t5_utc_ms",None),("t5_utc_ms","253402300800000"),("t15_utc_ms","-1")):
            table = self.times.copy()
            table.loc[0,field] = value
            with self.assertRaises(ValueError):
                clocks(table,self.end)
        with self.assertRaises(ValueError):
            keyed(pd.concat([self.times,self.times.iloc[:1]]))
        labels = read_table(self.root/"labels.csv.gz")
        for field,value in (("future_low_count",""),("future_low_count","-1"),("future_low_count","1.2"),
                            ("future_low_share","NaN"),("future_low_count","11"),("future_low_share",".33")):
            table = labels.copy()
            table.loc[0,field] = value
            with self.assertRaises(ValueError):
                targets(table)

    def test_join_permutations_and_forbidden_features(self):
        shuffled = self.raw.sample(frac=1,random_state=8)
        pd.testing.assert_frame_equal(aligned(self.raw,shuffled),self.raw)
        for a,b in [(self.raw,shuffled.iloc[1:]),(self.raw.iloc[1:],shuffled),
                    (self.raw,pd.concat([shuffled,shuffled]))]:
            with self.assertRaises(ValueError):
                aligned(a,b)
        for col in ("future_low_count","t5_utc_ms","t15_utc_ms","price_snapshot","asin","other"):
            with self.assertRaises(ValueError):
                raw_features(self.raw.reset_index().assign(**{col:0}))
        self.assertEqual(len(S),30)
        self.assertEqual(len(T),10)
        with (ROOT.parent/"documentation/FEATURE_DICTIONARY.csv").open(encoding="utf-8-sig") as f:
            self.assertEqual([r["feature"] for r in csv.DictReader(f)],FIELDS)

    def test_legacy_reconstruction_and_cleaning(self):
        row = dict(t5=5,t15=20, early_timestamps=[1,2,3,4,5],early_ratings=[1,1,3,5,5],
                   early_titles=[" &amp; "] + [None]*4,early_bodies=["a&lt;br&gt;b"] + [""]*4,
                   early_verified=[None]*5)
        r = from_cohort(row)
        self.assertEqual(r["rating_sd"],pstdev(row["early_ratings"]))
        self.assertEqual(r["text_document"],"&\na b")
        self.assertEqual(r["early_low_star_share"],0.4)
        self.assertEqual(r["both_text_missing_count"],4)
        self.assertIsNone(r["verified_purchase_share"])
        with self.assertRaises(ValueError):
            from_cohort({**row,"early_titles":["x"]*6})

    def test_full_manifest_and_head_only(self):
        verify_contract(self.root)
        self.assertEqual(verify_manifest(self.root),5)
        self.assertEqual(len(verify_tables(self.root,self.end)[0]),80)
        report = inspect(self.root,{},full=False)
        self.assertFalse(report["verified_rows"])
        self.assertEqual(report["files"]["features.csv.gz"]["head_rows_read"],1)
        report = inspect(self.root,{"scope":"full"},full=True)
        self.assertEqual(report["status"],"BLOCKED")
        self.assertIn("Full-source receipt required",report["problems"])

    def test_hash_failure_and_missing_files(self):
        from shutil import copytree
        with TemporaryDirectory() as temp:
            path=Path(temp)/"copy"
            copytree(self.root,path)
            with (path/"feature_contract.json").open("a") as f:
                f.write(" ")
            with self.assertRaisesRegex(ValueError,"Hash/size"):
                verify_manifest(path)
            (path/"features.csv.gz").unlink()
            (path/"features_scaled.csv.gz").touch()
            self.assertEqual(inspect(path,{},True)["status"],"BLOCKED")

    def test_split_binding_and_separate_labels(self):
        self.assertGreater((self.split.split=="validation").sum(),0)
        self.assertEqual(read_table(self.root/"features.csv.gz",["split"]).split.unique().tolist(),["train"])
        for stage in ("train","validation"):
            y=read_label_partition(self.root/"labels.csv.gz",self.split,stage)
            self.assertTrue(y.index.equals(self.split[self.split.split==stage].index))
        with self.assertRaisesRegex(ValueError,"Test locked"):
            read_label_partition(self.root/"labels.csv.gz",self.split,"test")
        with self.assertRaisesRegex(ValueError,"time assignments"):
            partition(self.raw,self.split[["split"]],CATS[0],"train")

    def test_history_and_global_overlap(self):
        root=ROOT/"evidence"/"historical"
        receipt=read_json(root/"historical_receipt.json")
        self.assertEqual(sha(root/"historical_keys.csv"),receipt["keys_sha256"])
        hist=keyed(read_table(root/"historical_keys.csv"))
        self.assertEqual(len(hist),512)
        self.assertEqual(hist.index.get_level_values(1).nunique(),512)
        one=self.split.loc[self.split.split=="test"].index[0]
        fake=keyed(pd.DataFrame([{"category":CATS[3],"parent_asin":one[1]}]))
        self.assertEqual(overlap(self.split,fake)["by_split"]["test"],1)

    def test_a02_full_set_difference_by_key(self):
        with TemporaryDirectory() as temp:
            a,b=Path(temp)/"a.csv",Path(temp)/"b.csv"
            rows=self.raw.reset_index()[KEY]
            rows.iloc[:-1].to_csv(a,index=False)
            rows.iloc[1:].to_csv(b,index=False)
            _,_,diff,summary=compare_ids(a,b)
            self.assertEqual(len(diff),2)
            self.assertEqual(set(diff.only_in),{"phase1","phase2"})
            self.assertEqual(summary["categories"][CATS[0]]["only_phase1"],1)

    def test_windows_style_invocation_and_failure_exit(self):
        with TemporaryDirectory() as temp:
            path=Path(temp)/"مسیر فایل با فاصله"
            result=main(["preflight","--root",str(self.root),"--report",str(path/"report.json")])
            self.assertEqual(result,2)
            self.assertEqual(read_json(path/"report.json")["status"],"BLOCKED")
            for cmd in ("audit-split","finalize-split"):
                cfg=path/"config.json"
                write_json(cfg,{})
                self.assertEqual(main([cmd,"--root",str(self.root),"--config",str(cfg),"--out",str(path/"absent")]),2)
                self.assertFalse((path/"absent").exists())

    def test_train_stats_masks_hgb_and_unseen_missing(self):
        data=self.raw.copy()
        idx=partition(data,self.split,CATS[0],"train").index
        val=partition(data,self.split,CATS[0],"validation").index
        data.loc[idx,"rating_day_slope"]=[-3.0,3.0]*7
        data.loc[idx,"review_gap_1_days"]=[0.,3.]*7
        data.loc[idx,"rating_mean"]=[1.,3.,np.nan,3.,1.,np.nan,1.]*2
        data.loc[idx,"no_time_variation"]=[0.,1.]*6+[np.nan,np.nan]
        data.loc[idx,"rating_max"]=np.nan
        data.loc[idx,"rating_min"]=[1.,np.nan]*7
        data.loc[val,"rating_sd"]=np.nan
        data.loc[val,"rating_mean"]=np.nan
        data.loc[val,"no_time_variation"]=np.nan
        for family in ("linear","mlp","hgb"):
            table=arm_table(data,"S")
            state=fit(table,self.split,CATS[0],"S",family,"fixture")
            x,missing=transform(table,self.split,state,"validation")
            self.assertEqual(len(x),3)
            self.assertNotIn("rating_max",x)
            self.assertNotIn("rating_min",x)
            self.assertIn("rating_min__missing",x)
            self.assertNotIn("rating_max__missing",x)
            self.assertEqual(missing["rating_sd"],3)
            self.assertTrue((x.rating_mean__missing==1).all())
            self.assertEqual(list(x),state["output"])
            if family=="hgb":
                self.assertNotIn("scale",state["params"]["rating_day_slope"])
                self.assertTrue(x.rating_mean.isna().all())
                xt,_=transform(table,self.split,state,"train")
                self.assertTrue(np.allclose(xt.rating_day_slope, np.array([-1.,1.]*7)*np.log(4)))
            else:
                self.assertAlmostEqual(state["params"]["rating_mean"]["fill"],1.8)
                self.assertEqual(state["params"]["no_time_variation"]["fill"],0)
                self.assertTrue((x.rating_mean==0).all())
                self.assertTrue((x.no_time_variation==0).all())
                self.assertAlmostEqual(state["params"]["rating_day_slope"]["scale"],np.log(4))
                self.assertAlmostEqual(state["params"]["review_gap_1_days"]["center"],np.log(4)/2)

    def test_e5_alignment_fusion_and_rejection(self):
        path=self.root/"synthetic_e5.csv.gz"
        manifest=self.root/"vectors.json"
        vec=load_e5(self.raw,path,manifest,self.hashes,SYN)
        self.assertTrue((vec.loc[self.raw.all_early_text_missing==1]==0).all().all())
        for arm,cols in ARMS.items():
            table=arm_table(self.raw,arm,vec)
            self.assertEqual(list(table),cols)
            self.assertTrue(table.index.equals(self.raw.index))
            self.assertNotIn("category",table)
            if arm in ("T","ST","B2+T"):
                with self.assertRaisesRegex(ValueError,"BLOCKED"):
                    arm_table(self.raw,arm)
        self.assertTrue(set(ARMS["T"]).isdisjoint(S))
        self.assertEqual(ARMS["B2"],["early_low_star_share","rating_mean","rating_sd"])
        with self.assertRaisesRegex(ValueError,"provenance"):
            load_e5(self.raw,path,manifest,{},SYN)
        with TemporaryDirectory() as temp:
            p=Path(temp)/"vec.csv"
            m=Path(temp)/"m.json"
            bad=vec.copy()
            bad.loc[self.raw.all_early_text_missing==0]=0
            for v in (bad,vec.iloc[1:],pd.concat([vec,vec.iloc[:1]])):
                v.to_csv(p)
                write_json(m,{**read_json(manifest),"vector_sha256":sha(p)})
                with self.assertRaises(ValueError):
                    load_e5(self.raw,p,m,self.hashes,SYN)
        a=fit(arm_table(self.raw,"ST",vec),self.split,CATS[0],"ST","linear","fixture")
        b=fit(arm_table(self.raw,"B2+T",vec),self.split,CATS[0],"B2+T","linear","fixture")
        self.assertEqual({k:a["params"][k] for k in b["params"]},b["params"])

    def test_heldout_and_other_category_perturbation(self):
        table=arm_table(self.raw,"S")
        changed=table.copy()
        train=partition(table,self.split,CATS[0],"train")
        changed.loc[~changed.index.isin(train.index),"rating_mean"]=99
        a=fit(table,self.split,CATS[0],"S","linear","fixture")
        self.assertEqual(a,fit(changed,self.split,CATS[0],"S","linear","fixture"))
        with TemporaryDirectory() as temp:
            labels=read_table(self.root/"labels.csv.gz")
            labels.loc[:,TARGET]=[10,1.0]
            labels["text_document"]="future perturbation"
            path=Path(temp)/"different.csv"
            labels.to_csv(path,index=False)
            other,info=optimize(read_table(path,KEY+DATES),self.end)
            self.assertEqual(info,self.manifest)
            pd.testing.assert_frame_equal(other,self.split)

    def test_exposure_review_binds_positive_overlap_and_inputs(self):
        from phase3.audit import exposure_approval
        manifest=dict(A03=dict(by_split=dict(test=2)), assignments_sha256="assign", source_manifest="source")
        proof=dict(keys_sha256="historical")
        approval=dict(assignments_sha256="assign", source_manifest="source", history_keys_sha256="historical",
                      test_overlap_parents=2, approved_by="fixture", decision_record=SYN, action="accept_as_audited")
        self.assertEqual(exposure_approval({"exposure_review":approval},manifest,proof),approval)
        for key in approval:
            with self.assertRaises(ValueError):
                exposure_approval({"exposure_review":{**approval,key:None}},manifest,proof)

    def test_wrong_assignments_cannot_reuse_scaler(self):
        table=arm_table(self.raw,"S")
        state=fit(table,self.split,CATS[0],"S","linear","fixture")
        changed=self.split.copy()
        changed.iloc[0,changed.columns.get_loc("split")]="excluded"
        with self.assertRaisesRegex(ValueError,"Different Phase 3"):
            transform(table,changed,state,"validation")

    def test_feature_mismatch_not_accepted_as_raw(self):
        raw=self.raw.reset_index()
        for field,value in (("rating_mean",-.2),("rating_1_count",.32),("early_window_days",-3),
                            ("early_low_star_share",.35),("all_early_text_missing",2)):
            with self.assertRaises(ValueError):
                raw_features(raw.assign(**{field:value}))
