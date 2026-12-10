import hashlib
import re

import numpy as np
import pandas as pd

from .contracts import (ARMS, BINARY, CATS, DATES, E5, FEATURE_PRE_TRANSFORMS, KEY, ROOT, SYN, VERSION,
                        aligned, header, keyed, read_json, require, sha)


def load_e5(raw, vector_path, manifest_path, cohort_hashes, scope):
    require(vector_path is not None and manifest_path is not None, "BLOCKED: E5 vectors required")
    meta = read_json(manifest_path)
    expected = dict(version=VERSION, model="intfloat/multilingual-e5-small", aggregation="E5_M_l2",
                    dimensions=384, window="first_five_valid_observed", scope=scope,
                    cohort_sha256=cohort_hashes, vector_sha256=sha(vector_path))
    require(all(meta.get(k) == v for k, v in expected.items()), "E5 provenance mismatch")
    require(set(cohort_hashes) == set(CATS) and all(re.fullmatch("[0-9a-f]{64}", v)
            for v in cohort_hashes.values()), "Missing cohort hashes")
    require(re.fullmatch("[0-9a-f]{40}", meta.get("revision", "")), "Model revision required")
    require(scope in (SYN, "full"), "Unknown vector scope")
    if scope == "full":
        identity = read_json(ROOT.parent/"results/MODEL_IDENTITIES.json")["e5"]
        require(meta.get("revision") == identity["revision"] and
                meta.get("model_files_hash") == identity["model_files_hash"] and
                meta.get("prefix") == "query: " and meta.get("frozen") is True,
                "Unverified E5 identity or encoder contract")
    require(set(header(vector_path)) == set(KEY + E5), "E5 schema mismatch")
    array = np.empty((len(raw), len(E5)), dtype=np.float32)
    seen = np.zeros(len(raw), dtype=bool)
    with pd.read_csv(vector_path, dtype={**dict.fromkeys(KEY, str), **dict.fromkeys(E5, "float32")},
                     chunksize=2048, keep_default_na=False, encoding="utf-8-sig") as chunks:
        for chunk in chunks:
            block = keyed(chunk)
            pos = raw.index.get_indexer(block.index)
            require((pos >= 0).all() and not seen[pos].any(), "Extra or repeated vector keys")
            values = block[E5].to_numpy()
            require(np.isfinite(values).all(), "Missing or nonfinite vector")
            array[pos] = values
            seen[pos] = True
    require(seen.all(), "Missing vector keys")
    vectors = pd.DataFrame(array, index=raw.index, columns=E5)
    mask = raw.all_early_text_missing
    require(mask.isin([0, 1]).all(), "Missing text coverage flag")
    empty = mask.to_numpy() == 1
    norm = np.linalg.norm(array, axis=1)
    require((array[empty] == 0).all() and np.allclose(norm[~empty], 1, atol=1e-5, rtol=0),
            "E5 empty mask or product L2 norm mismatch")
    return vectors


def arm_table(raw, arm, vectors=None):
    columns = ARMS[arm]
    if "e5_000" in columns:
        require(vectors is not None, "BLOCKED: E5 vectors required")
        return pd.concat([raw, aligned(raw, vectors)], axis=1)[columns]
    return raw[columns]


def partition(table, split, category, stage):
    require(stage in ("train", "validation"), "Test locked")
    require(category in CATS, "Unknown category")
    require(set(DATES + ["reason", "split"]) <= set(split), "Phase 3 time assignments required")
    routing = aligned(table, split)
    mask = (table.index.get_level_values("category") == category) & (routing.split == stage)
    require(mask.any(), f"Empty {category}/{stage}")
    return table.loc[mask].sort_index()


def transformed(column, name):
    rule = FEATURE_PRE_TRANSFORMS.get(name)
    if rule == "log1p":
        require((column.dropna() >= 0).all(), "Negative interval")
        return np.log1p(column)
    if rule == "signed_log1p":
        return np.sign(column) * np.log1p(np.abs(column))
    return column


def routing_digest(split):
    routing = split[DATES + ["split", "reason"]].sort_index()
    hashed = pd.util.hash_pandas_object(routing, index=True).to_numpy(dtype="<u8")
    return hashlib.sha256(hashed.tobytes()).hexdigest()


def fit(table, split, category, arm, family, source):
    require(family in ("linear", "mlp", "hgb"), "Unknown family")
    require(list(table) == ARMS[arm], "Unexpected input columns")
    train = partition(table, split, category, "train")
    params = {}
    output = []
    for name in train:
        values = transformed(train[name], name)
        obs = values.dropna()
        missing = int(values.isna().sum())
        binary = name in BINARY
        keep = obs.nunique() > 1
        indicator = 0 < missing < len(train)
        data = dict(keep=bool(keep), indicator=indicator, missing=missing,
                    pre_transform=FEATURE_PRE_TRANSFORMS.get(name, "identity"))
        if family != "hgb" and len(obs):
            data["fill"] = float(obs.mean()) if not binary else float((obs == 1).sum() > (obs == 0).sum())
            if not binary and keep:
                data.update(center=float(obs.mean()), scale=float(obs.std(ddof=0)))
        params[name] = data
        if keep:
            output.append(name)
        if indicator:
            output.append(name + "__missing")
    return dict(version=VERSION, family=family, category=category, arm=arm, fit_split="train",
                source=source, routing_sha256=routing_digest(split), fit_rows=len(train), columns=list(train), output=output, params=params)


def transform(table, split, state, stage):
    require(list(table) == state["columns"] == ARMS[state["arm"]], "Fit schema mismatch")
    require(state["routing_sha256"] == routing_digest(split), "Different Phase 3 assignments")
    part = partition(table, split, state["category"], stage)
    output = {}
    new_missing = {}
    for name, cfg in state["params"].items():
        values = transformed(part[name], name)
        missing = values.isna()
        if missing.any() and cfg["missing"] == 0:
            new_missing[name] = int(missing.sum())
        if cfg["keep"]:
            if state["family"] != "hgb":
                values = values.fillna(cfg["fill"])
                if "scale" in cfg:
                    values = (values - cfg["center"]) / cfg["scale"]
            output[name] = values
        if cfg["indicator"]:
            output[name + "__missing"] = missing.astype(float)
    return pd.DataFrame(output, index=part.index)[state["output"]], new_missing


def read_label_partition(path, split, stage):
    from .contracts import TARGET, targets
    require(stage in ("train", "validation"), "Test locked")
    expected = split.loc[split.split == stage, []]
    pieces = []
    with pd.read_csv(path, usecols=KEY+TARGET, chunksize=8192, dtype=str,
                     keep_default_na=False, encoding="utf-8-sig") as chunks:
        for chunk in chunks:
            rows = keyed(chunk)
            keep = rows.index.isin(expected.index)
            if keep.any():
                pieces.append(targets(rows.loc[keep].reset_index()))
    require(pieces, f"No labels for {stage}")
    return aligned(expected, pd.concat(pieces))


def category_labels(part, x):
    return aligned(x, part.loc[part.index.get_level_values("category") == x.index[0][0]])
