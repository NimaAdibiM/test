import gzip
import hashlib
import io
import json
import re
from pathlib import Path
from zipfile import ZipFile

import pandas as pd

from data_preparation.split_scale import assign_split
from .contracts import (CATS, DATES, FEATURE_GROUPS, FEATURE_PRE_TRANSFORMS, FIELDS, KEY, ROOT,
                        TARGET, VERSION, aligned, clocks, header, keyed, raw_features,
                        read_json, read_table, require, sha, targets, write_json)

HIST = "real_inputs/representation_audit/samples/balanced/"
PH1 = dict(zip(CATS, (8370, 17878, 189217, 302141)))
PH2 = dict(zip(CATS, (8370, 17879, 189261, 302197)))
FILES = {"features.csv.gz": FIELDS, "labels.csv.gz": DATES + TARGET, "text_documents.csv.gz": ["text_document"]}
META = ["feature_contract.json", "manifest.json", "run_summary.json"]


def historic(archive, output):
    with ZipFile(archive) as z:
        receipt = json.loads(z.read(HIST + "sampling_manifest.json"))
        members = {}
        for name in ("reviews_cohort.jsonl", "features_scaled.csv.gz"):
            value = z.read(HIST + name)
            digest = hashlib.sha256(value).hexdigest()
            require(digest == receipt["export_sha256"][name], "Historical sample hash mismatch")
            members[name] = digest
            if name.endswith(".jsonl"):
                ids = keyed(pd.DataFrame([{k: r[k] for k in KEY} for r in
                                          (json.loads(line) for line in value.splitlines())]))
            else:
                trace = keyed(pd.read_csv(io.BytesIO(gzip.decompress(value)), usecols=KEY+["split"], dtype=str))
        require((aligned(ids, trace).split == "train").all(), "Not historical Train")
        require(all(assign_split(p) == "train" for p in ids.index.get_level_values("parent_asin")), "Hash split mismatch")
        counts = ids.reset_index().category.value_counts().to_dict()
        require(counts == receipt["sample_category_counts"] == dict.fromkeys(CATS, 128)
                and len(ids) == receipt["n"] == 512, "Unexpected historical counts")
        output.mkdir(parents=True, exist_ok=True)
        ids.to_csv(output/"historical_keys.csv", lineterminator="\n")
        write_json(output/"historical_receipt.json", dict(version=VERSION, source=HIST, scope="historical_train_sample",
                   archive_name=archive.name, population_document_sha256=receipt["sources"]["output/text_documents.csv.gz"],
                   members_sha256=members, sampling_manifest_sha256=hashlib.sha256(
                       z.read(HIST+"sampling_manifest.json")).hexdigest(), rows=len(ids), categories=counts,
                   unique_parents=ids.index.get_level_values("parent_asin").nunique(),
                   keys_sha256=sha(output/"historical_keys.csv"), test_overlap="UNKNOWN_UNTIL_NEW_SPLIT"))


def overlap(split, history):
    parents = set(history.index.get_level_values("parent_asin"))
    matched = split[split.index.get_level_values("parent_asin").isin(parents)].reset_index()
    return dict(historical_parents=len(parents), absent=len(parents - set(matched.parent_asin)),
                by_split={s: int(matched.loc[matched.split == s, "parent_asin"].nunique())
                          for s in ("train", "validation", "test", "excluded")})


def compare_ids(first, second):
    a, b = keyed(read_table(first, KEY)), keyed(read_table(second, KEY))
    diff = pd.concat([a.index.difference(b.index).to_frame(index=False).assign(only_in="phase1"),
                      b.index.difference(a.index).to_frame(index=False).assign(only_in="phase2")], ignore_index=True)
    stats = {c: dict(phase1=int((a.index.get_level_values(0)==c).sum()),
                     phase2=int((b.index.get_level_values(0)==c).sum()),
                     only_phase1=int(((diff.category==c)&(diff.only_in=="phase1")).sum()),
                     only_phase2=int(((diff.category==c)&(diff.only_in=="phase2")).sum())) for c in CATS}
    return a, b, diff, dict(categories=stats, phase1_sha256=sha(first), phase2_sha256=sha(second),
                            global_parents=[a.index.get_level_values(1).nunique(), b.index.get_level_values(1).nunique()])


def verify_manifest(root):
    manifest = read_json(root/"manifest.json")
    require(set(FILES) | {"feature_contract.json", "run_summary.json"} <= manifest.keys(), "Incomplete manifest")
    for name, row in manifest.items():
        path = (root/name).resolve()
        require(path.parent == root.resolve() and path.is_file(), f"Manifest member missing: {name}")
        require(path.stat().st_size == row["bytes"] and sha(path) == row["sha256"], f"Hash/size mismatch: {name}")
    return len(manifest)


