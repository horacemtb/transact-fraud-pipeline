"""Подготовить пропорциональную выборку CreditTransAct и разделение по клиентам."""

import argparse
from collections import Counter
import json
from pathlib import Path
import time

import numpy as np
import pandas as pd


NUMERIC_COLUMNS = [
    "transaction_amount",
    "avg_amount_deviation_sigma",
    "geo_velocity_kmh",
    "geo_distance_km",
    "session_duration_sec",
    "cards_on_device_30d",
    "failed_attempts_before_success",
    "account_age_days",
    "chargeback_history_count",
]

INTEGER_COLUMNS = [
    "cards_on_device_30d",
    "failed_attempts_before_success",
    "account_age_days",
    "chargeback_history_count",
    "is_fraud",
]

LOG_COLUMNS = [
    "transaction_amount", "geo_velocity_kmh", "geo_distance_km", "session_duration_sec",
]


def read_chunks(path, chunk_size):
    columns = pd.read_csv(path, nrows=0).columns
    types = dict.fromkeys(columns, "string")
    types.update(dict.fromkeys(NUMERIC_COLUMNS, "float64"))
    types.update(dict.fromkeys(INTEGER_COLUMNS, "Int64"))
    return pd.read_csv(path, dtype=types, chunksize=chunk_size)


def new_profile(columns):
    categories = [
        column for column in columns
        if column not in NUMERIC_COLUMNS + ["customer_id", "transaction_id", "is_fraud"]
    ]
    return {
        "rows": 0,
        "strata": Counter(),
        "missing": Counter(),
        "categorical": {column: Counter() for column in categories},
        "numeric": {
            column: {"count": 0, "sum": 0.0, "sum_squares": 0.0, "min": None, "max": None}
            for column in NUMERIC_COLUMNS
        },
    }


def update_profile(profile, frame):
    profile["rows"] += len(frame)
    profile["missing"].update(frame.isna().sum().to_dict())
    for (segment, label), count in frame.groupby(["segment", "is_fraud"]).size().items():
        profile["strata"][f"{segment}|{label}"] += int(count)

    for column, counts in profile["categorical"].items():
        counts.update(frame[column].fillna("unknown").value_counts().to_dict())

    for column, stats in profile["numeric"].items():
        values = frame[column].dropna().to_numpy(dtype=float)
        if len(values) == 0:
            continue
        stats["count"] += len(values)
        stats["sum"] += float(values.sum())
        stats["sum_squares"] += float(np.dot(values, values))
        low, high = float(values.min()), float(values.max())
        stats["min"] = low if stats["min"] is None else min(stats["min"], low)
        stats["max"] = high if stats["max"] is None else max(stats["max"], high)


def finish_profile(profile):
    for stats in profile["numeric"].values():
        count = stats["count"]
        total, squares = stats.pop("sum"), stats.pop("sum_squares")
        stats["mean"] = total / count if count else None
        stats["std"] = np.sqrt(max(0, squares / count - stats["mean"] ** 2)) if count else None


