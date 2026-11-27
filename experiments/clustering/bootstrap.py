"""Paired percentile confidence intervals with gold-event resampling."""

import numpy as np

from .metrics import f_score, ratio


def codes(labels):
    seen = {}
    return np.asarray([seen.setdefault(label, len(seen)) for label in labels], dtype=np.intp)


def percentile_intervals(gold, predictions, bootstrap_blocks, samples, seed):
    units = sorted(gold)
    true_groups = codes(gold[unit] for unit in units)
    predicted_groups = codes(predictions[unit] for unit in units)
    blocks = codes(bootstrap_blocks[unit] for unit in units)
    _, first_in_cell, cell_index = np.unique(
        true_groups * (1 + predicted_groups.max()) + predicted_groups,
        return_index=True, return_inverse=True,
    )
    cell_true, cell_pred = true_groups[first_in_cell], predicted_groups[first_in_cell]
    block_count = int(blocks.max()) + 1
    rng = np.random.default_rng(seed)
    statistics = np.empty((samples, 12))

    for replicate in range(samples):
        multiplicity = np.bincount(rng.integers(0, block_count, block_count), minlength=block_count)
        true_sizes = np.bincount(true_groups, weights=multiplicity[blocks])
        pred_sizes = np.bincount(predicted_groups, weights=multiplicity[blocks])
        cells = np.bincount(cell_index, weights=multiplicity[blocks])
        statistics[replicate] = evaluate_sample(true_sizes, pred_sizes, cells, cell_true, cell_pred)

    keys = ("pairwise_precision", "pairwise_recall", "pairwise_f1", "bcubed_precision",
            "bcubed_recall", "bcubed_f1", "bcubed_f05", "ari", "v_measure",
            "split_gold_groups", "mixed_predicted_groups", "singleton_share")
    low, high = np.percentile(statistics, [2.5, 97.5], axis=0)
    return {key: [float(a), float(b)] for key, a, b in zip(keys, low, high, strict=True)}


def evaluate_sample(true_sizes, pred_sizes, cells, cell_true, cell_pred):
    present = cells > 0
    true, pred, counts = cell_true[present], cell_pred[present], cells[present]
    total = float(counts.sum())
    tp = float(np.dot(counts, counts - 1)) / 2
    possible_true = float(np.dot(true_sizes, true_sizes - 1)) / 2
    possible_pred = float(np.dot(pred_sizes, pred_sizes - 1)) / 2
    pair_precision, pair_recall = ratio(tp, possible_pred), ratio(tp, possible_true)
    b_precision = float(np.sum(counts**2 / pred_sizes[pred])) / total
    b_recall = float(np.sum(counts**2 / true_sizes[true])) / total
    expected = possible_true * possible_pred / (total * (total - 1) / 2) if total > 1 else 0
    ari_denominator = (possible_true + possible_pred) / 2 - expected
    ari = (tp - expected) / ari_denominator if ari_denominator else 1.0
    mutual = float(np.dot(counts / total, np.log(counts * total / (true_sizes[true] * pred_sizes[pred]))))
    true_positive = true_sizes[true_sizes > 0] / total
    pred_positive = pred_sizes[pred_sizes > 0] / total
    completeness = min(1.0, max(0.0, ratio(mutual, -float(np.dot(pred_positive, np.log(pred_positive))))))
    homogeneity = min(1.0, max(0.0, ratio(mutual, -float(np.dot(true_positive, np.log(true_positive))))))
    return (
        pair_precision, pair_recall, f_score(pair_precision, pair_recall),
        b_precision, b_recall, f_score(b_precision, b_recall), f_score(b_precision, b_recall, 0.5),
        ari, f_score(homogeneity, completeness),
        int(np.count_nonzero(np.bincount(true) > 1)), int(np.count_nonzero(np.bincount(pred) > 1)),
        np.count_nonzero(pred_sizes == 1) / len(pred_positive),
    )
