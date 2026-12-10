# Облачный запуск

Облачный ноутбук читает полный CSV, преобразует данные в Parquet Snappy и обучает логистическую регрессию с весами классов. Сохранённые ячейки [выполненного ноутбука](../fraud_pipeline_cloud.ipynb) и [результаты в бакете](https://console.yandex.cloud/folders/b1gkc0vbgvi6gaf894an/storage/buckets/volobuyev-dmitry-transact-fraud?folderKey=results%2F20261210-181728-ff7bee%2F&versionsDisplay=false) доступны для просмотра. Кластер учебного прогона удалён. Для повторного обучения понадобится новый кластер.

## 1. Подготовить ресурсы

| Ресурс | Настройка учебного прогона |
| --- | --- |
| Каталог и проект | Каталог Yandex Cloud и проект DataSphere в доступном сообществе с платёжным аккаунтом. Зона проекта и кластера — `ru-central1-d` |
| Бакет | Приватный Yandex Object Storage с исходником `raw/credit_card_fraud.csv`, лимит 20 ГиБ |
| Сеть | Одна VPC, подсеть проекта и кластера, NAT-маршрут `0.0.0.0/0`. У группы безопасности разрешены входящий и исходящий обмен внутри группы, исходящие HTTPS и NTP |
| Кластер | Yandex Data Processing 2.1, сервисы Spark, YARN и Livy. В свойствах `livy:livy.spark.deploy-mode=client`, включён UI Proxy |
| Хосты | Один мастер `m2.micro`, два compute-узла `s2.micro`, по 20 ГиБ сетевого HDD, без публичных IP |
| Подключение | Spark-коннектор к существующему кластеру, режим **SparkContext**, конфигурация ВМ DataSphere `c1.4` |

1. В Cloud Console создать приватный бакет. В VPC создать NAT-шлюз, добавить маршрут через него в таблицу подсети и применить ту же группу безопасности к кластеру и проекту DataSphere. [Создание бакета](https://yandex.cloud/ru/docs/storage/operations/buckets/create) · [NAT-шлюз](https://yandex.cloud/ru/docs/vpc/operations/create-nat-gateway)
2. Создать сервисный аккаунт для Data Processing. В настройках доступа к каталогу назначить ему `dataproc.agent`, `vpc.user` и `iam.serviceAccounts.user`. Выдать ему чтение и запись в рабочем бакете. В расширенных настройках проекта DataSphere указать каталог, аккаунт, подсеть и группу безопасности. В облаке должен быть включён сервисный агент DataSphere. В **Настройки сообщества → Кластеры Spark** администратор добавляет сервисный аккаунт для работы со Spark. [Подготовка проекта и роли](https://yandex.cloud/ru/docs/datasphere/operations/data/spark-connectors)
3. Создать кластер с параметрами из таблицы через Cloud Console или командой ниже. В проекте DataSphere открыть **Создать ресурс → Коннектор Spark**, выбрать режим **SparkContext** и указать существующий кластер. В разделе S3 указать идентификатор статического ключа и выбрать секрет DataSphere, содержащий секретную часть ключа. Аккаунту владельца ключа нужны чтение и запись в рабочем бакете. Значение секрета вводится в интерфейсе DataSphere. [Создание кластера](https://yandex.cloud/ru/docs/data-proc/operations/cluster-create) · [Доступ к бакету](https://yandex.cloud/ru/docs/storage/security/index)

Для создания через CLI установить и настроить `yc`. Заменить значения в угловых скобках и передать путь к публичному SSH-ключу `.pub`.

```powershell
yc init
$folderId = '<ID каталога>'
$bucketName = '<имя бакета>'
$subnetName = '<имя подсети>'
$securityGroupId = '<ID группы безопасности>'
$clusterAccountId = '<ID сервисного аккаунта кластера>'
$publicKeyPath = '<путь к публичному ключу .pub>'
$clusterName = 'transact-spark'

$clusterArgs = @(
    'dataproc', 'cluster', 'create', $clusterName
    '--folder-id', $folderId
    '--zone', 'ru-central1-d'
    '--environment', 'production'
    '--version', '2.1'
    '--services', 'LIVY,SPARK,YARN'
    '--property', 'livy:livy.spark.deploy-mode=client'
    '--service-account-id', $clusterAccountId
    '--bucket', $bucketName
    '--security-group-ids', $securityGroupId
    '--ssh-public-keys-file', $publicKeyPath
    '--ui-proxy'
    '--subcluster', "name=master,role=masternode,resource-preset=m2.micro,disk-type=network-hdd,disk-size=20,subnet-name=$subnetName,assign-public-ip=false"
    '--subcluster', "name=compute,role=computenode,resource-preset=s2.micro,disk-type=network-hdd,disk-size=20,subnet-name=$subnetName,hosts-count=2,assign-public-ip=false"
)
yc @clusterArgs
```

## 2. Загрузить CSV и запустить кластер

В PowerShell авторизоваться через `yc init` и выбрать рабочие облако и каталог. Заменить значения в угловых скобках своими.

```powershell
$bucketName = '<имя бакета>'
$clusterId = '<ID созданного кластера>'

yc storage s3 cp '.\data\raw\credit_card_fraud.csv' "s3://$bucketName/raw/credit_card_fraud.csv"
yc storage s3api head-object --bucket $bucketName --key 'raw/credit_card_fraud.csv'
yc dataproc cluster start $clusterId
yc dataproc cluster get $clusterId
```

Для исходного файла ожидается `content_length: 5009909516`. Дождаться `status: RUNNING`. Загрузка идёт по локальному пути относительно корня репозитория.

## 3. Выполнить ноутбук

1. Открыть проект в JupyterLab и загрузить `fraud_pipeline_cloud.ipynb`. В блоке настроек указать имя своего бакета в `BUCKET`. Для полного исходника оставить `EXPECTED_ROWS = 15_000_000` и `SEED = 42`.
2. При выполнении первой ячейки выбрать **Для кластера Yandex Data Processing → c1.4 → свой Spark-коннектор**. Дождаться создания сессии, затем выполнить ячейки сверху вниз. Ячейка установки использует Optuna 4.5.0 и Plotly 5.24.1.
3. В выводе настроек проверить `Spark 3.3.2`, `YARN` и ID приложения. Если `pyspark` или `spark` недоступны, проверить выбранную конфигурацию Data Processing и подключение к той же сессии. [Диагностика Spark-коннектора](https://yandex.cloud/ru/docs/datasphere/troubleshooting/troubles-with-spark)
4. Сохранить ноутбук и выписать `RUN_ID`. Артефакты пишутся в `results/<RUN_ID>/`. Файл `metrics.json` появляется в конце и содержит пути к модели, прогнозам и дашборду.

| Настройка | Значение облачного прогона |
| --- | ---: |
| Попытки Optuna | 10 |
| Части shuffle до AQE | 48 |
| Интервалы score, включая значение 1 | 501 |
| Бутстрэп | 1 000 повторов по 200 группам клиентов |
| Permutation importance | 30 000 строк validation, 3 перестановки на признак |

## 4. Посмотреть результаты и завершить работу

Пока сессия активна, получить ссылки на интерфейсы кластера.

```powershell
yc dataproc cluster list-ui-links $clusterId
```

В **YARN Resource Manager Web UI** открыть приложение по ID из ноутбука. В **Tracking UI → ApplicationMaster** доступны Spark Jobs и Executors. Текстовый физический план и зависимости сохраняются в `spark/` в бакете. [Ссылки на веб-интерфейсы кластера](https://yandex.cloud/ru/docs/data-proc/operations/connect-interfaces)

Скачать интерактивный дашборд из своего прогона.

```powershell
$runPrefix = 'results/<RUN_ID>'
yc storage s3 cp "s3://$bucketName/$runPrefix/dashboard.html" '.\dashboard.html'
```

Открыть файл в браузере. На странице проекта нажать **Остановить JupyterLab и ВМ**, затем остановить кластер.

```powershell
yc dataproc cluster stop $clusterId
yc dataproc cluster get $clusterId
```

Сохранённые ноутбук и файлы результата доступны после остановки. Если кластер больше не нужен, удалить его после проверки результатов в бакете. Для [итогового отчёта](../README.md) сохранены подтверждения остановки DataSphere и удаления ресурсов.
