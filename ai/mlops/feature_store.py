# =============================================================================
# SludgeAI MLOps - Feature Store with Feast
# Centralized Feature Management for ML
# =============================================================================

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import pandas as pd
import numpy as np
from feast import (
    Entity,
    Feature,
    FeatureView,
    FeatureStore,
    FileSource,
    Field,
    PushSource,
    RequestSource,
    ValueType
)
from feast.types import Float32, Float64, Int64, String, UnixTimestamp
from feast.on_demand_feature_view import on_demand_feature_view
from feast.infra.offline_stores.contrib.spark_offline_store.spark_source import SparkSource


# =============================================================================
# Configuration
# =============================================================================

@dataclass
class FeatureStoreConfig:
    """Feature Store 설정"""
    project: str = "sludge_ai"
    registry: str = "s3://sludge-ai-feast/registry.pb"
    provider: str = "aws"

    # Offline Store
    offline_store_type: str = "spark"
    offline_store_path: str = "s3://sludge-ai-lakehouse/features"

    # Online Store
    online_store_type: str = "redis"
    redis_host: str = "redis.sludge-ai.svc.cluster.local"
    redis_port: int = 6379

    # Feature TTL
    feature_ttl_days: int = 365


# =============================================================================
# Entity Definitions
# =============================================================================

class SludgeAIEntities:
    """SludgeAI 엔티티 정의"""

    # 건조기 엔티티
    dryer = Entity(
        name="dryer_id",
        description="Sludge dryer unit identifier",
        value_type=ValueType.STRING
    )

    # 배치 엔티티
    batch = Entity(
        name="batch_id",
        description="Drying batch identifier",
        value_type=ValueType.STRING
    )

    # 센서 엔티티
    sensor = Entity(
        name="sensor_id",
        description="Sensor identifier",
        value_type=ValueType.STRING
    )


# =============================================================================
# Feature Definitions
# =============================================================================

class SludgeAIFeatureViews:
    """SludgeAI 피처 뷰 정의"""

    @staticmethod
    def create_sensor_features(config: FeatureStoreConfig) -> FeatureView:
        """센서 피처 뷰"""
        sensor_source = SparkSource(
            path=f"{config.offline_store_path}/sensor_features",
            timestamp_field="event_timestamp",
            created_timestamp_column="created_timestamp"
        )

        return FeatureView(
            name="sensor_features",
            entities=[SludgeAIEntities.dryer],
            ttl=timedelta(days=config.feature_ttl_days),
            schema=[
                Field(name="temperature", dtype=Float32),
                Field(name="humidity", dtype=Float32),
                Field(name="moisture_in", dtype=Float32),
                Field(name="moisture_out", dtype=Float32),
                Field(name="airflow", dtype=Float32),
                Field(name="pressure", dtype=Float32),
                Field(name="energy_consumption", dtype=Float32),
            ],
            source=sensor_source,
            online=True,
            tags={"team": "ml", "version": "v1"}
        )

    @staticmethod
    def create_aggregated_features(config: FeatureStoreConfig) -> FeatureView:
        """집계 피처 뷰"""
        agg_source = SparkSource(
            path=f"{config.offline_store_path}/aggregated_features",
            timestamp_field="event_timestamp"
        )

        return FeatureView(
            name="aggregated_features",
            entities=[SludgeAIEntities.dryer],
            ttl=timedelta(days=config.feature_ttl_days),
            schema=[
                # 1시간 집계
                Field(name="temperature_mean_1h", dtype=Float32),
                Field(name="temperature_std_1h", dtype=Float32),
                Field(name="temperature_min_1h", dtype=Float32),
                Field(name="temperature_max_1h", dtype=Float32),

                Field(name="moisture_in_mean_1h", dtype=Float32),
                Field(name="moisture_out_mean_1h", dtype=Float32),
                Field(name="drying_rate_1h", dtype=Float32),

                Field(name="energy_consumption_1h", dtype=Float32),
                Field(name="energy_efficiency_1h", dtype=Float32),

                # 24시간 집계
                Field(name="temperature_mean_24h", dtype=Float32),
                Field(name="moisture_reduction_24h", dtype=Float32),
                Field(name="total_energy_24h", dtype=Float32),
            ],
            source=agg_source,
            online=True
        )

    @staticmethod
    def create_batch_features(config: FeatureStoreConfig) -> FeatureView:
        """배치 피처 뷰"""
        batch_source = SparkSource(
            path=f"{config.offline_store_path}/batch_features",
            timestamp_field="event_timestamp"
        )

        return FeatureView(
            name="batch_features",
            entities=[SludgeAIEntities.batch],
            ttl=timedelta(days=config.feature_ttl_days),
            schema=[
                Field(name="initial_moisture", dtype=Float32),
                Field(name="target_moisture", dtype=Float32),
                Field(name="sludge_type", dtype=String),
                Field(name="sludge_weight_kg", dtype=Float32),
                Field(name="expected_duration_hours", dtype=Float32),
                Field(name="start_temperature", dtype=Float32),
            ],
            source=batch_source,
            online=True
        )

    @staticmethod
    def create_prediction_features(config: FeatureStoreConfig) -> FeatureView:
        """예측 피처 뷰 (모델 출력)"""
        prediction_source = SparkSource(
            path=f"{config.offline_store_path}/prediction_features",
            timestamp_field="event_timestamp"
        )

        return FeatureView(
            name="prediction_features",
            entities=[SludgeAIEntities.dryer],
            ttl=timedelta(hours=1),  # 짧은 TTL
            schema=[
                Field(name="predicted_moisture", dtype=Float32),
                Field(name="prediction_confidence", dtype=Float32),
                Field(name="predicted_completion_time", dtype=Float32),
                Field(name="recommended_temperature", dtype=Float32),
                Field(name="recommended_airflow", dtype=Float32),
                Field(name="anomaly_score", dtype=Float32),
            ],
            source=prediction_source,
            online=True
        )


