# Контрольный прогон локального Spark-пайплайна

Использованы 750,000 транзакций из CreditTransAct. В train — 449,254 строк,
в validation — 75,123, в test — 225,623. Пересечений клиентов
между частями нет. Выборка прошла проверку репрезентативности по сегментам, классам и распределениям.

![Схема локальной обработки](figures/local_architecture.png)

## Отбор признаков и модели

В контрольном прогоне проверили совместное исключение `is_night`, `merchant_category`, `chargeback_history_count`. PR-AUC на validation составил 0.990419 для полного набора и 0.990755 для сокращённого (разница +0.000336). В итоговом наборе 24 признаков.

По PR-AUC на validation выбрана модель `logistic`. Порог по F1 — **0.14**.
Основной ноутбук выполнил 10 попыток Optuna и занял 3.6 мин.
[Сравнение моделей](tables/model_comparison.csv) · [Отбор признаков](tables/feature_selection.csv)

При перемешивании сильнее всего снижали PR-AUC `device_fingerprint_match`, `transaction_velocity_1h`, `cvv_match_status`. Важность рассчитана на
40,171 строках validation. [Таблица важности](tables/feature_importance.csv)

![Важность признаков](figures/feature_importance.png)

## Итоговая оценка на test

| Метрика | Оценка | 95% ДИ |
| --- | ---: | ---: |
| PR-AUC | 0.98785 | 0.98624–0.98949 |
| ROC-AUC | 0.99726 | 0.99676–0.99775 |
| Precision | 0.99871 | 0.99790–0.99936 |
| Recall | 0.97749 | 0.97460–0.98009 |
| F1 | 0.98799 | 0.98654–0.98934 |

При выбранном пороге модель обнаружила 10,858 мошеннических операций, пропустила 250
и отметила 14 обычных операций как мошеннические. Интервалы рассчитаны по
1,000 бутстрэп-повторам с отбором целых клиентов. Оценки относятся к
синтетическому датасету. [Метрики и матрица ошибок в CSV](tables/test_metrics.csv) ·
[Доверительные интервалы](tables/confidence_intervals.csv) ·
[PR и ROC](figures/test_pr_roc.png) · [Матрица ошибок](figures/confusion_matrix.png)

## Обработка в Spark

CSV переведён в Parquet Snappy и разделён по четырём сегментам. Запрос по конкретному сегменту
показывает `PartitionFilters` в плане. [Размеры файлов](tables/storage.csv) · [Замеры времени](tables/timings.csv)

Снимок задания «Агрегация кешированного Parquet по сегментам» относится к приложению
`local-1796665622024`, [Job 25](http://localhost:18080/history/local-1796665622024/jobs/job/?id=25) в локальном Spark History.
Блоки — стадии, стрелки — зависимости между ними.
`InMemoryTableScan` показывает обращение к кешу, `Exchange` — перераспределение данных.
Если стадия помечена `skipped`, Spark использовал уже готовые результаты.

![DAG задания Spark](figures/spark_dag.png)

[Репрезентативность по сегментам и классам](figures/representativeness_strata.png) ·
[Распределения числовых признаков](figures/representativeness_numeric.png) ·
[Состав выборки](tables/sample_strata.csv) · [Состав train, validation и test](tables/split_statistics.csv)