def prepare_sample(args):
    started = time.perf_counter()
    columns = pd.read_csv(args.source, nrows=0).columns.tolist()
    source = new_profile(columns)

    # Первый проход: частоты восьми страт и статистика полного датасета.
    for number, chunk in enumerate(read_chunks(args.source, args.chunk_size), start=1):
        if chunk[["customer_id", "transaction_id", "segment", "is_fraud"]].isna().any().any():
            raise ValueError("В идентификаторах, сегменте или целевой переменной есть пропуски")
        if not chunk["is_fraud"].isin([0, 1]).all():
            raise ValueError("is_fraud должен содержать только 0 и 1")
        update_profile(source, chunk)
        if number % 50 == 0:
            print(f"Статистика: {source['rows']:,} строк", flush=True)

    size = args.size if args.size is not None else round(source["rows"] * args.fraction)
    if not 0 < size <= source["rows"]:
        raise ValueError("Размер выборки должен быть от 1 до числа строк исходного файла")
    finish_profile(source)

    # Округление квот с сохранением точного общего размера выборки.
    exact = {key: count * size / source["rows"] for key, count in source["strata"].items()}
    quotas = {key: int(value) for key, value in exact.items()}
    order = sorted(exact, key=lambda key: (-(exact[key] - quotas[key]), key))
    for key in order[:size - sum(quotas.values())]:
        quotas[key] += 1

    sample = new_profile(columns)
    for column, stats in source["numeric"].items():
        low, high = stats["min"], stats["max"]
        if low is None or low == high:
            center = 0 if low is None else low
            edges = np.array([center - 0.5, center + 0.5])
        elif column in LOG_COLUMNS and low >= 0:
            edges = np.expm1(np.linspace(np.log1p(low), np.log1p(high), 101))
        else:
            edges = np.linspace(low, high, 101)
        edges[0] = np.nextafter(low, -np.inf) if low is not None else edges[0]
        edges[-1] = np.nextafter(high, np.inf) if high is not None else edges[-1]
        stats["edges"] = edges.tolist()
        stats["histogram"] = np.zeros(len(edges) - 1, dtype=int)
        sample["numeric"][column]["histogram"] = np.zeros(len(edges) - 1, dtype=int)

    generators = {
        key: np.random.default_rng(args.seed + index)
        for index, key in enumerate(sorted(quotas))
    }
    remaining_rows = dict(source["strata"])
    remaining_sample = quotas.copy()
    split_counts = Counter()
    args.output.mkdir(parents=True, exist_ok=True)
    temporary = args.output / "transactions.csv.tmp"

    # Второй проход: случайный отбор без возвращения и запись небольшими порциями.
    for number, chunk in enumerate(read_chunks(args.source, args.chunk_size), start=1):
        selected_groups = []
        for (segment, label), group in chunk.groupby(["segment", "is_fraud"]):
            key = f"{segment}|{label}"
            generator = generators[key]
            count = generator.hypergeometric(
                len(group), remaining_rows[key] - len(group), remaining_sample[key],
            )
            remaining_rows[key] -= len(group)
            remaining_sample[key] -= int(count)
            if count:
                positions = generator.choice(len(group), size=count, replace=False)
                selected_groups.append(group.iloc[positions])

        selected = pd.concat(selected_groups) if selected_groups else chunk.iloc[:0].copy()
        update_profile(sample, selected)
        for column, stats in source["numeric"].items():
            stats["histogram"] += np.histogram(chunk[column].dropna(), bins=stats["edges"])[0]
            sample["numeric"][column]["histogram"] += np.histogram(
                selected[column].dropna(), bins=stats["edges"],
            )[0]

        # Одинаковый customer_id всегда получает одну и ту же часть данных.
        customer_keys = selected["customer_id"].astype(str) + "|" + str(args.seed)
        buckets = pd.util.hash_pandas_object(customer_keys, index=False).to_numpy() % 1_000_000
        selected["split"] = np.select(
            [buckets < args.train * 1_000_000, buckets < (args.train + args.validation) * 1_000_000],
            ["train", "validation"], default="test",
        )
        split_counts.update(selected["split"].value_counts().to_dict())
        selected.to_csv(temporary, mode="w" if number == 1 else "a", header=number == 1, index=False)
        if number % 50 == 0:
            print(f"Отбор: обработано {number * args.chunk_size:,}; выбрано {sample['rows']:,}", flush=True)

    if sample["rows"] != size or any(remaining_sample.values()):
        raise ValueError("Не удалось набрать заданные квоты")
    finish_profile(sample)
    for column in NUMERIC_COLUMNS:
        source["numeric"][column]["histogram"] = source["numeric"][column]["histogram"].tolist()
        sample["numeric"][column]["histogram"] = sample["numeric"][column]["histogram"].tolist()

    summary = {
        "parameters": {
            "source": str(args.source), "source_bytes": args.source.stat().st_size,
            "fraction": size / source["rows"], "size": size, "seed": args.seed,
            "chunk_size": args.chunk_size,
            "split": {"train": args.train, "validation": args.validation, "test": args.test},
            "split_method": "pandas hash(customer_id|seed) modulo 1000000",
        },
        "source": source, "sample": sample, "split_rows": dict(split_counts),
        "seconds": round(time.perf_counter() - started, 2),
    }
    temporary.replace(args.output / "transactions.csv")
    (args.output / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8",
    )
    print(f"Готово: {size:,} строк, {split_counts}, {summary['seconds']:.0f} с", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("--source", type=Path, default=Path("data/raw/credit_card_fraud.csv"), help="Исходный CSV")
    parser.add_argument("--output", type=Path, default=Path("data/sample"), help="Папка выборки")
    size_options = parser.add_mutually_exclusive_group()
    size_options.add_argument("--fraction", type=float, default=0.05, help="Доля исходных строк")
    size_options.add_argument("--size", type=int, help="Число строк вместо доли")
    parser.add_argument("--seed", type=int, default=42, help="Seed отбора и разделения")
    parser.add_argument("--chunk-size", type=int, default=50_000, help="Строк в порции чтения")
    parser.add_argument("--train", type=float, default=0.60, help="Доля train")
    parser.add_argument("--validation", type=float, default=0.10, help="Доля validation")
    parser.add_argument("--test", type=float, default=0.30, help="Доля test")
    arguments = parser.parse_args()
    shares = [arguments.train, arguments.validation, arguments.test]
    if min(shares) <= 0 or not np.isclose(sum(shares), 1.0, rtol=0, atol=1e-9):
        parser.error("Доли train, validation и test должны быть положительными и давать в сумме 1")
    if arguments.chunk_size <= 0 or not 0 < arguments.fraction <= 1:
        parser.error("chunk-size должен быть положительным, fraction — в интервале (0, 1]")
    prepare_sample(arguments)
