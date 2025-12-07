"""
Feast Feature Store 통합

슬러지 건조 공정의 피처를 관리하고 제공합니다.

주요 기능:
1. 피처 정의 및 레지스트리
2. 오프라인 스토어 (배치 학습용)
3. 온라인 스토어 (실시간 추론용)
4. 피처 서빙 API
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


# ============================================================
# Feature Definitions
# ============================================================

class FeatureDefinition:
    """피처 정의"""

    def __init__(
        self,
        name: str,
        dtype: str,
        description: str,
        source: str,
        aggregations: Optional[List[str]] = None,
        ttl_hours: int = 24,
    ):
        self.name = name
        self.dtype = dtype
        self.description = description
        self.source = source
        self.aggregations = aggregations or []
        self.ttl_hours = ttl_hours


# 센서 피처 정의
SENSOR_FEATURES = [
    FeatureDefinition(
        name="moisture_content",
        dtype="float64",
        description="현재 수분 함량 (%)",
        source="sensor",
        aggregations=["mean", "std", "min", "max"],
    ),
    FeatureDefinition(
        name="dryer_temperature",
        dtype="float64",
        description="건조기 온도 (°C)",
        source="sensor",
        aggregations=["mean", "std", "min", "max"],
    ),
    FeatureDefinition(
        name="inlet_temperature",
        dtype="float64",
        description="입구 온도 (°C)",
        source="sensor",
        aggregations=["mean", "min", "max"],
    ),
    FeatureDefinition(
        name="outlet_temperature",
        dtype="float64",
        description="출구 온도 (°C)",
        source="sensor",
        aggregations=["mean", "min", "max"],
    ),
    FeatureDefinition(
        name="air_flow_rate",
        dtype="float64",
        description="공기 유량 (m³/min)",
        source="sensor",
        aggregations=["mean", "std"],
    ),
    FeatureDefinition(
        name="paddle_speed",
        dtype="float64",
        description="패들 속도 (RPM)",
        source="sensor",
        aggregations=["mean"],
    ),
    FeatureDefinition(
        name="energy_consumption",
        dtype="float64",
        description="에너지 소비량 (kWh)",
        source="sensor",
        aggregations=["sum", "mean"],
    ),
    FeatureDefinition(
        name="humidity",
        dtype="float64",
        description="습도 (%)",
        source="sensor",
        aggregations=["mean", "std"],
    ),
    FeatureDefinition(
        name="pressure",
        dtype="float64",
        description="압력 (kPa)",
        source="sensor",
        aggregations=["mean", "min", "max"],
    ),
]

# 파생 피처 정의
DERIVED_FEATURES = [
    FeatureDefinition(
        name="temperature_gradient",
        dtype="float64",
        description="입출구 온도 차이",
        source="derived",
    ),
    FeatureDefinition(
        name="moisture_change_rate",
        dtype="float64",
        description="수분 변화율 (%/hour)",
        source="derived",
    ),
    FeatureDefinition(
        name="energy_efficiency",
        dtype="float64",
        description="에너지 효율 (% moisture removed / kWh)",
        source="derived",
    ),
    FeatureDefinition(
        name="drying_rate",
        dtype="float64",
        description="건조 속도 (kg water / hour)",
        source="derived",
    ),
    FeatureDefinition(
        name="time_to_target",
        dtype="float64",
        description="목표 도달 예상 시간 (minutes)",
        source="derived",
    ),
]


# ============================================================
# Feature Store
# ============================================================

class SludgeFeatureStore:
    """
    슬러지 건조 공정 Feature Store

    사용법:
        store = SludgeFeatureStore()

        # 피처 등록
        store.register_features(sensor_data)

        # 온라인 피처 조회
        features = store.get_online_features(entity_id="batch_001")

        # 오프라인 피처 조회 (학습용)
        training_data = store.get_historical_features(
            entity_ids=["batch_001", "batch_002"],
            start_time=datetime(2025, 1, 1),
            end_time=datetime(2025, 1, 31),
        )
    """

    def __init__(
        self,
        offline_store_path: str = "data/feature_store/offline",
        online_store_type: str = "redis",
        redis_url: Optional[str] = None,
    ):
        self.offline_store_path = Path(offline_store_path)
        self.offline_store_path.mkdir(parents=True, exist_ok=True)

        self.online_store_type = online_store_type
        self.redis_url = redis_url or "redis://localhost:6379"

        # 피처 레지스트리
        self.feature_registry: Dict[str, FeatureDefinition] = {}
        self._register_default_features()

        # 온라인 스토어 연결
        self._online_store = self._connect_online_store()

        logger.info(f"Feature Store initialized: {len(self.feature_registry)} features registered")

    def _register_default_features(self):
        """기본 피처 등록"""
        for feature in SENSOR_FEATURES + DERIVED_FEATURES:
            self.feature_registry[feature.name] = feature

    def _connect_online_store(self) -> Optional[Any]:
        """온라인 스토어 연결"""
        if self.online_store_type == "redis":
            try:
                import redis
                client = redis.from_url(self.redis_url)
                client.ping()
                logger.info("Connected to Redis online store")
                return client
            except Exception as e:
                logger.warning(f"Redis connection failed: {e}, using in-memory store")
                return {}
        return {}

    # ========================================
    # Feature Registration
    # ========================================

    def register_features(
        self,
        data: pd.DataFrame,
        entity_id: str,
        timestamp: Optional[datetime] = None,
    ) -> None:
        """
        피처 등록 (온라인 + 오프라인)

        Args:
            data: 센서 데이터 DataFrame
            entity_id: 엔티티 ID (예: batch_id)
            timestamp: 타임스탬프
        """
        timestamp = timestamp or datetime.now()

        # 파생 피처 계산
        enriched_data = self._compute_derived_features(data)

        # 온라인 스토어에 저장
        self._save_to_online_store(entity_id, enriched_data, timestamp)

        # 오프라인 스토어에 저장
        self._save_to_offline_store(entity_id, enriched_data, timestamp)

        logger.debug(f"Features registered for {entity_id}")

    def _compute_derived_features(self, data: pd.DataFrame) -> pd.DataFrame:
        """파생 피처 계산"""
        df = data.copy()

        # 온도 구배
        if "inlet_temperature" in df.columns and "outlet_temperature" in df.columns:
            df["temperature_gradient"] = df["inlet_temperature"] - df["outlet_temperature"]

        # 수분 변화율
        if "moisture_content" in df.columns and len(df) > 1:
            df["moisture_change_rate"] = df["moisture_content"].diff() / (1/60)  # per hour

        # 에너지 효율
        if "energy_consumption" in df.columns and "moisture_content" in df.columns:
            moisture_removed = df["moisture_content"].diff().abs()
            energy_used = df["energy_consumption"].diff()
            df["energy_efficiency"] = moisture_removed / (energy_used + 1e-6)

        # 건조 속도 (가정: 1000kg 배치)
        if "moisture_content" in df.columns:
            df["drying_rate"] = -df["moisture_content"].diff() * 10  # kg water/hour

        return df

    def _save_to_online_store(
        self,
        entity_id: str,
        data: pd.DataFrame,
        timestamp: datetime,
    ) -> None:
        """온라인 스토어에 저장"""
        if isinstance(self._online_store, dict):
            # In-memory store
            self._online_store[entity_id] = {
                "features": data.iloc[-1].to_dict() if len(data) > 0 else {},
                "timestamp": timestamp.isoformat(),
            }
        else:
            # Redis store
            import json
            key = f"sludge:features:{entity_id}"
            value = {
                "features": data.iloc[-1].to_dict() if len(data) > 0 else {},
                "timestamp": timestamp.isoformat(),
            }
            self._online_store.setex(
                key,
                timedelta(hours=24),
                json.dumps(value, default=str),
            )

    def _save_to_offline_store(
        self,
        entity_id: str,
        data: pd.DataFrame,
        timestamp: datetime,
    ) -> None:
        """오프라인 스토어에 저장 (Parquet)"""
        date_str = timestamp.strftime("%Y-%m-%d")
        output_path = self.offline_store_path / f"date={date_str}" / f"{entity_id}.parquet"
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # 타임스탬프 추가
        data = data.copy()
        data["entity_id"] = entity_id
        data["event_timestamp"] = timestamp

        # Parquet 저장 (append 모드)
        if output_path.exists():
            existing = pd.read_parquet(output_path)
            data = pd.concat([existing, data], ignore_index=True)

        data.to_parquet(output_path, index=False)

    # ========================================
    # Online Feature Retrieval
    # ========================================

    def get_online_features(
        self,
        entity_id: str,
        feature_names: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        온라인 피처 조회 (실시간 추론용)

        Args:
            entity_id: 엔티티 ID
            feature_names: 조회할 피처 목록 (None이면 전체)

        Returns:
            피처 딕셔너리
        """
        if isinstance(self._online_store, dict):
            data = self._online_store.get(entity_id, {})
            features = data.get("features", {})
        else:
            import json
            key = f"sludge:features:{entity_id}"
            raw = self._online_store.get(key)
            if raw:
                data = json.loads(raw)
                features = data.get("features", {})
            else:
                features = {}

        if feature_names:
            features = {k: v for k, v in features.items() if k in feature_names}

        return features

    def get_online_features_batch(
        self,
        entity_ids: List[str],
        feature_names: Optional[List[str]] = None,
    ) -> pd.DataFrame:
        """배치 온라인 피처 조회"""
        results = []
        for entity_id in entity_ids:
            features = self.get_online_features(entity_id, feature_names)
            features["entity_id"] = entity_id
            results.append(features)

        return pd.DataFrame(results)

    # ========================================
    # Offline Feature Retrieval
    # ========================================

    def get_historical_features(
        self,
        entity_ids: List[str],
        start_time: datetime,
        end_time: datetime,
        feature_names: Optional[List[str]] = None,
    ) -> pd.DataFrame:
        """
        오프라인 피처 조회 (배치 학습용)

        Args:
            entity_ids: 엔티티 ID 목록
            start_time: 시작 시간
            end_time: 종료 시간
            feature_names: 조회할 피처 목록

        Returns:
            피처 DataFrame
        """
        dfs = []

        # 날짜 범위 파티션 조회
        current_date = start_time.date()
        end_date = end_time.date()

        while current_date <= end_date:
            date_str = current_date.strftime("%Y-%m-%d")
            partition_path = self.offline_store_path / f"date={date_str}"

            if partition_path.exists():
                for entity_id in entity_ids:
                    file_path = partition_path / f"{entity_id}.parquet"
                    if file_path.exists():
                        df = pd.read_parquet(file_path)
                        dfs.append(df)

            current_date += timedelta(days=1)

        if not dfs:
            return pd.DataFrame()

        result = pd.concat(dfs, ignore_index=True)

        # 시간 필터링
        result = result[
            (result["event_timestamp"] >= start_time) &
            (result["event_timestamp"] <= end_time)
        ]

        # 피처 필터링
        if feature_names:
            columns = ["entity_id", "event_timestamp"] + feature_names
            columns = [c for c in columns if c in result.columns]
            result = result[columns]

        return result

    # ========================================
    # Feature Aggregation
    # ========================================

    def get_aggregated_features(
        self,
        entity_id: str,
        window_hours: int = 24,
        aggregations: Optional[Dict[str, List[str]]] = None,
    ) -> Dict[str, float]:
        """
        집계 피처 조회

        Args:
            entity_id: 엔티티 ID
            window_hours: 집계 윈도우 (시간)
            aggregations: 피처별 집계 함수

        Returns:
            집계된 피처
        """
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=window_hours)

        df = self.get_historical_features(
            entity_ids=[entity_id],
            start_time=start_time,
            end_time=end_time,
        )

        if df.empty:
            return {}

        result = {}

        if aggregations is None:
            # 기본 집계 사용
            aggregations = {
                feat.name: feat.aggregations
                for feat in SENSOR_FEATURES
                if feat.aggregations
            }

        for feature, agg_funcs in aggregations.items():
            if feature in df.columns:
                for agg in agg_funcs:
                    key = f"{feature}_{agg}_{window_hours}h"
                    if agg == "mean":
                        result[key] = df[feature].mean()
                    elif agg == "std":
                        result[key] = df[feature].std()
                    elif agg == "min":
                        result[key] = df[feature].min()
                    elif agg == "max":
                        result[key] = df[feature].max()
                    elif agg == "sum":
                        result[key] = df[feature].sum()

        return result

    # ========================================
    # Feature Vector Generation
    # ========================================

    def get_feature_vector(
        self,
        entity_id: str,
        include_aggregations: bool = True,
    ) -> np.ndarray:
        """
        추론용 피처 벡터 생성

        Args:
            entity_id: 엔티티 ID
            include_aggregations: 집계 피처 포함 여부

        Returns:
            피처 벡터 (numpy array)
        """
        # 현재 피처
        current = self.get_online_features(entity_id)

        # 집계 피처
        if include_aggregations:
            agg_1h = self.get_aggregated_features(entity_id, window_hours=1)
            agg_24h = self.get_aggregated_features(entity_id, window_hours=24)
            current.update(agg_1h)
            current.update(agg_24h)

        # 피처 순서 고정
        feature_order = [
            "moisture_content", "dryer_temperature", "inlet_temperature",
            "outlet_temperature", "air_flow_rate", "paddle_speed",
            "energy_consumption", "humidity", "pressure",
            "temperature_gradient", "moisture_change_rate", "energy_efficiency",
        ]

        vector = []
        for feat in feature_order:
            if feat in current:
                vector.append(float(current[feat]))
            else:
                vector.append(0.0)

        return np.array(vector, dtype=np.float32)

    # ========================================
    # Feature Registry
    # ========================================

    def list_features(self) -> List[Dict[str, Any]]:
        """등록된 피처 목록"""
        return [
            {
                "name": f.name,
                "dtype": f.dtype,
                "description": f.description,
                "source": f.source,
                "aggregations": f.aggregations,
            }
            for f in self.feature_registry.values()
        ]

    def get_feature_info(self, feature_name: str) -> Optional[Dict[str, Any]]:
        """피처 정보 조회"""
        if feature_name in self.feature_registry:
            f = self.feature_registry[feature_name]
            return {
                "name": f.name,
                "dtype": f.dtype,
                "description": f.description,
                "source": f.source,
                "aggregations": f.aggregations,
            }
        return None


