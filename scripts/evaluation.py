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


def customer_bootstrap(predictions, threshold, repeats=1000, seed=42):
    """Вернуть точечные оценки и процентильные 95% интервалы."""
    ordered = predictions.sort_values("score", ascending=False)
    labels = ordered["is_fraud"].to_numpy(dtype=int)
    scores = ordered["score"].to_numpy()
    customer_ids, customers = pd.factorize(ordered["customer_id"])
    if len(np.unique(labels)) != 2 or (customer_ids < 0).any():
        raise ValueError("Для бутстрэпа нужны оба класса и заполненные customer_id")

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
    rng = np.random.default_rng(seed)
    results = []
    while len(results) < repeats:
        selected = rng.integers(len(customers), size=len(customers))
        counts = np.bincount(selected, minlength=len(customers))
        # Все операции клиента получают вес, равный числу его попаданий в повтор.
        weights = counts[customer_ids]
        if weights[labels == 0].sum() and weights[labels == 1].sum():
            results.append(metrics(weights))

    bounds = pd.DataFrame(results).quantile([0.025, 0.975])
    return pd.DataFrame([
        {
            "metric": name, "estimate": estimate,
            "lower_95": bounds.loc[0.025, name], "upper_95": bounds.loc[0.975, name],
        }
        for name, estimate in point.items()
    ])
