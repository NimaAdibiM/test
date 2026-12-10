from copy import deepcopy

import numpy as np
from sklearn.linear_model import SGDRegressor

from .contracts import aligned, require
from .model_input import category_labels, transform


def proposals(seed, count):
    require(count >= 1, "Positive trial budget required")
    rng = np.random.default_rng(seed)
    yield dict(alpha=0.0, eta0=0.001)
    for _ in range(count - 1):
        yield dict(alpha=float(10**rng.uniform(-6, 0)), eta0=float(10**rng.uniform(-4, -2)))


def train_candidate(table, labels_by_stage, split, state, candidate, seed, max_epochs=100):
    require(1 <= max_epochs <= 100 and state["family"] == "linear", "Invalid linear run")
    alpha, eta = candidate["alpha"], candidate["eta0"]
    require((alpha == 0 or 1e-6 <= alpha <= 1) and 1e-4 <= eta <= 1e-2, "Invalid candidate")
    parts = {}
    for stage in ("train", "validation"):
        x, _ = transform(table, split, state, stage)
        labels = aligned(split.loc[split.split == stage], labels_by_stage[stage])
        y = category_labels(labels, x).y.to_numpy()
        parts[stage] = (x.to_numpy(), y)
    xt, yt = parts["train"]
    xv, yv = parts["validation"]
    require(xt.shape[1] > 0, "No varying Train columns")
    model = SGDRegressor(loss="epsilon_insensitive", epsilon=0.0, penalty="l2", alpha=alpha,
                         eta0=eta, learning_rate="invscaling", power_t=0.25, fit_intercept=True,
                         early_stopping=False, shuffle=False, random_state=seed, tol=None)
    rng = np.random.default_rng(seed)
    history = []
    best = None
    best_mae = patience_reference = np.inf
    stale = 0
    for epoch in range(1, max_epochs+1):
        order = rng.permutation(len(yt))
        model.partial_fit(xt[order], yt[order])
        train_mae = float(np.abs(model.predict(xt)-yt).mean())
        val_mae = float(np.abs(model.predict(xv).clip(0, 1)-yv).mean())
        require(np.isfinite([train_mae, val_mae]).all(), "Nonfinite loss")
        history.append(dict(epoch=epoch, train_raw_mae=train_mae, validation_clipped_mae=val_mae))
        if val_mae < best_mae:
            best, best_epoch, best_mae = deepcopy(model), epoch, val_mae
        if patience_reference - val_mae >= 1e-4:
            patience_reference, stale = val_mae, 0
        else:
            stale += 1
        if stale >= 10:
            break
    return best, dict(best_epoch=best_epoch, validation_mae=best_mae, history=history, seed=seed,
                      candidate=candidate, stop="patience" if stale>=10 else "epoch_cap",
                      cap=max_epochs, patience=10, min_delta=1e-4, fit_rows=len(yt))
