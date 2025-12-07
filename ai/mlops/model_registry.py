"""
MLflow 모델 레지스트리 모듈

모델 버전 관리 및 스테이지 전환을 담당합니다.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

import mlflow
from mlflow.tracking import MlflowClient
from mlflow.entities.model_registry import ModelVersion
import torch.nn as nn

logger = logging.getLogger(__name__)


# ============================================================
# 설정
# ============================================================

class ModelStage(str, Enum):
    """모델 스테이지"""
    NONE = "None"
    STAGING = "Staging"
    PRODUCTION = "Production"
    ARCHIVED = "Archived"


@dataclass
class ModelInfo:
    """모델 정보"""
    name: str
    version: str
    stage: ModelStage
    source: str  # 아티팩트 경로
    run_id: str
    created_at: datetime
    description: Optional[str] = None
    tags: Dict[str, str] = None


# ============================================================
# 모델 레지스트리
# ============================================================

class ModelRegistry:
    """
    MLflow 모델 레지스트리 관리자

    사용법:
        registry = ModelRegistry()

        # 모델 등록
        version = registry.register_model(
            run_id="abc123",
            artifact_path="model",
            name="lstm_predictor"
        )

        # 프로덕션 전환
        registry.transition_stage("lstm_predictor", version, ModelStage.PRODUCTION)

        # 최신 프로덕션 모델 로드
        model = registry.load_model("lstm_predictor", stage=ModelStage.PRODUCTION)
    """

    def __init__(self, tracking_uri: Optional[str] = None):
        if tracking_uri:
            mlflow.set_tracking_uri(tracking_uri)
        self._client = MlflowClient()

    def register_model(
        self,
        run_id: str,
        artifact_path: str,
        name: str,
        description: Optional[str] = None,
        tags: Optional[Dict[str, str]] = None
    ) -> str:
        """
        모델 등록

        Args:
            run_id: MLflow 실행 ID
            artifact_path: 아티팩트 경로
            name: 모델 이름
            description: 설명
            tags: 태그

        Returns:
            등록된 모델 버전
        """
        model_uri = f"runs:/{run_id}/{artifact_path}"

        # 모델 등록
        result = mlflow.register_model(model_uri, name)

        # 설명 추가
        if description:
            self._client.update_model_version(
                name=name,
                version=result.version,
                description=description
            )

        # 태그 추가
        if tags:
            for key, value in tags.items():
                self._client.set_model_version_tag(
                    name=name,
                    version=result.version,
                    key=key,
                    value=value
                )

        logger.info(f"Registered model: {name} v{result.version}")
        return result.version

    def transition_stage(
        self,
        name: str,
        version: str,
        stage: ModelStage,
        archive_existing: bool = True
    ) -> None:
        """
        모델 스테이지 전환

        Args:
            name: 모델 이름
            version: 버전
            stage: 목표 스테이지
            archive_existing: 기존 모델 아카이브 여부
        """
        self._client.transition_model_version_stage(
            name=name,
            version=version,
            stage=stage.value,
            archive_existing_versions=archive_existing
        )

        logger.info(f"Transitioned {name} v{version} to {stage.value}")

    def get_latest_version(
        self,
        name: str,
        stage: Optional[ModelStage] = None
    ) -> Optional[ModelVersion]:
        """
        최신 모델 버전 조회

        Args:
            name: 모델 이름
            stage: 스테이지 필터

        Returns:
            최신 모델 버전 또는 None
        """
        stages = [stage.value] if stage else None
        versions = self._client.get_latest_versions(name, stages=stages)

        if not versions:
            return None

        return versions[0]

    def get_model_info(
        self,
        name: str,
        version: str
    ) -> Optional[ModelInfo]:
        """
        모델 정보 조회

        Args:
            name: 모델 이름
            version: 버전

        Returns:
            모델 정보 또는 None
        """
        try:
            mv = self._client.get_model_version(name, version)
            return ModelInfo(
                name=mv.name,
                version=mv.version,
                stage=ModelStage(mv.current_stage),
                source=mv.source,
                run_id=mv.run_id,
                created_at=datetime.fromtimestamp(mv.creation_timestamp / 1000),
                description=mv.description,
                tags=mv.tags,
            )
        except Exception as e:
            logger.error(f"Failed to get model info: {e}")
            return None

    def load_model(
        self,
        name: str,
        version: Optional[str] = None,
        stage: Optional[ModelStage] = None
    ) -> Any:
        """
        모델 로드

        Args:
            name: 모델 이름
            version: 버전 (None이면 최신)
            stage: 스테이지 (None이면 Production 우선)

        Returns:
            로드된 모델
        """
        if version:
            model_uri = f"models:/{name}/{version}"
        elif stage:
            model_uri = f"models:/{name}/{stage.value}"
        else:
            # Production 우선, 없으면 최신
            prod_version = self.get_latest_version(name, ModelStage.PRODUCTION)
            if prod_version:
                model_uri = f"models:/{name}/Production"
            else:
                latest = self.get_latest_version(name)
                if latest:
                    model_uri = f"models:/{name}/{latest.version}"
                else:
                    raise ValueError(f"No model found: {name}")

        logger.info(f"Loading model: {model_uri}")
        return mlflow.pytorch.load_model(model_uri)

    def list_models(self) -> List[str]:
        """등록된 모델 목록 조회"""
        return [rm.name for rm in self._client.search_registered_models()]

    def list_versions(
        self,
        name: str,
        stage: Optional[ModelStage] = None
    ) -> List[ModelVersion]:
        """
        모델 버전 목록 조회

        Args:
            name: 모델 이름
            stage: 스테이지 필터

        Returns:
            버전 목록
        """
        filter_string = f"name='{name}'"
        if stage:
            filter_string += f" and current_stage='{stage.value}'"

        return list(self._client.search_model_versions(filter_string))

    def delete_version(self, name: str, version: str) -> None:
        """모델 버전 삭제"""
        self._client.delete_model_version(name, version)
        logger.info(f"Deleted model: {name} v{version}")

    def delete_model(self, name: str) -> None:
        """모델 완전 삭제 (모든 버전)"""
        self._client.delete_registered_model(name)
        logger.info(f"Deleted all versions of model: {name}")

    def compare_models(
        self,
        name: str,
        version1: str,
        version2: str,
        metrics: List[str]
    ) -> Dict[str, Dict[str, float]]:
        """
        모델 버전 비교

        Args:
            name: 모델 이름
            version1: 비교 버전 1
            version2: 비교 버전 2
            metrics: 비교할 메트릭 목록

        Returns:
            버전별 메트릭
        """
        results = {}

        for version in [version1, version2]:
            mv = self._client.get_model_version(name, version)
            run = self._client.get_run(mv.run_id)

            results[version] = {
                metric: run.data.metrics.get(metric)
                for metric in metrics
            }

        return results


# ============================================================
# 편의 함수
# ============================================================

_default_registry: Optional[ModelRegistry] = None


def get_registry() -> ModelRegistry:
    """기본 레지스트리 조회"""
    global _default_registry
    if _default_registry is None:
        _default_registry = ModelRegistry()
    return _default_registry


def register_model(
    run_id: str,
    artifact_path: str,
    name: str,
    description: Optional[str] = None
) -> str:
    """편의 함수: 모델 등록"""
    return get_registry().register_model(run_id, artifact_path, name, description)


def transition_model_stage(
    name: str,
    version: str,
    stage: ModelStage
) -> None:
    """편의 함수: 스테이지 전환"""
    get_registry().transition_stage(name, version, stage)


def get_latest_model(
    name: str,
    stage: ModelStage = ModelStage.PRODUCTION
) -> Any:
    """편의 함수: 최신 모델 로드"""
    return get_registry().load_model(name, stage=stage)


# ============================================================
# 모델 배포 관리
# ============================================================

class ModelDeployer:
    """
    모델 배포 관리자

    카나리 배포, A/B 테스트 등을 지원합니다.
    """

    def __init__(self, registry: Optional[ModelRegistry] = None):
        self.registry = registry or get_registry()
        self._deployed_models: Dict[str, Dict] = {}

    def deploy_canary(
        self,
        model_name: str,
        new_version: str,
        traffic_percent: float = 10.0
    ) -> None:
        """
        카나리 배포

        Args:
            model_name: 모델 이름
            new_version: 새 버전
            traffic_percent: 새 버전 트래픽 비율 (%)
        """
        # 현재 프로덕션 버전 조회
        prod_version = self.registry.get_latest_version(
            model_name, ModelStage.PRODUCTION
        )

        self._deployed_models[model_name] = {
            "production": {
                "version": prod_version.version if prod_version else None,
                "traffic": 100 - traffic_percent,
            },
            "canary": {
                "version": new_version,
                "traffic": traffic_percent,
            },
        }

        # 새 버전을 Staging으로
        self.registry.transition_stage(
            model_name, new_version, ModelStage.STAGING
        )

        logger.info(
            f"Canary deployment: {model_name} v{new_version} "
            f"({traffic_percent}% traffic)"
        )

    def promote_canary(self, model_name: str) -> None:
        """카나리 모델을 프로덕션으로 승격"""
        if model_name not in self._deployed_models:
            raise ValueError(f"No canary deployment for: {model_name}")

        canary = self._deployed_models[model_name]["canary"]

        self.registry.transition_stage(
            model_name, canary["version"], ModelStage.PRODUCTION
        )

        del self._deployed_models[model_name]

        logger.info(f"Promoted canary to production: {model_name} v{canary['version']}")

    def rollback_canary(self, model_name: str) -> None:
        """카나리 배포 롤백"""
        if model_name not in self._deployed_models:
            raise ValueError(f"No canary deployment for: {model_name}")

        canary = self._deployed_models[model_name]["canary"]

        self.registry.transition_stage(
            model_name, canary["version"], ModelStage.ARCHIVED
        )

        del self._deployed_models[model_name]

        logger.info(f"Rolled back canary: {model_name} v{canary['version']}")

    def get_deployment_status(self, model_name: str) -> Optional[Dict]:
        """배포 상태 조회"""
        return self._deployed_models.get(model_name)
