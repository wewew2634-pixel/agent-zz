# =============================================================================
# SludgeAI Data Pipeline - Apache Airflow DAGs
# Enterprise Data Orchestration for ML Pipeline
# =============================================================================

"""
Airflow DAGs for SludgeAI Platform

DAGs:
- sensor_data_ingestion: Real-time sensor data collection
- feature_engineering: Feature computation and storage
- model_training_pipeline: ML model training workflow
- batch_prediction: Batch inference jobs
- data_quality_monitoring: Data quality checks
- data_warehouse_etl: Data warehouse loading

Schedule:
- Sensor ingestion: Every 5 minutes
- Feature engineering: Hourly
- Model training: Daily
- Batch prediction: Every 30 minutes
- Data quality: Every hour
- Warehouse ETL: Daily
"""

from datetime import datetime, timedelta
from typing import Any, Dict, List

from airflow import DAG
from airflow.decorators import dag, task, task_group
from airflow.models import Variable
from airflow.operators.bash import BashOperator
from airflow.operators.python import PythonOperator, BranchPythonOperator
from airflow.providers.amazon.aws.hooks.s3 import S3Hook
from airflow.providers.amazon.aws.operators.s3 import S3CreateObjectOperator
from airflow.providers.amazon.aws.transfers.s3_to_redshift import S3ToRedshiftOperator
from airflow.providers.http.operators.http import SimpleHttpOperator
from airflow.providers.postgres.hooks.postgres import PostgresHook
from airflow.providers.postgres.operators.postgres import PostgresOperator
from airflow.providers.slack.operators.slack_webhook import SlackWebhookOperator
from airflow.sensors.external_task import ExternalTaskSensor
from airflow.utils.dates import days_ago
from airflow.utils.task_group import TaskGroup
from airflow.utils.trigger_rule import TriggerRule

# =============================================================================
# Default Arguments
# =============================================================================

default_args = {
    "owner": "sludge-ai-team",
    "depends_on_past": False,
    "email": ["alerts@sludge-ai.kaist.ac.kr"],
    "email_on_failure": True,
    "email_on_retry": False,
    "retries": 3,
    "retry_delay": timedelta(minutes=5),
    "execution_timeout": timedelta(hours=2),
    "sla": timedelta(hours=1),
}


# =============================================================================
# Helper Functions
# =============================================================================

def get_db_connection():
    """Get PostgreSQL connection."""
    hook = PostgresHook(postgres_conn_id="sludge_ai_db")
    return hook.get_conn()


def get_s3_hook():
    """Get S3 hook."""
    return S3Hook(aws_conn_id="aws_default")


def send_slack_alert(context: Dict[str, Any], message: str):
    """Send Slack alert on failure."""
    slack_msg = f"""
    :red_circle: Task Failed!
    *DAG*: {context.get('dag').dag_id}
    *Task*: {context.get('task_instance').task_id}
    *Execution Time*: {context.get('execution_date')}
    *Message*: {message}
    """
    return slack_msg


# =============================================================================
# DAG 1: Sensor Data Ingestion
# =============================================================================

