# Локальный запуск

Локальный прогон использует стратифицированную выборку из 750 000 транзакций и один вычислительный узел. Полный эксперимент на 15 млн транзакций описан в [облачной инструкции](run_cloud.md).

## Подготовка

1. Скачать `credit_card_fraud.csv` из [CreditTransAct, версия 1](https://data.mendeley.com/datasets/y64bbnm2s3/1) и положить в `data/raw/`.
2. Запустить Docker Desktop с Linux-контейнерами. Для контейнера проекта задан лимит 4 CPU и 5 ГБ памяти.
3. Открыть PowerShell в корне репозитория и собрать образ.

```powershell
docker compose up -d --build
```

Один сервис запускает JupyterLab и Spark History Server. На хосте доступны порты 8888 и 18080.

## Подготовить выборку

```powershell
docker compose exec notebook python scripts/prepare_sample.py --fraction 0.05 --seed 42 --train 0.60 --validation 0.10 --test 0.30
```

| Параметр | Назначение | По умолчанию |
| --- | --- | --- |
| `--source` | CSV для чтения | `data/raw/credit_card_fraud.csv` |
| `--output` | Папка для транзакций и сводки | `data/sample/` |
| `--fraction` или `--size` | Доля исходных строк или точное число строк | `0.05` |
| `--seed` | Воспроизводимость отбора и разделения по клиентам | `42` |
| `--chunk-size` | Сколько строк прочитать за одну порцию | `50000` |
| `--train`, `--validation`, `--test` | Целевые доли разделения, в сумме 1 | `0.60 / 0.10 / 0.30` |

Скрипт читает исходник порциями, отбирает строки внутри сочетаний сегмента и класса и сохраняет `transactions.csv` и `summary.json`. Операции одного клиента попадают в одну часть. При смене `--output` указать тот же каталог в `SAMPLE_DIR` обоих ноутбуков.

## Выполнить ноутбуки

Из PowerShell выполнить ноутбуки по очереди.

```powershell
docker compose exec -T notebook jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=-1 eda_local.ipynb
docker compose exec -T notebook jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=-1 fraud_pipeline_local.ipynb
```

Для запуска по ячейкам получить адрес и токен командой `docker compose exec notebook jupyter server list`. Открыть JupyterLab в браузере или в VS Code выбрать **Select Kernel → Existing Jupyter Server** и вставить адрес. Сначала выполнить `eda_local.ipynb`, затем `fraud_pipeline_local.ipynb`. Держать токен локально.

## Найти результаты

| Путь | Результат |
| --- | --- |
| `outputs/local/eda/` | Кандидаты для проверки на validation |
| `outputs/local/processed/` | Parquet Snappy по сегментам |
| `outputs/local/models/`, `predictions/` | Модель с предобработкой и прогнозы test |
| `outputs/local/figures/`, `tables/`, `metrics.json` | Графики, метрики, ДИ и параметры |
| `outputs/local/spark/` | Журналы, физический план и зависимости RDD |

В [Spark History Server](http://localhost:18080) открыть **transact-fraud-local → Jobs → Completed Jobs**. Найти «Агрегация кешированного Parquet по сегментам» и раскрыть **DAG Visualization**. Снимок и расшифровка есть в [локальном отчёте](../reports/local/README.md#обработка-в-spark).

Прогон с прежними путями обновляет выходные файлы по этапам. Для завершения остановить контейнеры.

```powershell
docker compose down
```
