#!/usr/bin/env bash
set -euo pipefail

mkdir -p /workspace/outputs/local/spark/events
# У ранних заданий должен оставаться доступен DAG после обучения и permutation importance.
export SPARK_HISTORY_OPTS="\
-Dspark.history.fs.logDirectory=file:///workspace/outputs/local/spark/events \
-Dspark.history.ui.port=18080 \
-Dspark.ui.retainedJobs=3000 \
-Dspark.ui.retainedStages=10000"

SPARK_HOME=$(python -c 'import pathlib, pyspark; print(pathlib.Path(pyspark.__file__).parent)')
"$SPARK_HOME/bin/spark-class" org.apache.spark.deploy.history.HistoryServer \
    > /workspace/outputs/local/spark/history-server.log 2>&1 &
history_pid=$!
trap 'kill "$history_pid" 2>/dev/null || true' EXIT

jupyter lab --ip=0.0.0.0 --port=8888 --no-browser --allow-root \
    --ServerApp.root_dir=/workspace
