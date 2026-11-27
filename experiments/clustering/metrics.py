"""Clustering metrics on common, unambiguously annotated units."""

from collections import Counter
from math import log


def f_score(precision, recall, beta=1):
    denominator = beta**2 * precision + recall
    return (1 + beta**2) * precision * recall / denominator if denominator else 0.0


def ratio(count, total):
    return count / total if total else 1.0


def pair_metrics(tp, fp, fn):
    precision = ratio(tp, tp + fp)
    recall = ratio(tp, tp + fn)
    return {"precision": precision, "recall": recall, "f1": f_score(precision, recall),
            "tp": tp, "fp": fp, "fn": fn}


def choose_two(count):
    return count * (count - 1) // 2


def clustering_metrics(gold, predictions, weights=None):
    """Weights are multiplicities from sampling units as gold-event blocks."""
    if not gold:
        raise ValueError("Clustering metrics require at least one gold unit")
    gold_counts, pred_counts, cells = Counter(), Counter(), Counter()
    for identifier, gold_id in gold.items():
        weight = 1 if weights is None else weights.get(identifier, 0)
        if weight:
            predicted_id = predictions[identifier]
            gold_counts[gold_id] += weight
            pred_counts[predicted_id] += weight
            cells[gold_id, predicted_id] += weight
    total = sum(gold_counts.values())
    if not total:
        raise ValueError("Clustering metrics require a nonempty resample")
    true_positive = sum(map(choose_two, cells.values()))
    pred_pairs = sum(map(choose_two, pred_counts.values()))
    gold_pairs = sum(map(choose_two, gold_counts.values()))
    precision = sum(n * n / pred_counts[p] for (g, p), n in cells.items()) / total
    recall = sum(n * n / gold_counts[g] for (g, p), n in cells.items()) / total
    possible_pairs = choose_two(total)
    expected = gold_pairs * pred_pairs / possible_pairs if possible_pairs else 0
    ari_denominator = (gold_pairs + pred_pairs) / 2 - expected
    mutual = sum(n / total * log(n * total / (gold_counts[g] * pred_counts[p]))
                 for (g, p), n in cells.items())
    gold_entropy = -sum(n / total * log(n / total) for n in gold_counts.values())
    pred_entropy = -sum(n / total * log(n / total) for n in pred_counts.values())
    gold_degree = Counter(g for g, _ in cells)
    pred_degree = Counter(p for _, p in cells)
    return {
        "units": total,
        "pairwise": pair_metrics(true_positive, pred_pairs - true_positive, gold_pairs - true_positive),
        "bcubed": {"precision": precision, "recall": recall,
                    "f1": f_score(precision, recall), "f05": f_score(precision, recall, 0.5)},
        "ari": (true_positive - expected) / ari_denominator if ari_denominator else 1.0,
        "v_measure": f_score(min(1.0, max(0.0, ratio(mutual, gold_entropy))),
                             min(1.0, max(0.0, ratio(mutual, pred_entropy)))),
        "split_gold_groups": sum(n > 1 for n in gold_degree.values()),
        "mixed_predicted_groups": sum(n > 1 for n in pred_degree.values()),
        "singleton_share": sum(n == 1 for n in pred_counts.values()) / len(pred_counts),
    }


def curated_pairs(pairs, predictions):
    tp = fp = fn = ambiguous = missing = count = 0
    for left, right, target in pairs:
        if target == "ambiguous":
            ambiguous += 1
            continue
        if left not in predictions or right not in predictions:
            missing += 1
            continue
        count += 1
        same = predictions[left] == predictions[right]
        tp += same and target == "same"
        fp += same and target == "different"
        fn += not same and target == "same"
    return {**pair_metrics(tp, fp, fn), "pairs": count, "ambiguous": ambiguous, "missing": missing}