@dag(
    dag_id="sensor_data_ingestion",
    default_args=default_args,
    description="Real-time sensor data collection and validation",
    schedule_interval="*/5 * * * *",  # Every 5 minutes
    start_date=days_ago(1),
    catchup=False,
    max_active_runs=3,
    tags=["ingestion", "sensors", "real-time"],
)
def sensor_data_ingestion():
    """Ingest sensor data from edge devices."""

    @task(task_id="fetch_edge_data")
    def fetch_edge_data() -> Dict[str, Any]:
        """Fetch data from edge devices via API."""
        import requests

        edge_api_url = Variable.get("EDGE_API_URL", "http://edge-gateway:8080")
        response = requests.get(f"{edge_api_url}/api/v1/sensors/batch")

        if response.status_code == 200:
            data = response.json()
            return {
                "record_count": len(data.get("records", [])),
                "timestamp": datetime.utcnow().isoformat(),
                "data": data
            }
        else:
            raise Exception(f"Failed to fetch edge data: {response.status_code}")

    @task(task_id="validate_sensor_data")
    def validate_sensor_data(data: Dict[str, Any]) -> Dict[str, Any]:
        """Validate incoming sensor data."""
        records = data.get("data", {}).get("records", [])
        valid_records = []
        invalid_records = []

        for record in records:
            # Validate required fields
            required_fields = ["device_id", "timestamp", "temperature", "moisture"]
            if all(field in record for field in required_fields):
                # Validate ranges
                if (0 <= record["temperature"] <= 500 and
                    0 <= record["moisture"] <= 100):
                    valid_records.append(record)
                else:
                    invalid_records.append({"record": record, "reason": "out_of_range"})
            else:
                invalid_records.append({"record": record, "reason": "missing_fields"})

        return {
            "valid_count": len(valid_records),
            "invalid_count": len(invalid_records),
            "valid_records": valid_records,
            "invalid_records": invalid_records
        }

    @task(task_id="store_raw_data")
    def store_raw_data(validated: Dict[str, Any]) -> str:
        """Store raw data to S3 data lake."""
        import json

        s3 = get_s3_hook()
        bucket = Variable.get("DATA_LAKE_BUCKET", "sludge-ai-data-lake")
        timestamp = datetime.utcnow().strftime("%Y/%m/%d/%H")
        key = f"raw/sensors/{timestamp}/data_{datetime.utcnow().timestamp()}.json"

        s3.load_string(
            string_data=json.dumps(validated["valid_records"]),
            key=key,
            bucket_name=bucket,
            replace=True
        )

        return f"s3://{bucket}/{key}"

    @task(task_id="insert_to_timeseries_db")
    def insert_to_timeseries_db(validated: Dict[str, Any]) -> int:
        """Insert validated data to TimescaleDB."""
        from psycopg2.extras import execute_values

        conn = get_db_connection()
        cursor = conn.cursor()

        records = validated["valid_records"]
        if not records:
            return 0

        values = [
            (
                r["device_id"],
                r["timestamp"],
                r["temperature"],
                r["moisture"],
                r.get("pressure", None),
                r.get("humidity", None),
                r.get("energy_consumption", None)
            )
            for r in records
        ]

        execute_values(
            cursor,
            """
            INSERT INTO sensor_readings
            (device_id, timestamp, temperature, moisture, pressure, humidity, energy_consumption)
            VALUES %s
            ON CONFLICT (device_id, timestamp) DO NOTHING
            """,
            values
        )

        conn.commit()
        inserted = cursor.rowcount
        cursor.close()
        conn.close()

        return inserted

    @task(task_id="update_metrics")
    def update_metrics(inserted: int, s3_path: str) -> None:
        """Update ingestion metrics."""
        import requests

        metrics_url = Variable.get("METRICS_URL", "http://prometheus-pushgateway:9091")
        requests.post(
            f"{metrics_url}/metrics/job/sensor_ingestion",
            data=f"sensor_records_ingested {inserted}\n"
        )

    # DAG Flow
    edge_data = fetch_edge_data()
    validated = validate_sensor_data(edge_data)
    s3_path = store_raw_data(validated)
    inserted = insert_to_timeseries_db(validated)
    update_metrics(inserted, s3_path)


sensor_data_ingestion_dag = sensor_data_ingestion()


# =============================================================================
# DAG 2: Feature Engineering Pipeline
# =============================================================================