# =============================================================================
# On-Demand Feature Views
# =============================================================================

# 실시간 계산 피처
@on_demand_feature_view(
    sources=[
        SludgeAIFeatureViews.create_sensor_features(FeatureStoreConfig()),
        SludgeAIFeatureViews.create_batch_features(FeatureStoreConfig())
    ],
    schema=[
        Field(name="drying_progress", dtype=Float32),
        Field(name="energy_per_moisture_reduction", dtype=Float32),
        Field(name="estimated_remaining_time", dtype=Float32),
    ]
)
def realtime_features(inputs: pd.DataFrame) -> pd.DataFrame:
    """실시간 계산 피처"""
    df = pd.DataFrame()

    # 건조 진행률
    initial = inputs["initial_moisture"]
    current = inputs["moisture_out"]
    target = inputs["target_moisture"]
    df["drying_progress"] = (initial - current) / (initial - target) * 100

    # 수분 감소당 에너지
    moisture_reduction = inputs["moisture_in"] - inputs["moisture_out"]
    df["energy_per_moisture_reduction"] = np.where(
        moisture_reduction > 0,
        inputs["energy_consumption"] / moisture_reduction,
        0
    )

    # 예상 남은 시간 (시간)
    remaining_moisture = current - target
    drying_rate = moisture_reduction  # %/hour
    df["estimated_remaining_time"] = np.where(
        drying_rate > 0,
        remaining_moisture / drying_rate,
        float('inf')
    )

    return df


# =============================================================================
# Feature Store Manager
# =============================================================================

