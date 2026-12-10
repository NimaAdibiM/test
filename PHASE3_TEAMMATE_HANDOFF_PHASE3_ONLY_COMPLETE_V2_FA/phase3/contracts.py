import csv
import gzip
import hashlib
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from data_preparation.features import FEATURE_GROUPS, FEATURE_PRE_TRANSFORMS, make_features
from data_preparation.ingest import MIN_TIMESTAMP_MS, MAX_TIMESTAMP_MS

VERSION = "phase3/1"
CATS = ("All_Beauty", "Appliances", "Beauty_and_Personal_Care", "Electronics")
KEY = ["category", "parent_asin"]
DATES = ["t5_utc_ms", "t15_utc_ms"]
TARGET = ["future_low_count", "future_low_share"]
S = list(FEATURE_GROUPS["rating"] + FEATURE_GROUPS["timing"] + FEATURE_GROUPS["purchase"])
T = list(FEATURE_GROUPS["text"])
FIELDS = S + T
B2 = ["early_low_star_share", "rating_mean", "rating_sd"]
BINARY = {"no_time_variation", "all_early_text_missing"}
E5 = [f"e5_{i:03d}" for i in range(384)]
ARMS = {"B2": B2, "S": S, "T": T + E5, "ST": FIELDS + E5, "B2+T": B2 + T + E5}
SYN = "SYNTHETIC_TEST_ONLY"
STAGES = ("train", "validation", "test")
ROOT = Path(__file__).resolve().parent


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def header(path):
    opener = gzip.open if Path(path).suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as stream:
        names = next(csv.reader(stream), [])
    require(names and len(set(names)) == len(names), f"Empty or duplicate header: {path}")
    return names


def read_table(path, cols=None, rows=None):
    names = header(path)
    require(cols is None or set(cols) <= set(names), f"Missing columns: {path}")
    with warnings.catch_warnings():
        warnings.simplefilter("error", pd.errors.ParserWarning)
        try:
            return pd.read_csv(path, usecols=cols, nrows=rows, dtype=str, keep_default_na=False,
                               encoding="utf-8-sig", on_bad_lines="error", index_col=False)
        except pd.errors.ParserWarning as exc:
            raise ValueError(f"Malformed CSV: {path}") from exc


def keyed(frame):
    require(frame.columns.is_unique and set(KEY) <= set(frame), "Missing or duplicate key columns")
    require(frame.category.isin(CATS).all(), "Unknown category")
    require(frame.parent_asin.map(lambda x: isinstance(x, str) and bool(x.strip())).all(), "Empty parent")
    require(not frame.duplicated(KEY).any(), "Duplicate product key")
    return frame.set_index(KEY).sort_index()


def aligned(reference, other):
    require(reference.index.is_unique and other.index.is_unique, "Duplicate key")
    require(reference.index.equals(other.index) or
            (len(reference) == len(other) and reference.index.isin(other.index).all()), "Missing/extra keys")
    return other.reindex(reference.index)


def numeric(values):
    converted = pd.to_numeric(values.replace("", np.nan), errors="raise").astype(float)
    require(not np.isinf(converted.to_numpy()).any(), f"Infinite value: {values.name}")
    return converted


def integers(values, low, high):
    require(values.astype(str).str.fullmatch(r"-?\d+", na=False).all(), f"Integer required: {values.name}")
    numbers = pd.to_numeric(values, errors="raise")
    require(numbers.between(low, high).all(), f"Range: {values.name}")
    return numbers.astype("int64")


def clocks(frame, end):
    require(set(frame) == set(KEY + DATES), "Only keys and clocks enter split")
    require(type(end) is int and MIN_TIMESTAMP_MS <= end <= MAX_TIMESTAMP_MS, "Confirmed coverage end required")
    result = keyed(frame)
    require(len(result) > 0, "Empty cohort")
    for field in DATES:
        result[field] = integers(result[field], MIN_TIMESTAMP_MS, end)
    require((result[DATES[0]] < result[DATES[1]]).all(), "Invalid label maturity")
    return result


def targets(frame):
    result = keyed(frame)[TARGET].copy()
    count = integers(result[TARGET[0]], 0, 10)
    share = numeric(result[TARGET[1]])
    require((share == count / 10).all(), "Inconsistent target")
    return share.to_frame("y")


def raw_features(frame):
    require(set(frame) in (set(KEY + FIELDS), set(KEY + ["split"] + FIELDS)), "Raw feature whitelist mismatch")
    result = keyed(frame)[FIELDS].apply(numeric)
    for name in [f for f in FIELDS if f.endswith("_count")]:
        seen = result[name].dropna()
        require(seen.isin(range(6)).all(), f"Invalid raw count: {name}")
    share = result.early_low_star_share.dropna()
    require(share.isin(np.arange(6)/5).all(), "Invalid raw early share")
    for name in ("rating_min", "rating_mean", "rating_max", *(f"chronological_rating_{i}" for i in range(1,6))):
        require(result[name].dropna().between(1,5).all(), f"Invalid raw rating: {name}")
    require(result.verified_purchase_share.dropna().between(0,1).all(), "Invalid raw purchase share")
    require(result.rating_sd.dropna().between(0,2).all(), "Invalid raw rating deviation")
    for name in FEATURE_PRE_TRANSFORMS:
        if FEATURE_PRE_TRANSFORMS[name] == "log1p":
            require((result[name].dropna() >= 0).all(), f"Invalid raw interval: {name}")
    for name in BINARY:
        require(result[name].dropna().isin([0, 1]).all(), f"Invalid binary: {name}")
    return result


def from_cohort(row):
    fields = ("early_ratings", "early_timestamps", "early_titles", "early_bodies", "early_verified")
    require(all(len(row[f]) == 5 for f in fields), "Exactly five early reviews required")
    require(max(row["early_timestamps"]) == row["t5"] < row["t15"], "Invalid early cutoff")
    return make_features([dict(zip(("rating", "timestamp", "title", "text", "verified_purchase"), item))
                          for item in zip(*(row[f] for f in fields), strict=True)])