@dag(
    dag_id="feature_engineering",
    default_args=default_args,
    description="Compute and store ML features",
    schedule_interval="0 * * * *",  # Every hour
    start_date=days_ago(1),
    catchup=False,
    max_active_runs=1,
    tags=["features", "ml", "engineering"],
)
def feature_engineering():
    """Feature engineering pipeline."""

    @task(task_id="extract_raw_features")
    def extract_raw_features() -> Dict[str, Any]:
        """Extract raw features from sensor data."""
        import pandas as pd

        conn = get_db_connection()

        # Get last hour of data
        query = """
        SELECT
            device_id,
            timestamp,
            temperature,
            moisture,
            pressure,
            humidity,
            energy_consumption
        FROM sensor_readings
        WHERE timestamp >= NOW() - INTERVAL '1 hour'
        ORDER BY device_id, timestamp
        """

        df = pd.read_sql(query, conn)
        conn.close()

        return {
            "record_count": len(df),
            "devices": df["device_id"].nunique(),
            "data_path": "/tmp/raw_features.parquet"
        }

    @task(task_id="compute_rolling_features")
    def compute_rolling_features(raw: Dict[str, Any]) -> Dict[str, Any]:
        """Compute rolling window features."""
        import pandas as pd
        import numpy as np

        conn = get_db_connection()

        # Compute rolling statistics
        query = """
        WITH rolling_stats AS (
            SELECT
                device_id,
                timestamp,
                temperature,
                moisture,
                AVG(temperature) OVER (
                    PARTITION BY device_id
                    ORDER BY timestamp
                    ROWS BETWEEN 12 PRECEDING AND CURRENT ROW
                ) as temp_rolling_mean_1h,
                STDDEV(temperature) OVER (
                    PARTITION BY device_id
                    ORDER BY timestamp
                    ROWS BETWEEN 12 PRECEDING AND CURRENT ROW
                ) as temp_rolling_std_1h,
                AVG(moisture) OVER (
                    PARTITION BY device_id
                    ORDER BY timestamp
                    ROWS BETWEEN 12 PRECEDING AND CURRENT ROW
                ) as moisture_rolling_mean_1h,
                temperature - LAG(temperature, 1) OVER (
                    PARTITION BY device_id ORDER BY timestamp
                ) as temp_diff,
                moisture - LAG(moisture, 1) OVER (
                    PARTITION BY device_id ORDER BY timestamp
                ) as moisture_diff
            FROM sensor_readings
            WHERE timestamp >= NOW() - INTERVAL '2 hours'
        )
        SELECT * FROM rolling_stats
        WHERE timestamp >= NOW() - INTERVAL '1 hour'
        """

        df = pd.read_sql(query, conn)
        conn.close()

        # Additional derived features
        df["temp_moisture_ratio"] = df["temperature"] / (df["moisture"] + 1)
        df["drying_rate"] = -df["moisture_diff"] / 5  # per 5 min interval

        return {
            "feature_count": len(df.columns),
            "record_count": len(df),
            "features": df.to_dict(orient="records")
        }

    @task(task_id="compute_lag_features")
    def compute_lag_features() -> Dict[str, Any]:
        """Compute lagged features for prediction."""
        import pandas as pd

        conn = get_db_connection()

        query = """
        SELECT
            device_id,
            timestamp,
            temperature,
            moisture,
            LAG(temperature, 1) OVER w as temp_lag_1,
            LAG(temperature, 6) OVER w as temp_lag_30min,
            LAG(temperature, 12) OVER w as temp_lag_1h,
            LAG(moisture, 1) OVER w as moisture_lag_1,
            LAG(moisture, 6) OVER w as moisture_lag_30min,
            LAG(moisture, 12) OVER w as moisture_lag_1h
        FROM sensor_readings
        WHERE timestamp >= NOW() - INTERVAL '2 hours'
        WINDOW w AS (PARTITION BY device_id ORDER BY timestamp)
        """

        df = pd.read_sql(query, conn)
        conn.close()

        return {
            "lag_features": list(df.columns),
            "record_count": len(df)
        }

    @task(task_id="store_to_feature_store")
    def store_to_feature_store(
        rolling: Dict[str, Any],
        lag: Dict[str, Any]
    ) -> str:
        """Store computed features to feature store."""
        import json

        # Store to Redis feature store
        import redis

        redis_url = Variable.get("REDIS_URL", "redis://redis:6379")
        r = redis.from_url(redis_url)

        # Store feature vectors
        for record in rolling.get("features", []):
            device_id = record.get("device_id")
            if device_id:
                key = f"features:device:{device_id}"
                r.hset(key, mapping={
                    k: json.dumps(v) if not isinstance(v, (int, float, str)) else v
                    for k, v in record.items()
                    if v is not None
                })
                r.expire(key, 3600)  # 1 hour TTL

        return f"Stored {len(rolling.get('features', []))} feature vectors"

    @task(task_id="materialize_offline_features")
    def materialize_offline_features() -> str:
        """Materialize features to offline store for training."""
        s3 = get_s3_hook()
        bucket = Variable.get("FEATURE_STORE_BUCKET", "sludge-ai-features")

        timestamp = datetime.utcnow().strftime("%Y/%m/%d/%H")
        key = f"offline/features/{timestamp}/features.parquet"

        # Export features to parquet
        conn = get_db_connection()
        import pandas as pd

        query = """
        SELECT *
        FROM computed_features
        WHERE timestamp >= NOW() - INTERVAL '1 hour'
        """

        df = pd.read_sql(query, conn)
        conn.close()

        # Write to S3
        parquet_buffer = df.to_parquet()
        s3.load_bytes(
            bytes_data=parquet_buffer,
            key=key,
            bucket_name=bucket,
            replace=True
        )

        return f"s3://{bucket}/{key}"

    # DAG Flow
    raw = extract_raw_features()
    rolling = compute_rolling_features(raw)
    lag = compute_lag_features()
    store_to_feature_store(rolling, lag)
    materialize_offline_features()


