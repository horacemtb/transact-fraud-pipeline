# transact-fraud-pipeline

Выявление мошеннических транзакций с помощью PySpark. Задача — оценить качество на транзакциях новых клиентов.
На validation сравниваются обычная логистическая регрессия, логистическая регрессия с весами классов
и Random Forest. Для каждого варианта Optuna выполняет 10 попыток подбора параметров.

Данные: [CreditTransAct](https://data.mendeley.com/datasets/y64bbnm2s3/1), CC BY 4.0, синтетические.
Исходный CSV содержит 15 млн операций и 34 столбца, занимает около 5 ГБ. Таргет — `is_fraud`.

## Запуск

Нужен запущенный Docker Desktop с Linux-контейнерами. Для контейнера задан лимит 4 CPU и 5 ГБ памяти.
Все команды выполнить из папки проекта.
Положить `credit_card_fraud.csv` в папку `data/raw/`.

1. Собрать образ и запустить Jupyter и Spark History Server.

   ```powershell
   docker compose up -d --build
   ```

2. Подготовить выборку. Скрипт читает исходный CSV порциями и сохраняет пропорции сегментов и классов.

   ```powershell
   docker compose exec notebook python scripts/prepare_sample.py --fraction 0.05 --seed 42 --train 0.60 --validation 0.10 --test 0.30
   ```

3. Выполнить `eda_local.ipynb`, затем `fraud_pipeline_local.ipynb`.

   ```powershell
   docker compose exec -T notebook jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=-1 eda_local.ipynb
   docker compose exec -T notebook jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=-1 fraud_pipeline_local.ipynb
   ```

   В VS Code выбрать **Select Kernel → Existing Jupyter Server** и подключиться к `http://localhost:8888/?token=...`.
   Токен получить командой `docker compose exec notebook jupyter server list`.

## Облачный запуск

Загрузить `fraud_pipeline_cloud.ipynb` в JupyterLab проекта DataSphere. Запустить существующий кластер Yandex Data Processing.
В конфигурации исполнения ноутбука выбрать **Для кластера Yandex Data Processing** и Spark-коннектор к этому кластеру.

В настройках ноутбука указать приватный бакет с полным `raw/credit_card_fraud.csv`. Коннектор обеспечивает доступ
к Object Storage. Выполнить ячейки сверху вниз. Ноутбук обработает весь CSV в Spark, подберёт параметры одной
взвешенной логистической регрессии на validation и оценит её на test.

Модель, прогнозы, Parquet, метрики и HTML-дашборд сохраняются в `results/<RUN_ID>/` в бакете.
Файл `metrics.json` появляется после завершения прогона. По окончании остановить JupyterLab и кластер.

## Параметры выборки

| Параметр | Что менять | По умолчанию |
| --- | --- | --- |
| `--source` | Путь к исходному CSV | `data/raw/credit_card_fraud.csv` |
| `--output` | Папка для выборки и сводки | `data/sample/` |
| `--fraction` или `--size` | Доля исходных строк или точное число строк | `0.05`, то есть 750 тыс. |
| `--seed` | Случайный отбор строк и распределение клиентов по частям | `42` |
| `--chunk-size` | Строк за одно чтение CSV. Уменьшить при нехватке памяти | `50000` |
| `--train`, `--validation`, `--test` | Целевые доли разделения по клиентам. В сумме должны давать 1 | `0.60 / 0.10 / 0.30` |

Для воспроизведения сохранить исходный файл, seed и размер порции. Один клиент попадает в одну часть
данных, поэтому доли транзакций могут немного отличаться от заданных. При другом `--output` поменять
`SAMPLE_DIR` в обоих ноутбуках.

## Результаты

Просмотреть [снимок контрольного прогона](reports/local/README.md) или выводы сохранённых ноутбуков.

| Путь | Содержимое |
| --- | --- |
| `data/sample/` | Выборка с train/validation/test и `summary.json` со статистикой полного CSV и выборки |
| `outputs/local/eda/` | Список признаков для проверки на validation |
| `outputs/local/processed/` | Parquet Snappy с папками по сегментам |
| `outputs/local/models/`, `predictions/` | Модель с предобработкой и прогнозы на test |
| `outputs/local/figures/`, `tables/`, `metrics.json` | Графики, важность, метрики, ДИ и параметры прогона |
| `outputs/local/spark/` | Журналы и планы Spark |

Повторная подготовка с тем же `--output` заменяет файлы выборки. Ноутбуки обновляют результаты в
`outputs/local/` по мере выполнения, поэтому после прерванного запуска там возможны частичные результаты.
`reports/local/` хранит снимок успешного прогона для сдачи.

## DAG и планы Spark

При работающем контейнере открыть [Spark History](http://localhost:18080), выбрать **transact-fraud-local → Jobs**.
В списке **Completed Jobs** открыть строку «Агрегация кешированного Parquet по сегментам»
с подписью `collect at ...` и развернуть **DAG Visualization**.
Снимок для просмотра без Docker находится в [отчёте](reports/local/README.md).

| Файл | Содержимое |
| --- | --- |
| `events/` | События Spark, по которым History Server восстанавливает задания и стадии |
| `history-server.log` | Запуск History Server, чтение событий и сообщения об ошибках |
| `physical_plan.txt` | Физический план агрегации, включая чтение из кеша и перераспределение |
| `rdd_dag.txt` | Текстовое дерево зависимостей между частями вычислений |
| `.crc` | Служебные контрольные суммы Hadoop рядом с файлами. Строки данных лежат в `part-*.parquet` |

## Завершение

Остановить контейнеры проекта. Подготовленные данные и результаты сохраняются на компьютере.

```powershell
docker compose down
```
