# =============================================================================
# SludgeAI Data Lakehouse - Delta Lake Manager
# ACID Transactions, Time Travel, Schema Evolution
# =============================================================================

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from pyspark.sql import SparkSession, DataFrame
from pyspark.sql.types import (
    StructType, StructField, StringType, DoubleType,
    TimestampType, IntegerType, BooleanType, ArrayType, MapType
)
from pyspark.sql import functions as F
from delta import DeltaTable, configure_spark_with_delta_pip
from delta.tables import DeltaMergeBuilder


# =============================================================================
# Configuration
# =============================================================================

@dataclass
class LakehouseConfig:
    """Lakehouse 설정"""
    # Storage
    storage_path: str = "s3://sludge-ai-lakehouse"
    warehouse_path: str = "s3://sludge-ai-lakehouse/warehouse"

    # Delta Lake 설정
    checkpoint_interval: int = 10
    auto_compact: bool = True
    auto_optimize: bool = True

    # 파티셔닝
    partition_columns: List[str] = field(default_factory=lambda: ["year", "month", "day"])

    # 보존 정책
    log_retention_hours: int = 168  # 7 days
    deleted_file_retention_hours: int = 168

    # Spark 설정
    spark_config: Dict[str, str] = field(default_factory=lambda: {
        "spark.sql.extensions": "io.delta.sql.DeltaSparkSessionExtension",
        "spark.sql.catalog.spark_catalog": "org.apache.spark.sql.delta.catalog.DeltaCatalog",
        "spark.databricks.delta.retentionDurationCheck.enabled": "false",
        "spark.databricks.delta.schema.autoMerge.enabled": "true"
    })


class TableType(Enum):
    """테이블 유형"""
    BRONZE = "bronze"  # Raw data
    SILVER = "silver"  # Cleaned data
    GOLD = "gold"      # Aggregated/Feature data


# =============================================================================
# Schema Definitions
# =============================================================================

class SludgeAISchemas:
    """SludgeAI 데이터 스키마"""

    # Bronze Layer - Raw Sensor Data
    SENSOR_RAW = StructType([
        StructField("event_id", StringType(), False),
        StructField("sensor_id", StringType(), False),
        StructField("sensor_type", StringType(), False),
        StructField("timestamp", TimestampType(), False),
        StructField("value", DoubleType(), True),
        StructField("unit", StringType(), True),
        StructField("quality", IntegerType(), True),
        StructField("metadata", MapType(StringType(), StringType()), True),
        StructField("ingestion_timestamp", TimestampType(), False),
        # Partition columns
        StructField("year", IntegerType(), False),
        StructField("month", IntegerType(), False),
        StructField("day", IntegerType(), False)
    ])

    # Bronze Layer - Raw Predictions
    PREDICTION_RAW = StructType([
        StructField("prediction_id", StringType(), False),
        StructField("batch_id", StringType(), True),
        StructField("model_name", StringType(), False),
        StructField("model_version", StringType(), False),
        StructField("timestamp", TimestampType(), False),
        StructField("input_features", MapType(StringType(), DoubleType()), True),
        StructField("prediction_value", DoubleType(), False),
        StructField("confidence", DoubleType(), True),
        StructField("latency_ms", DoubleType(), True),
        StructField("year", IntegerType(), False),
        StructField("month", IntegerType(), False),
        StructField("day", IntegerType(), False)
    ])

    # Bronze Layer - Control Actions
    CONTROL_RAW = StructType([
        StructField("action_id", StringType(), False),
        StructField("timestamp", TimestampType(), False),
        StructField("action_type", StringType(), False),
        StructField("source", StringType(), False),  # manual/auto/rl
        StructField("parameters", MapType(StringType(), DoubleType()), True),
        StructField("previous_state", MapType(StringType(), DoubleType()), True),
        StructField("target_state", MapType(StringType(), DoubleType()), True),
        StructField("applied", BooleanType(), False),
        StructField("year", IntegerType(), False),
        StructField("month", IntegerType(), False),
        StructField("day", IntegerType(), False)
    ])

    # Silver Layer - Cleaned Sensor Data
    SENSOR_CLEANED = StructType([
        StructField("sensor_id", StringType(), False),
        StructField("sensor_type", StringType(), False),
        StructField("timestamp", TimestampType(), False),
        StructField("value", DoubleType(), False),
        StructField("value_normalized", DoubleType(), True),
        StructField("is_outlier", BooleanType(), False),
        StructField("interpolated", BooleanType(), False),
        StructField("quality_score", DoubleType(), True),
        StructField("year", IntegerType(), False),
        StructField("month", IntegerType(), False),
        StructField("day", IntegerType(), False)
    ])

    # Gold Layer - Feature Store
    FEATURES = StructType([
        StructField("entity_id", StringType(), False),
        StructField("feature_timestamp", TimestampType(), False),
        StructField("temperature_mean_1h", DoubleType(), True),
        StructField("temperature_std_1h", DoubleType(), True),
        StructField("moisture_in_mean_1h", DoubleType(), True),
        StructField("moisture_out_mean_1h", DoubleType(), True),
        StructField("energy_consumption_1h", DoubleType(), True),
        StructField("drying_rate_1h", DoubleType(), True),
        StructField("efficiency_score", DoubleType(), True),
        StructField("year", IntegerType(), False),
        StructField("month", IntegerType(), False),
        StructField("day", IntegerType(), False)
    ])

    # Gold Layer - Aggregated Metrics
    METRICS_HOURLY = StructType([
        StructField("hour", TimestampType(), False),
        StructField("sensor_type", StringType(), False),
        StructField("count", IntegerType(), False),
        StructField("min_value", DoubleType(), True),
        StructField("max_value", DoubleType(), True),
        StructField("avg_value", DoubleType(), True),
        StructField("std_value", DoubleType(), True),
        StructField("percentile_50", DoubleType(), True),
        StructField("percentile_95", DoubleType(), True),
        StructField("year", IntegerType(), False),
        StructField("month", IntegerType(), False),
        StructField("day", IntegerType(), False)
    ])


