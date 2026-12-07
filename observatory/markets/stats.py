"""Numpy-only statistics: ranks, Spearman, block bootstrap, Benjamini–Hochberg and clustered OLS."""

import math

import numpy as np


def ranks(values):
    """Average ranks (1..n), ties sharing their mean rank as in Spearman's coefficient."""
    _, inverse, counts = np.unique(np.asarray(values, dtype=float), return_inverse=True, return_counts=True)
    upper = np.cumsum(counts)
    return (upper - (counts - 1) / 2)[inverse]


def spearman(x, y):
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if len(x) < 3:
        return math.nan
    rx, ry = ranks(x), ranks(y)
    rx -= rx.mean()
    ry -= ry.mean()
    denominator = math.sqrt(float((rx * rx).sum() * (ry * ry).sum()))
    return float((rx * ry).sum() / denominator) if denominator else math.nan


def block_samples(n_days, block, repetitions, rng):
    """Indici di giorni ricampionati a blocchi consecutivi (bootstrap a blocchi mobili)."""
    if n_days == 0:
        return []
    block = max(1, min(block, n_days))
    starts = n_days - block + 1
    count = math.ceil(n_days / block)
    samples = []
    for _ in range(repetitions):
        chosen = rng.integers(0, starts, size=count)
        days = (chosen[:, None] + np.arange(block)[None, :]).ravel()[:n_days]
        samples.append(days)
    return samples


def bootstrap(statistic, day_of_row, n_days, *, block=5, repetitions=1000, seed=20261207):
    """Applica `statistic(indici_righe)` a campioni di giorni ricampionati a blocchi.

    Tutte le righe di un giorno estratto entrano insieme: le aziende condividono il calendario,
    quindi il bootstrap conserva sia la dipendenza nel tempo sia quella fra aziende nello stesso giorno.
    """
    day_of_row = np.asarray(day_of_row)
    rows_by_day = [np.flatnonzero(day_of_row == day) for day in range(n_days)]
    rng = np.random.default_rng(seed)
    values = []
    for days in block_samples(n_days, block, repetitions, rng):
        rows = np.concatenate([rows_by_day[day] for day in days]) if len(days) else np.array([], dtype=int)
        if len(rows) >= 3:
            value = statistic(rows)
            if not math.isnan(value):
                values.append(value)
    return np.asarray(values)


def interval(estimate, draws, level=0.95):
    """Intervallo percentile e valore p bilaterale approssimato dalla distribuzione bootstrap."""
    if len(draws) < 20 or math.isnan(estimate):
        return {"estimate": estimate, "low": math.nan, "high": math.nan, "p": math.nan}
    tail = (1 - level) / 2
    low, high = np.quantile(draws, [tail, 1 - tail])
    p = min(1.0, 2 * min(float(np.mean(draws <= 0)), float(np.mean(draws >= 0))))
    return {"estimate": float(estimate), "low": float(low), "high": float(high), "p": p}


def benjamini_hochberg(p_values, alpha=0.05):
    """Valori q e decisioni con la procedura di Benjamini–Hochberg; i NaN restano non significativi."""
    p = np.asarray(p_values, dtype=float)
    valid = np.flatnonzero(~np.isnan(p))
    q = np.full(len(p), math.nan)
    if len(valid):
        order = valid[np.argsort(p[valid], kind="mergesort")]
        m = len(order)
        adjusted = p[order] * m / np.arange(1, m + 1)
        adjusted = np.minimum.accumulate(adjusted[::-1])[::-1]
        q[order] = np.minimum(adjusted, 1.0)
    return q, np.where(np.isnan(q), False, q <= alpha)


def normal_p(z):
    return math.erfc(abs(z) / math.sqrt(2))


def clustered_ols(y, x, groups, clusters):
    """OLS con effetti fissi per gruppo (trasformazione within) ed errori standard raggruppati per cluster."""
    y = np.asarray(y, dtype=float)
    x = np.asarray(x, dtype=float).reshape(len(y), -1)
    groups, clusters = np.asarray(groups), np.asarray(clusters)
    y_within, x_within = y.copy(), x.copy()
    for group in np.unique(groups):
        rows = groups == group
        y_within[rows] -= y[rows].mean()
        x_within[rows] -= x[rows].mean(axis=0)
    n, k = x_within.shape
    n_groups = len(np.unique(groups))
    unique_clusters = np.unique(clusters)
    if n - k - n_groups < 2 or len(unique_clusters) < 3:
        return None
    xtx_inv = np.linalg.pinv(x_within.T @ x_within)
    beta = xtx_inv @ x_within.T @ y_within
    residuals = y_within - x_within @ beta
    meat = np.zeros((k, k))
    for cluster in unique_clusters:
        rows = clusters == cluster
        score = x_within[rows].T @ residuals[rows]
        meat += np.outer(score, score)
    g = len(unique_clusters)
    correction = g / (g - 1) * (n - 1) / (n - k - n_groups)
    covariance = correction * xtx_inv @ meat @ xtx_inv
    errors = np.sqrt(np.maximum(np.diag(covariance), 0))
    return [
        {"coef": float(b), "se": float(se), "p": normal_p(b / se) if se > 0 else math.nan}
        for b, se in zip(beta, errors)
    ] + [{"n": n, "clusters": g, "groups": n_groups}]