def verify_tables(root, end):
    for name, fields in FILES.items():
        require(set(header(root/name)) == set(KEY + ["split"] + fields), f"Invalid schema: {name}")
    times = clocks(read_table(root/"labels.csv.gz", KEY+DATES), end)
    labels = read_table(root/"labels.csv.gz", KEY+TARGET+["split"])
    aligned(times, targets(labels))
    old = keyed(labels).split
    require(old.isin(["train", "validation", "test"]).all(), "Invalid historical split")
    raw = raw_features(read_table(root/"features.csv.gz"))
    aligned(times, raw)
    for name in ("features.csv.gz", "text_documents.csv.gz"):
        trace = aligned(times, keyed(read_table(root/name, KEY+["split"])))
        require(trace.split.equals(old), f"Old split trace mismatch: {name}")
    return times, old.value_counts().to_dict()


def verify_contract(root):
    contract = read_json(root/"feature_contract.json")
    require(contract["blocks"] == {k:list(v) for k,v in FEATURE_GROUPS.items()} and
            contract["numeric_pre_transforms_before_scaling"] == FEATURE_PRE_TRANSFORMS and
            contract["key_columns"] == KEY+["split"], "Phase 2 contract mismatch")


def inspect(root, cfg, full=False, raw_root=None):
    report = dict(version=VERSION, root=str(root), mode="full" if full else "head_only", files={},
                  status="BLOCKED", scope="unverified", problems=[], verified_rows=False,
                  official_split="LOCKED", test="LOCKED", A02=dict(phase1=PH1, phase2=PH2,
                  conflict_excluded=dict(zip(CATS, (0, 1, 44, 56))), identifier_match="UNVERIFIED",
                  options=["phase1_conflict_exclusion", "phase2_retention"]),
                  A03=dict(historical_sample=512, new_test_overlap="UNKNOWN"))
    for name in [*FILES, *META, "features_scaled.csv.gz", "scaler_train.json",
                 *[f"review_stage/{c}/reviews_cohort.jsonl" for c in CATS]]:
        p = root/name
        row = dict(exists=p.is_file())
        report["files"][name] = row
        if not p.is_file():
            if name in FILES or name in META:
                report["problems"].append("Missing: "+name)
            continue
        row["bytes"] = p.stat().st_size
        if name in FILES:
            try:
                row["header"] = header(p)
                require(set(row["header"]) == set(KEY+["split"]+FILES[name]), "Column mismatch")
                sample = read_table(p, rows=1)
                require(len(sample)==1, "Empty file")
                keyed(sample)
                row["head_rows_read"] = len(sample)
            except (ValueError, OSError, EOFError) as exc:
                report["problems"].append(f"{name}: {exc}")
    sampling = root/"sampling_manifest.json"
    if sampling.is_file():
        record = read_json(sampling)
        report.update(scope="sample", declared_sample_rows=record.get("n"),
                      declared_sample_categories=record.get("sample_category_counts"))
        report["problems"].append("Sampling receipt present; not a full export")
    if raw_root is not None:
        report["raw_inventory"] = {name:(raw_root/name).is_file() for c in CATS for name in
                                   (c+".jsonl", "meta_"+c+".jsonl")}
    if (root/"run_summary.json").is_file():
        try:
            summary = read_json(root/"run_summary.json")
            if summary.get("scope") == "SYNTHETIC_TEST_ONLY":
                report["scope"] = summary["scope"]
            report["declared"] = dict(scope=summary.get("scope"), counts=summary.get("category_splits"),
                                      version=summary.get("code_sha256"), completed_utc=summary.get("completed_utc"))
        except (OSError, ValueError, AttributeError) as exc:
            report["problems"].append("Invalid run_summary: "+str(exc))
    if not full:
        report["problems"].append("Head only; manifest, full rows, coverage and cohort policy unverified")
        return report
    if report["problems"]:
        return report
    try:
        verify_contract(root)
        report["manifest_members_verified"] = verify_manifest(root)
        summary = read_json(root/"run_summary.json")
        report["source_receipt"] = {k:summary.get(k) for k in ("scope", "completed_utc", "code_sha256")}
        require(summary["scope"] == "entire_supplied_dataset_files", "Full-source receipt required")
        codes = summary["code_sha256"]
        for name in ("prepare.py","ingest.py","metadata.py","features.py","split_scale.py"):
            require(re.fullmatch("[0-9a-f]{64}", codes[name]), "Missing upstream code hash: "+name)
        local = ROOT.parent/"data_preparation"/"features.py"
        require(codes["features.py"] == sha(local) or cfg.get("reviewed_features_sha256")==codes["features.py"],
                "Review the upstream feature implementation against current features.py")
        reference = read_json(ROOT.parent/"results/input_hashes.json")
        for cat in CATS:
            require(summary["inputs"][cat]["reviews"]["source_sha256"] == reference[cat]["review_sha256"],
                    f"Historical raw source mismatch: {cat}")
        require(cfg.get("scope") == "full" and cfg.get("coverage_source") and cfg.get("source_version"),
                "Full scope, coverage evidence and source version required")
        require(cfg["manifest_sha256"] == sha(root/"manifest.json"), "Unconfirmed export manifest")
        times, old = verify_tables(root, cfg["coverage_end_utc_ms"])
        counts = times.reset_index().category.value_counts().to_dict()
        require(all(sum(summary["category_splits"][c].values())==counts.get(c) for c in CATS), "Summary counts mismatch")
        report.update(verified_rows=True, counts=counts, source_version=cfg["source_version"],
                      old_split_counts=old, scope="full", coverage_source=cfg["coverage_source"],
                      manifest_sha256=cfg["manifest_sha256"], coverage_end_utc_ms=cfg["coverage_end_utc_ms"])
        choice = cfg.get("cohort_policy")
        require(cfg.get("approved_by") and cfg.get("policy_record") and choice in report["A02"]["options"],
                "Student cohort decision required")
        lists = {}
        for role, expected in (("phase1", PH1), ("phase2", PH2)):
            if cfg.get(role+"_keys"):
                p = Path(cfg[role+"_keys"])
                require(cfg.get(role+"_keys_sha256")==sha(p), "Historical ID-list digest mismatch")
                ids = keyed(read_table(p, KEY))
                require(ids.reset_index().category.value_counts().to_dict()==expected, "Incomplete "+role+" ID list")
                lists[role] = ids
        if len(lists)==2:
            _, _, _, reconciliation = compare_ids(Path(cfg["phase1_keys"]), Path(cfg["phase2_keys"]))
            report["A02"].update(identifier_match="COMPARED", reconciliation=reconciliation)
        else:
            require(cfg.get("acknowledge_unresolved_101") is True,
                    "ID-level explanation incomplete: student acknowledgement required")
        role = "phase1" if choice=="phase1_conflict_exclusion" else "phase2"
        if role in lists:
            aligned(times, lists[role])
        else:
            proof = read_json(ROOT/"evidence/historical/historical_receipt.json")
            require(role=="phase2" and counts==PH2 and
                    read_json(root/"manifest.json")["text_documents.csv.gz"]["sha256"]==proof["population_document_sha256"],
                    "Selected population requires matching keys or original full phase2 document hash")
        report.update(status="READY_FOR_SPLIT_AUDIT", cohort_policy=choice, approved_by=cfg["approved_by"],
                      policy_record=cfg["policy_record"])
    except (OSError, EOFError, KeyError, TypeError, ValueError, OverflowError) as exc:
        report["problems"].append(str(exc))
    return report


