"""Схема выборки и признаки, общие для EDA и обучения."""

SAMPLE_SCHEMA = """
transaction_amount DOUBLE,
transaction_amount_bin STRING,
avg_amount_deviation_sigma DOUBLE,
merchant_category STRING,
merchant_risk_score STRING,
merchant_category_vs_history STRING,
geo_velocity_kmh DOUBLE,
geo_velocity_bin STRING,
geo_distance_km DOUBLE,
geo_distance_bin STRING,
merchant_location STRING,
country_consistency STRING,
ip_address_type STRING,
device_fingerprint_match STRING,
session_duration_sec DOUBLE,
session_duration_bin STRING,
network_carrier_type STRING,
cards_on_device_30d LONG,
cvv_match_status STRING,
three_ds_auth_result STRING,
tokenization_used STRING,
failed_attempts_before_success LONG,
transaction_velocity_1h STRING,
time_of_transaction STRING,
account_credential_change_recency STRING,
card_present_cnp STRING,
order_shipping_speed STRING,
account_age_days LONG,
chargeback_history_count LONG,
customer_id STRING,
transaction_id STRING,
segment STRING,
customer_type STRING,
is_fraud INT,
split STRING
"""

# Списки содержат признаки до one-hot кодирования и проверки кандидатов на исключение.
NUMERIC_FEATURES = [
    "avg_amount_deviation_sigma", "geo_velocity_kmh", "geo_distance_km",
    "session_duration_sec", "cards_on_device_30d", "failed_attempts_before_success",
    "account_age_days", "chargeback_history_count", "log_amount", "is_night", "cnp_new_device",
]
CATEGORY_FEATURES = [
    "merchant_category", "merchant_risk_score", "merchant_category_vs_history",
    "merchant_location", "country_consistency", "ip_address_type", "device_fingerprint_match",
    "network_carrier_type", "cvv_match_status", "three_ds_auth_result", "tokenization_used",
    "transaction_velocity_1h", "time_of_transaction", "account_credential_change_recency",
    "card_present_cnp", "order_shipping_speed",
]

# Эти формулы входят в сохранённую модель, чтобы при прогнозе использовались те же преобразования.
FEATURE_SQL = """
SELECT *,
    LOG1P(transaction_amount) AS log_amount,
    CASE WHEN time_of_transaction = 'late_night_0_5' THEN 1.0 ELSE 0.0 END AS is_night,
    CASE WHEN card_present_cnp LIKE 'cnp_%' AND device_fingerprint_match != 'known_device'
         THEN 1.0 ELSE 0.0 END AS cnp_new_device
FROM __THIS__
"""


def read_sample(spark, path):
    # Явная схема сохраняет типы, а проверка заголовка ловит изменения порядка столбцов.
    return (
        spark.read.schema(SAMPLE_SCHEMA).option("header", True)
        .option("mode", "FAILFAST").option("enforceSchema", False)
        .csv(str(path))
    )