class FeatureStoreManager:
    """Feature Store 관리자"""

    def __init__(self, config: FeatureStoreConfig = None):
        self.config = config or FeatureStoreConfig()
        self.logger = logging.getLogger(__name__)

        # Feast Feature Store 초기화
        self.fs = FeatureStore(repo_path=self._get_repo_path())

    def _get_repo_path(self) -> str:
        """Feature Store 저장소 경로"""
        return str(Path(__file__).parent / "feature_repo")

    def apply_feature_views(self):
        """피처 뷰 등록"""
        feature_views = [
            SludgeAIFeatureViews.create_sensor_features(self.config),
            SludgeAIFeatureViews.create_aggregated_features(self.config),
            SludgeAIFeatureViews.create_batch_features(self.config),
            SludgeAIFeatureViews.create_prediction_features(self.config),
        ]

        entities = [
            SludgeAIEntities.dryer,
            SludgeAIEntities.batch,
            SludgeAIEntities.sensor
        ]

        self.fs.apply(entities + feature_views)
        self.logger.info(f"Applied {len(feature_views)} feature views")

    def get_historical_features(
        self,
        entity_df: pd.DataFrame,
        feature_refs: List[str],
        full_feature_names: bool = True
    ) -> pd.DataFrame:
        """과거 피처 조회 (학습용)"""
        training_df = self.fs.get_historical_features(
            entity_df=entity_df,
            features=feature_refs,
            full_feature_names=full_feature_names
        ).to_df()

        self.logger.info(f"Retrieved {len(training_df)} rows of historical features")
        return training_df

    def get_online_features(
        self,
        entity_rows: List[Dict[str, Any]],
        feature_refs: List[str]
    ) -> Dict[str, Any]:
        """온라인 피처 조회 (추론용)"""
        feature_vector = self.fs.get_online_features(
            features=feature_refs,
            entity_rows=entity_rows
        ).to_dict()

        return feature_vector

    def materialize(
        self,
        start_date: datetime,
        end_date: datetime,
        feature_views: List[str] = None
    ):
        """피처 구체화 (Offline -> Online)"""
        self.fs.materialize(
            start_date=start_date,
            end_date=end_date,
            feature_views=feature_views
        )
        self.logger.info(f"Materialized features from {start_date} to {end_date}")

    def materialize_incremental(
        self,
        end_date: datetime,
        feature_views: List[str] = None
    ):
        """증분 구체화"""
        self.fs.materialize_incremental(
            end_date=end_date,
            feature_views=feature_views
        )
        self.logger.info(f"Incrementally materialized features to {end_date}")

    def push_features(
        self,
        feature_view_name: str,
        df: pd.DataFrame
    ):
        """피처 푸시 (실시간)"""
        self.fs.push(
            push_source_name=f"{feature_view_name}_push",
            df=df
        )
        self.logger.info(f"Pushed {len(df)} rows to {feature_view_name}")

    def list_feature_views(self) -> List[Dict]:
        """피처 뷰 목록"""
        views = self.fs.list_feature_views()
        return [
            {
                "name": fv.name,
                "entities": [e.name for e in fv.entities],
                "features": [f.name for f in fv.features],
                "ttl": str(fv.ttl),
                "online": fv.online
            }
            for fv in views
        ]

    def get_feature_statistics(
        self,
        feature_view_name: str,
        feature_name: str
    ) -> Dict:
        """피처 통계"""
        # 피처 데이터 샘플링
        entity_df = pd.DataFrame({
            "dryer_id": ["dryer-001"],
            "event_timestamp": [datetime.now()]
        })

        df = self.get_historical_features(
            entity_df=entity_df,
            feature_refs=[f"{feature_view_name}:{feature_name}"]
        )

        col = df[f"{feature_view_name}__{feature_name}"]

        return {
            "count": len(col),
            "mean": col.mean(),
            "std": col.std(),
            "min": col.min(),
            "max": col.max(),
            "null_count": col.isnull().sum()
        }


# =============================================================================
# Feature Engineering Pipeline
# =============================================================================

class FeatureEngineeringPipeline:
    """피처 엔지니어링 파이프라인"""

    def __init__(self, fs_manager: FeatureStoreManager):
        self.fs_manager = fs_manager
        self.logger = logging.getLogger(__name__)

    def compute_sensor_features(self, raw_df: pd.DataFrame) -> pd.DataFrame:
        """센서 피처 계산"""
        df = raw_df.copy()

        # 기본 피처 변환
        df["event_timestamp"] = pd.to_datetime(df["timestamp"])
        df["created_timestamp"] = datetime.now()

        # 결측치 처리
        numeric_cols = df.select_dtypes(include=[np.number]).columns
        df[numeric_cols] = df[numeric_cols].fillna(method='ffill').fillna(0)

        return df

    def compute_aggregated_features(
        self,
        sensor_df: pd.DataFrame,
        windows: List[str] = ["1h", "24h"]
    ) -> pd.DataFrame:
        """집계 피처 계산"""
        df = sensor_df.copy()
        df = df.set_index("event_timestamp")

        result_dfs = []

        for window in windows:
            # 롤링 집계
            agg = df.groupby("dryer_id").rolling(window).agg({
                "temperature": ["mean", "std", "min", "max"],
                "moisture_in": "mean",
                "moisture_out": "mean",
                "energy_consumption": "sum"
            })

            # 컬럼명 정리
            agg.columns = [f"{col[0]}_{col[1]}_{window}" for col in agg.columns]
            result_dfs.append(agg)

        result = pd.concat(result_dfs, axis=1).reset_index()

        # 파생 피처
        result["drying_rate_1h"] = (
            result["moisture_in_mean_1h"] - result["moisture_out_mean_1h"]
        )
        result["energy_efficiency_1h"] = np.where(
            result["drying_rate_1h"] > 0,
            result["drying_rate_1h"] / result["energy_consumption_sum_1h"],
            0
        )

        return result

    def compute_batch_features(self, batch_df: pd.DataFrame) -> pd.DataFrame:
        """배치 피처 계산"""
        df = batch_df.copy()

        df["event_timestamp"] = pd.to_datetime(df["start_time"])
        df["expected_duration_hours"] = (
            df["expected_end_time"] - df["start_time"]
        ).dt.total_seconds() / 3600

        return df

    def run_pipeline(
        self,
        raw_sensor_df: pd.DataFrame,
        batch_df: pd.DataFrame
    ) -> Dict[str, pd.DataFrame]:
        """전체 파이프라인 실행"""
        self.logger.info("Starting feature engineering pipeline")

        # 센서 피처
        sensor_features = self.compute_sensor_features(raw_sensor_df)
        self.logger.info(f"Computed sensor features: {len(sensor_features)} rows")

        # 집계 피처
        agg_features = self.compute_aggregated_features(sensor_features)
        self.logger.info(f"Computed aggregated features: {len(agg_features)} rows")

        # 배치 피처
        batch_features = self.compute_batch_features(batch_df)
        self.logger.info(f"Computed batch features: {len(batch_features)} rows")

        return {
            "sensor_features": sensor_features,
            "aggregated_features": agg_features,
            "batch_features": batch_features
        }


