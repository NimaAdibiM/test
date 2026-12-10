import numpy as np
import pandas as pd

from .contracts import CATS, aligned, keyed, require
from .model_input import category_labels, partition


def predictions(index, raw, stage, arm, provenance, scope):
    require(stage in ("train", "validation"), "Test locked")
    values = np.asarray(raw, dtype=float)
    require(values.shape == (len(index),) and np.isfinite(values).all(), "Invalid prediction")
    return pd.DataFrame(dict(split=stage, arm=arm, raw_prediction=values, clipped_prediction=values.clip(0, 1),
                             provenance=provenance, status=scope), index=index).sort_index()


def baselines(raw, train_labels, split, stage, provenance, scope):
    require(stage in ("train", "validation"), "Test locked")
    train_labels = aligned(split.loc[split.split == "train"], train_labels)
    out = {"B0": [], "B1": []}
    for cat in CATS:
        train = category_labels(train_labels, partition(raw, split, cat, "train"))
        part = partition(raw, split, cat, stage)
        require(part.early_low_star_share.isin(np.arange(6)/5).all(), "Invalid raw B1 proportion")
        for arm, values in (("B0", np.full(len(part), train.y.median())), ("B1", part.early_low_star_share)):
            out[arm].append(predictions(part.index, values, stage, arm, provenance, scope))
    return {arm: pd.concat(parts).sort_index() for arm, parts in out.items()}


def checked(pred, truth):
    require(pred.index.names == ["category", "parent_asin"], "Prediction keys required")
    keyed(pred.reset_index())
    require(len(pred) and all(pred[k].nunique(dropna=False) == 1 for k in ("split", "arm", "status", "provenance")),
            "Mixed prediction partitions, arms or provenance")
    require(np.isfinite(pred.raw_prediction).all() and
            np.array_equal(pred.clipped_prediction, pred.raw_prediction.clip(0, 1)), "Invalid clipping")
    y = aligned(pred, truth).y
    require(y.isin(np.arange(11)/10).all(), "Invalid outcome")
    return pred.assign(y=y)


def measures(y, pred):
    err = pred - y
    denom = np.sum((y - y.mean())**2)
    reason = "fewer_than_two" if len(y) < 2 else ("constant_target" if np.unique(y).size == 1 else None)
    return dict(n=len(y), mae=float(np.abs(err).mean()), rmse=float(np.sqrt((err**2).mean())),
                signed_error=float(err.mean()), r2=None if reason else float(1 - np.sum(err**2)/denom),
                r2_reason=reason)


def metrics(pred, truth):
    data = checked(pred, truth)
    report = {}
    for name in ("raw_prediction", "clipped_prediction"):
        cats = {c: measures(part.y.to_numpy(), part[name].to_numpy())
                for c, part in data.groupby(level="category")}
        report[name] = dict(by_category=cats, pooled=measures(data.y.to_numpy(), data[name].to_numpy()),
                            macro_mae=float(np.mean([m["mae"] for m in cats.values()])) if len(cats)==4 else None,
                            missing_categories=sorted(set(CATS)-cats.keys()))
        report[name]["micro_mae"] = report[name]["pooled"]["mae"]
    report["outside_fraction"] = float((~data.raw_prediction.between(0, 1)).mean())
    return report


def paired(without, truth_without, with_text, truth_with):
    left = checked(without, truth_without)
    right = aligned(left, checked(with_text, truth_with))
    require(left.y.equals(right.y) and left.split.equals(right.split) and left.status.equals(right.status),
            "Different outcome, split or scope")
    delta = (left.y - left.clipped_prediction).abs() - (right.y - right.clipped_prediction).abs()
    cats = delta.groupby(level="category").mean().to_dict()
    return dict(by_category=cats, macro=float(np.mean(list(cats.values()))) if len(cats) == 4 else None,
                micro=float(delta.mean()), n=len(delta))
