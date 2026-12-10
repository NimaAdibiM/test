from datetime import datetime, timezone
import json

import numpy as np
import pandas as pd

from .audit import FILES, verify_contract, verify_manifest, verify_tables
from .contracts import (CATS, DATES, E5, FEATURE_GROUPS, FEATURE_PRE_TRANSFORMS, KEY, SYN,
                        VERSION, aligned, from_cohort, raw_features, read_table, sha,
                        write_json)
from .evaluation import baselines, metrics, predictions
from .linear import proposals, train_candidate
from .model_input import arm_table, fit, load_e5, read_label_partition, transform
from .split import optimize

SEED = 42


def generate(root):
    rng = np.random.default_rng(SEED)
    feature_rows, label_rows, docs, vectors = [], [], [], []
    cohort_hashes = {}
    for ci, cat in enumerate(CATS):
        rows = []
        for i in range(20):
            month = 1 if i < 14 else (4 if i < 17 else 7)
            ms = int(datetime(2020, month, 2+i, tzinfo=timezone.utc).timestamp()*1000)
            parent = "SYN_SHARED" if i==0 else f"SYN_{ci}_{i:02d}"
            key = dict(category=cat, parent_asin=parent)
            early = [ms+j*86400000 for j in range(5)]
            ratings = rng.integers(1, 6, 5).tolist()
            row = dict(**key, t5=early[-1], t15=early[-1]+86400000, early_timestamps=early,
                       early_ratings=ratings, early_verified=[None if i%4==0 else bool(j%2) for j in range(5)],
                       early_titles=[""]*5, early_bodies=["" if i%5==0 else "synthetic example"]*5)
            rows.append(row)
            values = from_cohort(row)
            old_key = dict(**key, split="train")
            docs.append(dict(**old_key, text_document=values.pop("text_document")))
            feature_rows.append(dict(**old_key, **values))
            count = (i + ci) % 11
            label_rows.append(dict(**old_key, t5_utc_ms=row["t5"], t15_utc_ms=row["t15"],
                                   future_low_count=count, future_low_share=count/10))
            vector = rng.normal(size=384)
            vector = vector/np.linalg.norm(vector) if i%5 else np.zeros(384)
            vectors.append(dict(**key, **dict(zip(E5, vector))))
        path = root/"review_stage"/cat/"reviews_cohort.jsonl"
        path.parent.mkdir(parents=True)
        path.write_text("".join(json.dumps(r)+"\n" for r in rows), encoding="utf-8")
        cohort_hashes[cat] = sha(path)
    for name, rows in zip(FILES, (feature_rows, label_rows, docs)):
        pd.DataFrame(rows).sample(frac=1, random_state=SEED).to_csv(root/name, index=False,
                          compression={"method":"gzip","mtime":0}, lineterminator="\n")
    vpath = root/"synthetic_e5.csv.gz"
    pd.DataFrame(vectors).to_csv(vpath, index=False, compression={"method":"gzip","mtime":0}, lineterminator="\n")
    write_json(root/"vectors.json", dict(version=VERSION, scope=SYN, model="intfloat/multilingual-e5-small",
               revision="0"*40, dimensions=384, window="first_five_valid_observed", aggregation="E5_M_l2",
               cohort_sha256=cohort_hashes, vector_sha256=sha(vpath)))
    write_json(root/"feature_contract.json", dict(key_columns=KEY+["split"], blocks=FEATURE_GROUPS,
               numeric_pre_transforms_before_scaling=FEATURE_PRE_TRANSFORMS))
    write_json(root/"run_summary.json", dict(scope=SYN, seed=SEED))
    write_json(root/"manifest.json", {n:dict(bytes=(root/n).stat().st_size, sha256=sha(root/n))
               for n in [*FILES, "run_summary.json", "feature_contract.json"]})
    return 1609459200000, cohort_hashes


def demo(out):
    root = out/"inputs"
    end, hashes = generate(root)
    verify_contract(root)
    verify_manifest(root)
    verify_tables(root, end)
    clock_file = root/"labels.csv.gz"
    split, manifest = optimize(read_table(clock_file, KEY+DATES), end)
    manifest.update(scope=SYN, official_split="LOCKED", historical_overlap="not_applicable_synthetic")
    write_json(out/"split_manifest.json", manifest)
    split.to_csv(out/"assignments.csv", lineterminator="\n")
    source = dict(scope=SYN, raw="inputs/features.csv.gz", split_clock_sha256=manifest["input_clocks_sha256"])
    raw = raw_features(read_table(root/"features.csv.gz"))
    labels = {s:read_label_partition(clock_file, split, s) for s in ("train", "validation")}
    vec = load_e5(raw, root/"synthetic_e5.csv.gz", root/"vectors.json", hashes, SYN)
    reports = {}
    result = baselines(raw, labels["train"], split, "validation", manifest["input_clocks_sha256"], SYN)
    linear = []
    for cat in CATS:
        for arm in ("B2", "S", "T", "ST", "B2+T"):
            table = arm_table(raw, arm, vec)
            state = fit(table, split, cat, arm, "linear", source)
            xv, missing = transform(table, split, state, "validation")
            write_json(out/"fit"/cat/(arm+".json"), state)
            reports[f"{cat}/{arm}"] = dict(validation_rows=len(xv), new_missing=missing, columns=xv.shape[1])
            if arm == "B2":
                trials = []
                champion, best_score = None, float("inf")
                for config in proposals(SEED, 2):
                    model, info = train_candidate(table, labels, split, state, config, SEED, max_epochs=12)
                    trials.append(info)
                    if info["validation_mae"] < best_score:
                        champion, best_score, winner = model, info["validation_mae"], len(trials)-1
                write_json(out/"linear"/(cat+".json"), dict(scope=SYN, trials=trials, winner=winner,
                           coef=champion.coef_.tolist(), intercept=champion.intercept_.tolist(), columns=list(xv)))
                linear.append(predictions(xv.index, champion.predict(xv.to_numpy()), "validation", arm,
                                          manifest["input_clocks_sha256"], SYN))
    result["B2"] = pd.concat(linear).sort_index()
    val = labels["validation"]
    scores = {}
    for arm, pred in result.items():
        scores[arm] = metrics(pred, val)
        pred.join(aligned(pred, val)).to_csv(out/(arm+"_validation.csv"), lineterminator="\n")
    write_json(out/"validation_metrics.json", dict(scope=SYN, seed=SEED, metrics=scores))
    write_json(out/"preprocessing_report.json", dict(scope=SYN, arms=reports))