# =============================================================================
# Training Data Generator
# =============================================================================

class TrainingDataGenerator:
    """학습 데이터 생성기"""

    def __init__(self, fs_manager: FeatureStoreManager):
        self.fs_manager = fs_manager
        self.logger = logging.getLogger(__name__)

    def generate_training_data(
        self,
        entity_df: pd.DataFrame,
        feature_refs: List[str],
        label_column: str = None
    ) -> pd.DataFrame:
        """학습 데이터 생성"""
        # 과거 피처 조회
        training_df = self.fs_manager.get_historical_features(
            entity_df=entity_df,
            feature_refs=feature_refs
        )

        # 결측치 처리
        training_df = training_df.dropna()

        # 레이블 분리
        if label_column:
            X = training_df.drop(columns=[label_column])
            y = training_df[label_column]
            return X, y

        return training_df

    def generate_lstm_sequences(
        self,
        df: pd.DataFrame,
        sequence_length: int = 24,
        target_column: str = "moisture_out"
    ) -> tuple:
        """LSTM용 시퀀스 데이터 생성"""
        feature_columns = [c for c in df.columns if c != target_column]

        X, y = [], []
        for i in range(len(df) - sequence_length):
            X.append(df[feature_columns].iloc[i:i+sequence_length].values)
            y.append(df[target_column].iloc[i+sequence_length])

        return np.array(X), np.array(y)


# =============================================================================
# Feature Monitoring
# =============================================================================

class FeatureMonitor:
    """피처 모니터링"""

    def __init__(self, fs_manager: FeatureStoreManager):
        self.fs_manager = fs_manager
        self.logger = logging.getLogger(__name__)

    def detect_drift(
        self,
        feature_view: str,
        feature_name: str,
        reference_df: pd.DataFrame,
        current_df: pd.DataFrame,
        threshold: float = 0.1
    ) -> Dict:
        """피처 드리프트 감지"""
        from scipy import stats

        ref_values = reference_df[feature_name].dropna()
        cur_values = current_df[feature_name].dropna()

        # KS 테스트
        ks_stat, p_value = stats.ks_2samp(ref_values, cur_values)

        is_drifted = p_value < threshold

        return {
            "feature": feature_name,
            "ks_statistic": ks_stat,
            "p_value": p_value,
            "is_drifted": is_drifted,
            "threshold": threshold
        }

    def check_data_quality(
        self,
        df: pd.DataFrame,
        feature_view: str
    ) -> Dict:
        """데이터 품질 체크"""
        issues = []

        for col in df.columns:
            # NULL 체크
            null_ratio = df[col].isnull().sum() / len(df)
            if null_ratio > 0.05:
                issues.append({
                    "feature": col,
                    "issue": "high_null_ratio",
                    "value": null_ratio
                })

            # 이상치 체크 (IQR)
            if df[col].dtype in [np.float64, np.int64]:
                Q1 = df[col].quantile(0.25)
                Q3 = df[col].quantile(0.75)
                IQR = Q3 - Q1
                outliers = ((df[col] < Q1 - 1.5*IQR) | (df[col] > Q3 + 1.5*IQR)).sum()
                outlier_ratio = outliers / len(df)

                if outlier_ratio > 0.01:
                    issues.append({
                        "feature": col,
                        "issue": "outliers",
                        "value": outlier_ratio
                    })

        return {
            "feature_view": feature_view,
            "total_rows": len(df),
            "issues": issues,
            "is_healthy": len(issues) == 0
        }