def exposure_approval(cfg, manifest, proof):
    exposure = manifest["A03"]
    decision = cfg.get("exposure_review", {})
    require(decision.get("assignments_sha256") == manifest["assignments_sha256"] and
            decision.get("source_manifest") == manifest["source_manifest"] and
            decision.get("history_keys_sha256") == proof["keys_sha256"] and
            decision.get("test_overlap_parents") == exposure["by_split"]["test"] and
            decision.get("approved_by") and decision.get("decision_record") and
            decision.get("action") == "accept_as_audited", "A03 review missing or not for this exact split")
    return decision


def split_audit(root, cfg, out, finalize=False):
    from .split import optimize
    report = inspect(root, cfg, full=True)
    require(report["status"] == "READY_FOR_SPLIT_AUDIT", "Preflight blocked: " + "; ".join(report["problems"]))
    times = read_table(root/"labels.csv.gz", KEY+DATES)
    split, manifest = optimize(times, cfg["coverage_end_utc_ms"])
    keys = ROOT/"evidence"/"historical"/"historical_keys.csv"
    proof = read_json(keys.with_name("historical_receipt.json"))
    require(sha(keys) == proof["keys_sha256"], "Historical sample receipt mismatch")
    history = keyed(read_table(keys, KEY))
    exposure = overlap(split, history)
    manifest.update(scope="full", policy=report["cohort_policy"], source_manifest=report["manifest_sha256"],
                    A02=report["A02"], A03=exposure, official_split="LOCKED", test_labels="LOCKED")
    split.to_csv(out/"assignments.csv", lineterminator="\n")
    manifest["assignments_sha256"] = sha(out/"assignments.csv")
    if finalize:
        decision = exposure_approval(cfg, manifest, proof)
        manifest.update(official_split="APPROVED", exposure_review=decision)
    write_json(out/"manifest.json", manifest)
    write_json(out/"preflight.json", report)


def validation_baselines(root, cfg, out):
    from .evaluation import baselines, metrics
    from .model_input import read_label_partition
    with_dir = out/"split"
    with_dir.mkdir()
    split_audit(root, cfg, with_dir, finalize=True)
    manifest = read_json(with_dir/"manifest.json")
    assignments = keyed(read_table(with_dir/"assignments.csv"))
    raw = raw_features(read_table(root/"features.csv.gz"))
    train = read_label_partition(root/"labels.csv.gz", assignments, "train")
    val = read_label_partition(root/"labels.csv.gz", assignments, "validation")
    results = baselines(raw, train, assignments, "validation", manifest["assignments_sha256"], "full")
    scores = {}
    for arm, pred in results.items():
        pred.to_csv(out/(arm+"_validation.csv"), lineterminator="\n")
        scores[arm] = metrics(pred, val)
    write_json(out/"validation_metrics.json", dict(version=VERSION, scope="full", split="validation",
               source_manifest=manifest["source_manifest"], metrics=scores))