feature_engineering_dag = feature_engineering()


# =============================================================================
# DAG 3: Model Training Pipeline
# =============================================================================

@dag(
    dag_id="model_training_pipeline",
    default_args={**default_args, "retries": 1},
    description="Daily ML model training and validation",
    schedule_interval="0 2 * * *",  # Daily at 2 AM
    start_date=days_ago(1),
    catchup=False,
    max_active_runs=1,
    tags=["ml", "training", "models"],
)
def model_training_pipeline():
    """Model training pipeline."""

    @task(task_id="prepare_training_data")
    def prepare_training_data() -> Dict[str, str]:
        """Prepare training dataset."""
        import pandas as pd

        conn = get_db_connection()

        # Get last 30 days of data for training
        query = """
        SELECT *
        FROM computed_features cf
        JOIN sensor_readings sr ON cf.device_id = sr.device_id
            AND cf.timestamp = sr.timestamp
        WHERE cf.timestamp >= NOW() - INTERVAL '30 days'
        """

        df = pd.read_sql(query, conn)
        conn.close()

        # Split into train/val/test
        train_size = int(len(df) * 0.7)
        val_size = int(len(df) * 0.15)

        train_df = df[:train_size]
        val_df = df[train_size:train_size + val_size]
        test_df = df[train_size + val_size:]

        # Save to S3
        s3 = get_s3_hook()
        bucket = Variable.get("TRAINING_BUCKET", "sludge-ai-training")

        for name, data in [("train", train_df), ("val", val_df), ("test", test_df)]:
            key = f"datasets/{datetime.utcnow().strftime('%Y%m%d')}/{name}.parquet"
            s3.load_bytes(
                bytes_data=data.to_parquet(),
                key=key,
                bucket_name=bucket,
                replace=True
            )

        return {
            "train_path": f"s3://{bucket}/datasets/{datetime.utcnow().strftime('%Y%m%d')}/train.parquet",
            "val_path": f"s3://{bucket}/datasets/{datetime.utcnow().strftime('%Y%m%d')}/val.parquet",
            "test_path": f"s3://{bucket}/datasets/{datetime.utcnow().strftime('%Y%m%d')}/test.parquet",
            "train_samples": len(train_df),
            "val_samples": len(val_df),
            "test_samples": len(test_df)
        }

    @task_group(group_id="train_models")
    def train_models(data_paths: Dict[str, str]):
        """Train multiple models in parallel."""

        @task(task_id="train_lstm_predictor")
        def train_lstm_predictor(data_paths: Dict[str, str]) -> Dict[str, Any]:
            """Train LSTM moisture predictor."""
            import requests

            training_api = Variable.get("TRAINING_API", "http://training-service:8080")
            response = requests.post(
                f"{training_api}/train/lstm",
                json={
                    "train_data": data_paths["train_path"],
                    "val_data": data_paths["val_path"],
                    "config": {
                        "hidden_size": 128,
                        "num_layers": 2,
                        "epochs": 100,
                        "batch_size": 64,
                        "learning_rate": 0.001
                    }
                },
                timeout=3600
            )

            return response.json()

        @task(task_id="train_rl_controller")
        def train_rl_controller(data_paths: Dict[str, str]) -> Dict[str, Any]:
            """Train RL controller."""
            import requests

            training_api = Variable.get("TRAINING_API", "http://training-service:8080")
            response = requests.post(
                f"{training_api}/train/rl",
                json={
                    "train_data": data_paths["train_path"],
                    "config": {
                        "algorithm": "PPO",
                        "total_timesteps": 100000,
                        "learning_rate": 0.0003
                    }
                },
                timeout=7200
            )

            return response.json()

        @task(task_id="train_anomaly_detector")
        def train_anomaly_detector(data_paths: Dict[str, str]) -> Dict[str, Any]:
            """Train anomaly detection autoencoder."""
            import requests

            training_api = Variable.get("TRAINING_API", "http://training-service:8080")
            response = requests.post(
                f"{training_api}/train/autoencoder",
                json={
                    "train_data": data_paths["train_path"],
                    "config": {
                        "encoding_dim": 16,
                        "epochs": 50,
                        "batch_size": 32
                    }
                },
                timeout=1800
            )

            return response.json()

        lstm = train_lstm_predictor(data_paths)
        rl = train_rl_controller(data_paths)
        anomaly = train_anomaly_detector(data_paths)

        return {"lstm": lstm, "rl": rl, "anomaly": anomaly}

    @task(task_id="evaluate_models")
    def evaluate_models(
        data_paths: Dict[str, str],
        model_results: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Evaluate trained models on test set."""
        import requests

        training_api = Variable.get("TRAINING_API", "http://training-service:8080")

        evaluations = {}
        for model_name, model_info in model_results.items():
            response = requests.post(
                f"{training_api}/evaluate",
                json={
                    "model_id": model_info.get("model_id"),
                    "test_data": data_paths["test_path"]
                }
            )
            evaluations[model_name] = response.json()

        return evaluations

    @task(task_id="check_model_quality")
    def check_model_quality(evaluations: Dict[str, Any]) -> str:
        """Check if models meet quality thresholds."""
        thresholds = {
            "lstm": {"mape": 5.0, "r2": 0.9},
            "rl": {"reward": -10},
            "anomaly": {"reconstruction_error": 0.1}
        }

        passed = True
        failed_models = []

        for model_name, metrics in evaluations.items():
            model_thresholds = thresholds.get(model_name, {})
            for metric, threshold in model_thresholds.items():
                if metrics.get(metric, float("inf")) > threshold:
                    passed = False
                    failed_models.append(f"{model_name}.{metric}")

        if passed:
            return "approve"
        else:
            return "reject"

    @task(task_id="register_models")
    def register_models(
        decision: str,
        model_results: Dict[str, Any]
    ) -> List[str]:
        """Register models to model registry."""
        import requests

        if decision != "approve":
            return []

        registry_api = Variable.get("MODEL_REGISTRY", "http://mlflow:5000")
        registered = []

        for model_name, model_info in model_results.items():
            response = requests.post(
                f"{registry_api}/api/2.0/mlflow/registered-models/create",
                json={
                    "name": f"sludge-ai-{model_name}",
                    "source": model_info.get("artifact_path")
                }
            )
            if response.status_code == 200:
                registered.append(model_name)

        return registered

    @task(task_id="deploy_models", trigger_rule=TriggerRule.ALL_SUCCESS)
    def deploy_models(registered: List[str]) -> Dict[str, str]:
        """Deploy models to inference service."""
        import requests

        inference_api = Variable.get("INFERENCE_API", "http://inference-service:8080")
        deployed = {}

        for model_name in registered:
            response = requests.post(
                f"{inference_api}/models/deploy",
                json={"model_name": f"sludge-ai-{model_name}"}
            )
            if response.status_code == 200:
                deployed[model_name] = "deployed"

        return deployed

    # DAG Flow
    data_paths = prepare_training_data()
    model_results = train_models(data_paths)
    evaluations = evaluate_models(data_paths, model_results)
    decision = check_model_quality(evaluations)
    registered = register_models(decision, model_results)
    deploy_models(registered)


model_training_dag = model_training_pipeline()


# =============================================================================
# DAG 4: Batch Prediction
# =============================================================================

@dag(
    dag_id="batch_prediction",
    default_args=default_args,
    description="Batch inference for all devices",
    schedule_interval="*/30 * * * *",  # Every 30 minutes
    start_date=days_ago(1),
    catchup=False,
    max_active_runs=2,
    tags=["inference", "batch", "prediction"],
)
def batch_prediction():
    """Batch prediction pipeline."""

    @task(task_id="get_active_devices")
    def get_active_devices() -> List[str]:
        """Get list of active devices."""
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT DISTINCT device_id
            FROM sensor_readings
            WHERE timestamp >= NOW() - INTERVAL '1 hour'
        """)

        devices = [row[0] for row in cursor.fetchall()]
        cursor.close()
        conn.close()

        return devices

    @task(task_id="fetch_features")
    def fetch_features(devices: List[str]) -> Dict[str, Any]:
        """Fetch features for all devices."""
        import redis
        import json

        redis_url = Variable.get("REDIS_URL", "redis://redis:6379")
        r = redis.from_url(redis_url)

        features = {}
        for device_id in devices:
            key = f"features:device:{device_id}"
            data = r.hgetall(key)
            if data:
                features[device_id] = {
                    k.decode(): json.loads(v.decode()) if isinstance(v, bytes) else v
                    for k, v in data.items()
                }

        return features

    @task(task_id="run_predictions")
    def run_predictions(features: Dict[str, Any]) -> Dict[str, Any]:
        """Run batch predictions."""
        import requests

        inference_api = Variable.get("INFERENCE_API", "http://inference-service:8080")

        predictions = {}
        for device_id, device_features in features.items():
            response = requests.post(
                f"{inference_api}/predict/batch",
                json={
                    "device_id": device_id,
                    "features": device_features,
                    "models": ["lstm", "rl"]
                }
            )

            if response.status_code == 200:
                predictions[device_id] = response.json()

        return predictions

    @task(task_id="store_predictions")
    def store_predictions(predictions: Dict[str, Any]) -> int:
        """Store predictions to database."""
        from psycopg2.extras import execute_values

        conn = get_db_connection()
        cursor = conn.cursor()

        values = []
        for device_id, pred in predictions.items():
            values.append((
                device_id,
                datetime.utcnow(),
                pred.get("moisture_prediction"),
                pred.get("confidence"),
                pred.get("optimal_temperature"),
                pred.get("optimal_airflow")
            ))

        execute_values(
            cursor,
            """
            INSERT INTO predictions
            (device_id, timestamp, moisture_prediction, confidence,
             optimal_temperature, optimal_airflow)
            VALUES %s
            """,
            values
        )

        conn.commit()
        inserted = cursor.rowcount
        cursor.close()
        conn.close()

        return inserted

    # DAG Flow
    devices = get_active_devices()
    features = fetch_features(devices)
    predictions = run_predictions(features)
    store_predictions(predictions)


