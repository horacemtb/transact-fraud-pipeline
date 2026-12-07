"""Оценка на фиксированных прогнозах и бутстрэп по клиентам."""

import numpy as np
import pandas as pd


def ranking_areas(positives, negatives):
    """Площади под кривыми для групп одинаковых score, от большего к меньшему."""
    present = positives + negatives > 0
    tp = np.cumsum(positives[present])
    fp = np.cumsum(negatives[present])
    recall = tp / tp[-1]
    precision = tp / (tp + fp)
    false_positive_rate = fp / fp[-1]

    # PR-кривая в Spark начинается с recall=0 и precision первой точки.
    return {
        "pr_auc": np.trapz(np.r_[precision[0], precision], np.r_[0, recall]),
        "roc_auc": np.trapz(np.r_[0, recall], np.r_[0, false_positive_rate]),
    }


def customer_weights(customer_ids, labels, repeats, seed):
    """Генерировать веса операций при отборе целых клиентов с возвращением."""
    customer_codes, customers = pd.factorize(customer_ids)
    if len(np.unique(labels)) != 2 or (customer_codes < 0).any():
        raise ValueError("Для бутстрэпа нужны оба класса и заполненные customer_id")

    positive = labels == 1
    rng = np.random.default_rng(seed)
    completed = 0
    while completed < repeats:
        selected = rng.integers(len(customers), size=len(customers))
        counts = np.bincount(selected, minlength=len(customers))
        weights = counts[customer_codes]
        if weights[positive].sum() and weights[~positive].sum():
            yield weights
            completed += 1


def paired_pr_auc_bootstrap(predictions, repeats=1000, seed=42):
    """Оценить разницу PR-AUC для двух прогнозов по одним и тем же клиентам."""
    labels = predictions["is_fraud"].to_numpy(dtype=int)
    customers = predictions["customer_id"]
    score_orders = {}
    for column in ["all_score", "reduced_score"]:
        scores = predictions[column].to_numpy(dtype=float)
        order = np.argsort(-scores, kind="stable")
        # Одинаковые score дают одну точку PR-кривой.
        groups = np.r_[0, np.flatnonzero(np.diff(scores[order])) + 1]
        score_orders[column] = (order, groups)

    def area(column, weights):
        order, groups = score_orders[column]
        weights = weights[order]
        positives = weights * labels[order]
        negatives = weights - positives
        return ranking_areas(
            np.add.reduceat(positives, groups), np.add.reduceat(negatives, groups),
        )["pr_auc"]

    point_weights = np.ones(len(labels), dtype=int)
    all_pr_auc = area("all_score", point_weights)
    reduced_pr_auc = area("reduced_score", point_weights)
    # В каждом повторе обе модели получают один и тот же набор клиентов.
    deltas = [
        area("reduced_score", weights) - area("all_score", weights)
        for weights in customer_weights(customers, labels, repeats, seed)
    ]
    lower, upper = np.quantile(deltas, [0.025, 0.975])
    return {
        "all_pr_auc": float(all_pr_auc), "reduced_pr_auc": float(reduced_pr_auc),
        "pr_auc_delta": float(reduced_pr_auc - all_pr_auc),
        "delta_lower_95": float(lower), "delta_upper_95": float(upper),
    }


def customer_bootstrap(predictions, threshold, repeats=1000, seed=42):
    """Вернуть точечные оценки и процентильные 95% интервалы."""
    ordered = predictions.sort_values("score", ascending=False)
    labels = ordered["is_fraud"].to_numpy(dtype=int)
    scores = ordered["score"].to_numpy()
    # Одинаковые score дают одну точку кривой. Сортируем один раз для всех повторов.
    score_groups = np.r_[0, np.flatnonzero(scores[1:] != scores[:-1]) + 1]
    predicted = scores >= threshold
    true_positives = predicted & (labels == 1)

    def metrics(weights):
        positives = weights * labels
        negatives = weights - positives
        tp = weights[true_positives].sum()
        predicted_count = weights[predicted].sum()
        positive_count = positives.sum()
        return {
            **ranking_areas(
                np.add.reduceat(positives, score_groups),
                np.add.reduceat(negatives, score_groups),
            ),
            "precision": tp / predicted_count if predicted_count else 0.0,
            "recall": tp / positive_count,
            "f1": 2 * tp / (predicted_count + positive_count),
        }

    point = metrics(np.ones(len(labels), dtype=int))
    results = [
        metrics(weights)
        for weights in customer_weights(ordered["customer_id"], labels, repeats, seed)
    ]

    bounds = pd.DataFrame(results).quantile([0.025, 0.975])
    return pd.DataFrame([
        {
            "metric": name, "estimate": estimate,
            "lower_95": bounds.loc[0.025, name], "upper_95": bounds.loc[0.975, name],
        }
        for name, estimate in point.items()
    ])