# =============================================================================
# Delta Lake Manager
# =============================================================================

class DeltaLakeManager:
    """Delta Lake 관리자"""

    def __init__(self, config: LakehouseConfig = None):
        self.config = config or LakehouseConfig()
        self.logger = logging.getLogger(__name__)

        # Spark Session 초기화
        self.spark = self._create_spark_session()

        # 테이블 경로
        self.table_paths = {
            # Bronze
            "bronze.sensor_raw": f"{self.config.storage_path}/bronze/sensor_raw",
            "bronze.prediction_raw": f"{self.config.storage_path}/bronze/prediction_raw",
            "bronze.control_raw": f"{self.config.storage_path}/bronze/control_raw",
            # Silver
            "silver.sensor_cleaned": f"{self.config.storage_path}/silver/sensor_cleaned",
            "silver.prediction_validated": f"{self.config.storage_path}/silver/prediction_validated",
            # Gold
            "gold.features": f"{self.config.storage_path}/gold/features",
            "gold.metrics_hourly": f"{self.config.storage_path}/gold/metrics_hourly",
            "gold.metrics_daily": f"{self.config.storage_path}/gold/metrics_daily",
        }

    def _create_spark_session(self) -> SparkSession:
        """Spark Session 생성"""
        builder = SparkSession.builder \
            .appName("SludgeAI-Lakehouse") \
            .config("spark.jars.packages", "io.delta:delta-core_2.12:2.4.0")

        for key, value in self.config.spark_config.items():
            builder = builder.config(key, value)

        spark = configure_spark_with_delta_pip(builder).getOrCreate()
        spark.sparkContext.setLogLevel("WARN")

        return spark

    # =========================================================================
    # Table Operations
    # =========================================================================

    def create_table(
        self,
        table_name: str,
        schema: StructType,
        partition_columns: List[str] = None
    ) -> bool:
        """테이블 생성"""
        path = self.table_paths.get(table_name)
        if not path:
            raise ValueError(f"Unknown table: {table_name}")

        try:
            empty_df = self.spark.createDataFrame([], schema)

            writer = empty_df.write \
                .format("delta") \
                .mode("ignore")

            if partition_columns:
                writer = writer.partitionBy(*partition_columns)

            writer.save(path)

            self.logger.info(f"Created table: {table_name}")
            return True

        except Exception as e:
            self.logger.error(f"Failed to create table {table_name}: {e}")
            return False

    def initialize_all_tables(self):
        """모든 테이블 초기화"""
        tables = [
            ("bronze.sensor_raw", SludgeAISchemas.SENSOR_RAW),
            ("bronze.prediction_raw", SludgeAISchemas.PREDICTION_RAW),
            ("bronze.control_raw", SludgeAISchemas.CONTROL_RAW),
            ("silver.sensor_cleaned", SludgeAISchemas.SENSOR_CLEANED),
            ("gold.features", SludgeAISchemas.FEATURES),
            ("gold.metrics_hourly", SludgeAISchemas.METRICS_HOURLY),
        ]

        for table_name, schema in tables:
            self.create_table(
                table_name,
                schema,
                partition_columns=["year", "month", "day"]
            )

    def get_delta_table(self, table_name: str) -> DeltaTable:
        """Delta Table 객체 획득"""
        path = self.table_paths.get(table_name)
        if not path:
            raise ValueError(f"Unknown table: {table_name}")

        return DeltaTable.forPath(self.spark, path)

    # =========================================================================
    # Write Operations
    # =========================================================================

    def write_batch(
        self,
        table_name: str,
        df: DataFrame,
        mode: str = "append"
    ):
        """배치 데이터 쓰기"""
        path = self.table_paths.get(table_name)

        # 파티션 컬럼 추가
        if "timestamp" in df.columns:
            df = df \
                .withColumn("year", F.year("timestamp")) \
                .withColumn("month", F.month("timestamp")) \
                .withColumn("day", F.dayofmonth("timestamp"))

        df.write \
            .format("delta") \
            .mode(mode) \
            .partitionBy("year", "month", "day") \
            .save(path)

        self.logger.info(f"Wrote {df.count()} rows to {table_name}")

    def merge(
        self,
        table_name: str,
        source_df: DataFrame,
        merge_condition: str,
        when_matched_update: Dict[str, str] = None,
        when_not_matched_insert: Dict[str, str] = None
    ):
        """MERGE (Upsert) 작업"""
        delta_table = self.get_delta_table(table_name)

        merge_builder = delta_table.alias("target") \
            .merge(source_df.alias("source"), merge_condition)

        if when_matched_update:
            merge_builder = merge_builder.whenMatchedUpdate(set=when_matched_update)
        else:
            merge_builder = merge_builder.whenMatchedUpdateAll()

        if when_not_matched_insert:
            merge_builder = merge_builder.whenNotMatchedInsert(values=when_not_matched_insert)
        else:
            merge_builder = merge_builder.whenNotMatchedInsertAll()

        merge_builder.execute()

    def write_stream(
        self,
        table_name: str,
        stream_df: DataFrame,
        checkpoint_path: str
    ):
        """스트리밍 데이터 쓰기"""
        path = self.table_paths.get(table_name)

        query = stream_df.writeStream \
            .format("delta") \
            .outputMode("append") \
            .option("checkpointLocation", checkpoint_path) \
            .option("mergeSchema", "true") \
            .partitionBy("year", "month", "day") \
            .start(path)

        return query

    # =========================================================================
    # Read Operations
    # =========================================================================

    def read_table(self, table_name: str) -> DataFrame:
        """테이블 읽기"""
        path = self.table_paths.get(table_name)
        return self.spark.read.format("delta").load(path)

    def read_table_at_version(
        self,
        table_name: str,
        version: int
    ) -> DataFrame:
        """특정 버전 읽기 (Time Travel)"""
        path = self.table_paths.get(table_name)
        return self.spark.read \
            .format("delta") \
            .option("versionAsOf", version) \
            .load(path)

    def read_table_at_timestamp(
        self,
        table_name: str,
        timestamp: str
    ) -> DataFrame:
        """특정 시점 읽기 (Time Travel)"""
        path = self.table_paths.get(table_name)
        return self.spark.read \
            .format("delta") \
            .option("timestampAsOf", timestamp) \
            .load(path)

    def read_changes(
        self,
        table_name: str,
        start_version: int,
        end_version: int = None
    ) -> DataFrame:
        """Change Data Feed 읽기"""
        path = self.table_paths.get(table_name)

        reader = self.spark.read \
            .format("delta") \
            .option("readChangeFeed", "true") \
            .option("startingVersion", start_version)

        if end_version:
            reader = reader.option("endingVersion", end_version)

        return reader.load(path)

    # =========================================================================
    # Maintenance Operations
    # =========================================================================

    def optimize(self, table_name: str, z_order_columns: List[str] = None):
        """테이블 최적화 (Compaction)"""
        delta_table = self.get_delta_table(table_name)

        if z_order_columns:
            delta_table.optimize().executeZOrderBy(*z_order_columns)
        else:
            delta_table.optimize().executeCompaction()

        self.logger.info(f"Optimized table: {table_name}")

    def vacuum(
        self,
        table_name: str,
        retention_hours: int = None
    ):
        """오래된 파일 정리"""
        retention = retention_hours or self.config.deleted_file_retention_hours
        delta_table = self.get_delta_table(table_name)

        delta_table.vacuum(retention)
        self.logger.info(f"Vacuumed table: {table_name} (retention: {retention}h)")

    def get_history(
        self,
        table_name: str,
        limit: int = 10
    ) -> DataFrame:
        """테이블 히스토리 조회"""
        delta_table = self.get_delta_table(table_name)
        return delta_table.history(limit)

    def restore_to_version(self, table_name: str, version: int):
        """특정 버전으로 복원"""
        delta_table = self.get_delta_table(table_name)
        delta_table.restoreToVersion(version)
        self.logger.info(f"Restored {table_name} to version {version}")

    def restore_to_timestamp(self, table_name: str, timestamp: str):
        """특정 시점으로 복원"""
        delta_table = self.get_delta_table(table_name)
        delta_table.restoreToTimestamp(timestamp)
        self.logger.info(f"Restored {table_name} to {timestamp}")

    # =========================================================================
    # Schema Evolution
    # =========================================================================

    def add_columns(
        self,
        table_name: str,
        columns: List[Dict[str, str]]
    ):
        """컬럼 추가"""
        path = self.table_paths.get(table_name)

        for col in columns:
            self.spark.sql(f"""
                ALTER TABLE delta.`{path}`
                ADD COLUMNS ({col['name']} {col['type']} COMMENT '{col.get('comment', '')}')
            """)

        self.logger.info(f"Added columns to {table_name}")

    def rename_column(
        self,
        table_name: str,
        old_name: str,
        new_name: str
    ):
        """컬럼 이름 변경"""
        path = self.table_paths.get(table_name)

        self.spark.sql(f"""
            ALTER TABLE delta.`{path}`
            RENAME COLUMN {old_name} TO {new_name}
        """)

    # =========================================================================
    # Statistics & Monitoring
    # =========================================================================

    def get_table_stats(self, table_name: str) -> Dict:
        """테이블 통계"""
        delta_table = self.get_delta_table(table_name)
        detail = delta_table.detail()

        detail_row = detail.collect()[0]

        return {
            "name": table_name,
            "location": detail_row.location,
            "num_files": detail_row.numFiles,
            "size_bytes": detail_row.sizeInBytes,
            "size_mb": detail_row.sizeInBytes / (1024 * 1024),
            "partition_columns": detail_row.partitionColumns,
            "created_at": detail_row.createdAt,
            "last_modified": detail_row.lastModified
        }

    def get_all_table_stats(self) -> List[Dict]:
        """모든 테이블 통계"""
        stats = []
        for table_name in self.table_paths.keys():
            try:
                stats.append(self.get_table_stats(table_name))
            except Exception as e:
                self.logger.warning(f"Failed to get stats for {table_name}: {e}")
        return stats