# ============================================================
# Feature Store Service (FastAPI)
# ============================================================

def create_feature_store_router():
    """Feature Store API 라우터 생성"""
    from fastapi import APIRouter, HTTPException
    from pydantic import BaseModel
    from typing import List, Optional

    router = APIRouter(prefix="/api/v1/features", tags=["features"])
    store = SludgeFeatureStore()

    class FeatureRequest(BaseModel):
        entity_id: str
        feature_names: Optional[List[str]] = None

    class BatchFeatureRequest(BaseModel):
        entity_ids: List[str]
        feature_names: Optional[List[str]] = None

    @router.get("/list")
    async def list_features():
        """피처 목록 조회"""
        return {"features": store.list_features()}

    @router.get("/info/{feature_name}")
    async def get_feature_info(feature_name: str):
        """피처 정보 조회"""
        info = store.get_feature_info(feature_name)
        if not info:
            raise HTTPException(status_code=404, detail="Feature not found")
        return info

    @router.post("/online")
    async def get_online_features(request: FeatureRequest):
        """온라인 피처 조회"""
        features = store.get_online_features(
            entity_id=request.entity_id,
            feature_names=request.feature_names,
        )
        return {"entity_id": request.entity_id, "features": features}

    @router.post("/online/batch")
    async def get_online_features_batch(request: BatchFeatureRequest):
        """배치 온라인 피처 조회"""
        df = store.get_online_features_batch(
            entity_ids=request.entity_ids,
            feature_names=request.feature_names,
        )
        return {"data": df.to_dict(orient="records")}

    @router.post("/vector/{entity_id}")
    async def get_feature_vector(entity_id: str):
        """피처 벡터 생성"""
        vector = store.get_feature_vector(entity_id)
        return {"entity_id": entity_id, "vector": vector.tolist()}

    return router
