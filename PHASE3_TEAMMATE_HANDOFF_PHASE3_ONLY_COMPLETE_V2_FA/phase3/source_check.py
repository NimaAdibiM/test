import json
from pathlib import Path
from zipfile import ZipFile

from .contracts import CATS, ROOT, VERSION, read_json, require, sha


def check(root):
    entry = root/"07_PHASE3_TONIGHT/PACKAGE_SHA256_MANIFEST.json"
    files = read_json(entry)["files"]
    legacy = {}
    mismatches = []
    for name, spec in files.items():
        path = (root/name).resolve()
        require(path.is_relative_to(root.resolve()), "Manifest path outside handoff")
        if not path.is_file() or path.stat().st_size != spec["bytes"] or sha(path) != spec["sha256"]:
            mismatches.append(name)
        if name.startswith("03_PHASE2_CURRENT/"):
            relative = name.split("/",1)[1]
            legacy[relative] = spec["sha256"]
    delivered = {p.relative_to(ROOT.parent).as_posix():p for p in ROOT.parent.rglob("*")
                 if p.is_file() and not p.is_relative_to(ROOT) and "__pycache__" not in p.parts}
    changed = [p for p,h in legacy.items() if p not in delivered or sha(delivered[p])!=h]
    historical = root/"06_PRIVATE_EVIDENCE_ARCHIVE/PHASE1_PHASE2_FULL_HISTORICAL_PRIVATE.zip"
    table = root/"02_PHASE1_AS_SUBMITTED/amazon-reviews-analytics/reports/phase1/eda/VERIFIED_REPORT_METRICS.json"
    first = {v["category"]:v for v in read_json(table)["categories"]}
    candidates = {"features.csv.gz","features_scaled.csv.gz","labels.csv.gz","text_documents.csv.gz","reviews_cohort.jsonl"}
    with ZipFile(historical) as z:
        second = json.loads(z.read("real_inputs/representation_audit/evidence/real_full.json"))["category_counts"]
        inside = [name for name in z.namelist() if Path(name).name in candidates]
    counts = {c:dict(phase1=first[c]["eligible_products"],phase2=second[c],
                     delta=second[c]-first[c]["eligible_products"], conflict_excluded=first[c]["conflict_excluded"])
              for c in CATS}
    return dict(version=VERSION, handoff_members_checked=len(files), handoff_mismatches=mismatches,
                legacy_members_checked=len(legacy), legacy_mismatches=changed, extra_outside_phase3=sorted(delivered.keys()-legacy.keys()),
                current_handoff_prepare_tables=[n for n in files if Path(n).name in candidates],
                historical_archive_matching_basenames=inside, historical_counts=counts,
                a02_id_level_verification="BLOCKED", scope="document_and_file_identity_only")