batch_prediction_dag = batch_prediction()


# =============================================================================
# DAG 5: Data Quality Monitoring
# =============================================================================

@dag(
    dag_id="data_quality_monitoring",
    default_args=default_args,
    description="Data quality checks and alerts",
    schedule_interval="0 * * * *",  # Every hour
    start_date=days_ago(1),
    catchup=False,
    max_active_runs=1,
    tags=["quality", "monitoring", "data"],
)
def data_quality_monitoring():
    """Data quality monitoring pipeline."""

    @task(task_id="check_data_freshness")
    def check_data_freshness() -> Dict[str, Any]:
        """Check if data is fresh."""
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT
                device_id,
                MAX(timestamp) as last_reading,
                NOW() - MAX(timestamp) as data_age
            FROM sensor_readings
            GROUP BY device_id
            HAVING NOW() - MAX(timestamp) > INTERVAL '15 minutes'
        """)

        stale_devices = [
            {"device_id": row[0], "last_reading": row[1], "age_minutes": row[2].total_seconds() / 60}
            for row in cursor.fetchall()
        ]

        cursor.close()
        conn.close()

        return {
            "stale_device_count": len(stale_devices),
            "stale_devices": stale_devices,
            "check_passed": len(stale_devices) == 0
        }

    @task(task_id="check_data_completeness")
    def check_data_completeness() -> Dict[str, Any]:
        """Check data completeness."""
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT
                COUNT(*) FILTER (WHERE temperature IS NULL) as null_temp,
                COUNT(*) FILTER (WHERE moisture IS NULL) as null_moisture,
                COUNT(*) as total
            FROM sensor_readings
            WHERE timestamp >= NOW() - INTERVAL '1 hour'
        """)

        row = cursor.fetchone()
        null_temp = row[0]
        null_moisture = row[1]
        total = row[2]

        cursor.close()
        conn.close()

        completeness_rate = (total - null_temp - null_moisture) / (2 * total) if total > 0 else 0

        return {
            "null_temperature_count": null_temp,
            "null_moisture_count": null_moisture,
            "total_records": total,
            "completeness_rate": completeness_rate,
            "check_passed": completeness_rate >= 0.95
        }

    @task(task_id="check_data_validity")
    def check_data_validity() -> Dict[str, Any]:
        """Check data validity (ranges)."""
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT
                COUNT(*) FILTER (WHERE temperature < 0 OR temperature > 500) as invalid_temp,
                COUNT(*) FILTER (WHERE moisture < 0 OR moisture > 100) as invalid_moisture,
                COUNT(*) as total
            FROM sensor_readings
            WHERE timestamp >= NOW() - INTERVAL '1 hour'
        """)

        row = cursor.fetchone()
        cursor.close()
        conn.close()

        invalid_count = row[0] + row[1]
        total = row[2]
        validity_rate = (total - invalid_count) / total if total > 0 else 0

        return {
            "invalid_temperature_count": row[0],
            "invalid_moisture_count": row[1],
            "total_records": total,
            "validity_rate": validity_rate,
            "check_passed": validity_rate >= 0.99
        }

    @task(task_id="generate_quality_report")
    def generate_quality_report(
        freshness: Dict[str, Any],
        completeness: Dict[str, Any],
        validity: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Generate data quality report."""
        all_passed = (
            freshness["check_passed"] and
            completeness["check_passed"] and
            validity["check_passed"]
        )

        report = {
            "timestamp": datetime.utcnow().isoformat(),
            "overall_status": "PASS" if all_passed else "FAIL",
            "checks": {
                "freshness": freshness,
                "completeness": completeness,
                "validity": validity
            }
        }

        return report

    @task(task_id="alert_on_failure", trigger_rule=TriggerRule.ALL_DONE)
    def alert_on_failure(report: Dict[str, Any]) -> None:
        """Send alert if quality checks fail."""
        if report["overall_status"] == "FAIL":
            import requests

            slack_webhook = Variable.get("SLACK_WEBHOOK", None)
            if slack_webhook:
                failed_checks = [
                    name for name, check in report["checks"].items()
                    if not check["check_passed"]
                ]

                requests.post(slack_webhook, json={
                    "text": f":warning: Data Quality Alert!\nFailed checks: {', '.join(failed_checks)}"
                })

    # DAG Flow
    freshness = check_data_freshness()
    completeness = check_data_completeness()
    validity = check_data_validity()
    report = generate_quality_report(freshness, completeness, validity)
    alert_on_failure(report)