# =============================================================================
# ETL Pipeline
# =============================================================================

class LakehouseETL:
    """Lakehouse ETL 파이프라인"""

    def __init__(self, manager: DeltaLakeManager):
        self.manager = manager
        self.spark = manager.spark
        self.logger = logging.getLogger(__name__)

    def bronze_to_silver_sensors(self):
        """Bronze -> Silver: 센서 데이터 정제"""
        bronze_df = self.manager.read_table("bronze.sensor_raw")

        # 데이터 정제
        silver_df = bronze_df \
            .filter(F.col("quality") >= 80) \
            .withColumn("is_outlier",
                F.when(
                    (F.col("value") < F.expr("percentile_approx(value, 0.01) OVER (PARTITION BY sensor_type)")) |
                    (F.col("value") > F.expr("percentile_approx(value, 0.99) OVER (PARTITION BY sensor_type)")),
                    True
                ).otherwise(False)
            ) \
            .withColumn("interpolated", F.lit(False)) \
            .withColumn("value_normalized",
                (F.col("value") - F.expr("min(value) OVER (PARTITION BY sensor_type)")) /
                (F.expr("max(value) OVER (PARTITION BY sensor_type)") - F.expr("min(value) OVER (PARTITION BY sensor_type)"))
            ) \
            .withColumn("quality_score", F.col("quality") / 100.0) \
            .select(
                "sensor_id", "sensor_type", "timestamp",
                "value", "value_normalized",
                "is_outlier", "interpolated", "quality_score",
                "year", "month", "day"
            )

        self.manager.write_batch("silver.sensor_cleaned", silver_df, mode="overwrite")
        self.logger.info("Completed Bronze -> Silver ETL for sensors")

    def silver_to_gold_features(self):
        """Silver -> Gold: Feature Store 생성"""
        silver_df = self.manager.read_table("silver.sensor_cleaned")

        # 1시간 단위 피처 집계
        features_df = silver_df \
            .withColumn("hour_bucket", F.date_trunc("hour", "timestamp")) \
            .groupBy("hour_bucket", "sensor_type") \
            .agg(
                F.mean("value").alias("mean_value"),
                F.stddev("value").alias("std_value"),
                F.min("value").alias("min_value"),
                F.max("value").alias("max_value")
            ) \
            .withColumn("entity_id", F.lit("plant-001")) \
            .withColumn("feature_timestamp", F.col("hour_bucket"))

        # 센서 타입별 피처 피벗
        pivoted = features_df.groupBy("entity_id", "feature_timestamp") \
            .pivot("sensor_type") \
            .agg(
                F.first("mean_value").alias("mean"),
                F.first("std_value").alias("std")
            )

        # 파티션 컬럼 추가
        pivoted = pivoted \
            .withColumn("year", F.year("feature_timestamp")) \
            .withColumn("month", F.month("feature_timestamp")) \
            .withColumn("day", F.dayofmonth("feature_timestamp"))

        self.manager.write_batch("gold.features", pivoted, mode="overwrite")
        self.logger.info("Completed Silver -> Gold ETL for features")

    def silver_to_gold_metrics(self):
        """Silver -> Gold: 시간별 메트릭 집계"""
        silver_df = self.manager.read_table("silver.sensor_cleaned")

        hourly_metrics = silver_df \
            .withColumn("hour", F.date_trunc("hour", "timestamp")) \
            .groupBy("hour", "sensor_type") \
            .agg(
                F.count("*").alias("count"),
                F.min("value").alias("min_value"),
                F.max("value").alias("max_value"),
                F.mean("value").alias("avg_value"),
                F.stddev("value").alias("std_value"),
                F.expr("percentile_approx(value, 0.50)").alias("percentile_50"),
                F.expr("percentile_approx(value, 0.95)").alias("percentile_95")
            ) \
            .withColumn("year", F.year("hour")) \
            .withColumn("month", F.month("hour")) \
            .withColumn("day", F.dayofmonth("hour"))

        self.manager.write_batch("gold.metrics_hourly", hourly_metrics, mode="overwrite")
        self.logger.info("Completed Silver -> Gold ETL for hourly metrics")

    def run_full_pipeline(self):
        """전체 ETL 파이프라인 실행"""
        self.logger.info("Starting full ETL pipeline")

        self.bronze_to_silver_sensors()
        self.silver_to_gold_features()
        self.silver_to_gold_metrics()

        self.logger.info("Completed full ETL pipeline")