data_quality_dag = data_quality_monitoring()


# =============================================================================
# DAG 6: Data Warehouse ETL
# =============================================================================

with DAG(
    dag_id="data_warehouse_etl",
    default_args=default_args,
    description="Daily ETL to data warehouse",
    schedule_interval="0 4 * * *",  # Daily at 4 AM
    start_date=days_ago(1),
    catchup=False,
    max_active_runs=1,
    tags=["etl", "warehouse", "analytics"],
) as dw_dag:

    # dbt tasks
    dbt_deps = BashOperator(
        task_id="dbt_deps",
        bash_command="cd /opt/dbt && dbt deps"
    )

    dbt_run_staging = BashOperator(
        task_id="dbt_run_staging",
        bash_command="cd /opt/dbt && dbt run --select staging.*"
    )

    dbt_run_intermediate = BashOperator(
        task_id="dbt_run_intermediate",
        bash_command="cd /opt/dbt && dbt run --select intermediate.*"
    )

    dbt_run_marts = BashOperator(
        task_id="dbt_run_marts",
        bash_command="cd /opt/dbt && dbt run --select marts.*"
    )

    dbt_test = BashOperator(
        task_id="dbt_test",
        bash_command="cd /opt/dbt && dbt test"
    )

    dbt_docs = BashOperator(
        task_id="dbt_docs",
        bash_command="cd /opt/dbt && dbt docs generate"
    )

    # DAG Flow
    dbt_deps >> dbt_run_staging >> dbt_run_intermediate >> dbt_run_marts >> dbt_test >> dbt_docs
