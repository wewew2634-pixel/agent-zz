# =============================================================================
# MLflow Model Registry - KAIST Sludge AI Platform
# 모델 버전 관리 및 자동 배포
# =============================================================================

import os
import json
import hashlib
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable
from pathlib import Path

import mlflow
from mlflow.tracking import MlflowClient
from mlflow.models import infer_signature
import numpy as np


# =============================================================================
# Enums & Constants
# =============================================================================

class ModelStage(Enum):
    """모델 스테이지"""
    NONE = "None"
    STAGING = "Staging"
    PRODUCTION = "Production"
    ARCHIVED = "Archived"


class ModelType(Enum):
    """모델 유형"""
    LSTM_PREDICTOR = "lstm_predictor"
    TRANSFORMER_PREDICTOR = "transformer_predictor"
    AUTOENCODER_DETECTOR = "autoencoder_detector"
    RL_CONTROLLER = "rl_controller"
    ENSEMBLE = "ensemble"


# =============================================================================
# Data Classes
# =============================================================================

@dataclass
class ModelVersion:
    """모델 버전 정보"""
    name: str
    version: str
    stage: ModelStage
    run_id: str
    source: str
    created_at: datetime
    last_updated: datetime
    description: str = ""
    tags: dict = field(default_factory=dict)
    metrics: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "version": self.version,
            "stage": self.stage.value,
            "run_id": self.run_id,
            "source": self.source,
            "created_at": self.created_at.isoformat(),
            "last_updated": self.last_updated.isoformat(),
            "description": self.description,
            "tags": self.tags,
            "metrics": self.metrics
        }


@dataclass
class ExperimentRun:
    """실험 실행 정보"""
    run_id: str
    experiment_id: str
    experiment_name: str
    status: str
    start_time: datetime
    end_time: datetime | None
    metrics: dict
    params: dict
    tags: dict
    artifacts: list[str]


@dataclass
class DeploymentConfig:
    """배포 설정"""
    model_name: str
    version: str
    target_stage: ModelStage
    serving_endpoint: str
    replicas: int = 1
    resources: dict = field(default_factory=lambda: {
        "cpu": "1",
        "memory": "2Gi",
        "gpu": "0"
    })
    auto_scale: bool = False
    canary_percentage: float = 0.0


# =============================================================================
# Experiment Tracker
# =============================================================================

class ExperimentTracker:
    """MLflow 실험 추적기"""

    def __init__(
        self,
        tracking_uri: str = "http://localhost:5000",
        experiment_name: str = "sludge-ai"
    ):
        self.tracking_uri = tracking_uri
        self.experiment_name = experiment_name

        mlflow.set_tracking_uri(tracking_uri)
        mlflow.set_experiment(experiment_name)

        self.client = MlflowClient(tracking_uri)

    def start_run(
        self,
        run_name: str,
        tags: dict | None = None,
        description: str = ""
    ) -> str:
        """실험 실행 시작"""
        run = mlflow.start_run(run_name=run_name, tags=tags, description=description)
        return run.info.run_id

    def log_params(self, params: dict) -> None:
        """파라미터 로깅"""
        mlflow.log_params(params)

    def log_metrics(self, metrics: dict, step: int | None = None) -> None:
        """메트릭 로깅"""
        mlflow.log_metrics(metrics, step=step)

    def log_metric(self, key: str, value: float, step: int | None = None) -> None:
        """단일 메트릭 로깅"""
        mlflow.log_metric(key, value, step=step)

    def log_artifact(self, local_path: str, artifact_path: str | None = None) -> None:
        """아티팩트 로깅"""
        mlflow.log_artifact(local_path, artifact_path)

    def log_model(
        self,
        model: Any,
        artifact_path: str,
        signature: Any = None,
        input_example: Any = None,
        registered_model_name: str | None = None
    ) -> None:
        """모델 로깅"""
        # PyTorch 모델인 경우
        try:
            import torch
            if isinstance(model, torch.nn.Module):
                mlflow.pytorch.log_model(
                    model,
                    artifact_path,
                    signature=signature,
                    input_example=input_example,
                    registered_model_name=registered_model_name
                )
                return
        except ImportError:
            pass

        # 일반 Python 모델
        mlflow.pyfunc.log_model(
            artifact_path,
            python_model=model,
            signature=signature,
            input_example=input_example,
            registered_model_name=registered_model_name
        )

    def end_run(self, status: str = "FINISHED") -> None:
        """실험 실행 종료"""
        mlflow.end_run(status=status)

    def get_run(self, run_id: str) -> ExperimentRun:
        """실행 정보 조회"""
        run = self.client.get_run(run_id)

        return ExperimentRun(
            run_id=run.info.run_id,
            experiment_id=run.info.experiment_id,
            experiment_name=self.experiment_name,
            status=run.info.status,
            start_time=datetime.fromtimestamp(run.info.start_time / 1000),
            end_time=datetime.fromtimestamp(run.info.end_time / 1000) if run.info.end_time else None,
            metrics=dict(run.data.metrics),
            params=dict(run.data.params),
            tags=dict(run.data.tags),
            artifacts=[]
        )

    def search_runs(
        self,
        filter_string: str = "",
        order_by: list[str] | None = None,
        max_results: int = 100
    ) -> list[ExperimentRun]:
        """실험 검색"""
        experiment = mlflow.get_experiment_by_name(self.experiment_name)
        if not experiment:
            return []

        runs = self.client.search_runs(
            experiment_ids=[experiment.experiment_id],
            filter_string=filter_string,
            order_by=order_by or ["start_time DESC"],
            max_results=max_results
        )

        return [
            ExperimentRun(
                run_id=run.info.run_id,
                experiment_id=run.info.experiment_id,
                experiment_name=self.experiment_name,
                status=run.info.status,
                start_time=datetime.fromtimestamp(run.info.start_time / 1000),
                end_time=datetime.fromtimestamp(run.info.end_time / 1000) if run.info.end_time else None,
                metrics=dict(run.data.metrics),
                params=dict(run.data.params),
                tags=dict(run.data.tags),
                artifacts=[]
            )
            for run in runs
        ]


# =============================================================================
# Model Registry
# =============================================================================

class ModelRegistry:
    """MLflow 모델 레지스트리"""

    def __init__(self, tracking_uri: str = "http://localhost:5000"):
        self.tracking_uri = tracking_uri
        self.client = MlflowClient(tracking_uri)

    def register_model(
        self,
        model_uri: str,
        name: str,
        tags: dict | None = None,
        description: str = ""
    ) -> ModelVersion:
        """모델 등록"""
        # 모델 등록
        result = mlflow.register_model(model_uri, name)

        # 설명 및 태그 업데이트
        if description:
            self.client.update_model_version(
                name=name,
                version=result.version,
                description=description
            )

        if tags:
            for key, value in tags.items():
                self.client.set_model_version_tag(
                    name=name,
                    version=result.version,
                    key=key,
                    value=value
                )

        return self._to_model_version(
            self.client.get_model_version(name, result.version)
        )

    def get_model_version(self, name: str, version: str) -> ModelVersion:
        """모델 버전 조회"""
        mv = self.client.get_model_version(name, version)
        return self._to_model_version(mv)

    def get_latest_version(
        self,
        name: str,
        stage: ModelStage | None = None
    ) -> ModelVersion | None:
        """최신 버전 조회"""
        stages = [stage.value] if stage else None
        versions = self.client.get_latest_versions(name, stages=stages)

        if not versions:
            return None

        return self._to_model_version(versions[0])

    def get_all_versions(self, name: str) -> list[ModelVersion]:
        """모든 버전 조회"""
        versions = self.client.search_model_versions(f"name='{name}'")
        return [self._to_model_version(v) for v in versions]

    def transition_stage(
        self,
        name: str,
        version: str,
        stage: ModelStage,
        archive_existing: bool = True
    ) -> ModelVersion:
        """모델 스테이지 전환"""
        self.client.transition_model_version_stage(
            name=name,
            version=version,
            stage=stage.value,
            archive_existing_versions=archive_existing
        )

        return self.get_model_version(name, version)

    def delete_version(self, name: str, version: str) -> None:
        """모델 버전 삭제"""
        self.client.delete_model_version(name, version)

    def load_model(self, name: str, stage: ModelStage = ModelStage.PRODUCTION) -> Any:
        """모델 로드"""
        model_uri = f"models:/{name}/{stage.value}"
        return mlflow.pyfunc.load_model(model_uri)

    def compare_versions(
        self,
        name: str,
        version_a: str,
        version_b: str
    ) -> dict:
        """두 버전 비교"""
        v_a = self.get_model_version(name, version_a)
        v_b = self.get_model_version(name, version_b)

        comparison = {
            "version_a": version_a,
            "version_b": version_b,
            "metrics_comparison": {},
            "winner": None
        }

        # 메트릭 비교
        all_metrics = set(v_a.metrics.keys()) | set(v_b.metrics.keys())
        for metric in all_metrics:
            val_a = v_a.metrics.get(metric)
            val_b = v_b.metrics.get(metric)

            comparison["metrics_comparison"][metric] = {
                "version_a": val_a,
                "version_b": val_b,
                "difference": val_b - val_a if val_a and val_b else None
            }

        # 승자 결정 (MAPE 기준)
        if "mape" in v_a.metrics and "mape" in v_b.metrics:
            comparison["winner"] = version_a if v_a.metrics["mape"] < v_b.metrics["mape"] else version_b

        return comparison

    def _to_model_version(self, mv) -> ModelVersion:
        """MLflow ModelVersion을 내부 형식으로 변환"""
        # 메트릭 조회
        try:
            run = self.client.get_run(mv.run_id)
            metrics = dict(run.data.metrics)
        except Exception:
            metrics = {}

        return ModelVersion(
            name=mv.name,
            version=mv.version,
            stage=ModelStage(mv.current_stage),
            run_id=mv.run_id,
            source=mv.source,
            created_at=datetime.fromtimestamp(mv.creation_timestamp / 1000),
            last_updated=datetime.fromtimestamp(mv.last_updated_timestamp / 1000),
            description=mv.description or "",
            tags=dict(mv.tags) if hasattr(mv, 'tags') else {},
            metrics=metrics
        )


# =============================================================================
# Auto Deployment Pipeline
# =============================================================================

class DeploymentPipeline:
    """자동 배포 파이프라인"""

    def __init__(
        self,
        registry: ModelRegistry,
        min_improvement: float = 0.05,  # 최소 5% 개선
        auto_promote: bool = True
    ):
        self.registry = registry
        self.min_improvement = min_improvement
        self.auto_promote = auto_promote
        self._deployment_hooks: list[Callable] = []

    def register_hook(self, hook: Callable) -> None:
        """배포 훅 등록"""
        self._deployment_hooks.append(hook)

    def evaluate_and_deploy(
        self,
        model_name: str,
        new_version: str,
        validation_data: Any = None
    ) -> dict:
        """모델 평가 및 배포"""
        result = {
            "status": "pending",
            "new_version": new_version,
            "current_production": None,
            "evaluation": {},
            "deployed": False
        }

        # 현재 프로덕션 버전 확인
        current_prod = self.registry.get_latest_version(model_name, ModelStage.PRODUCTION)
        if current_prod:
            result["current_production"] = current_prod.version

        # 새 버전 조회
        new_mv = self.registry.get_model_version(model_name, new_version)

        # 평가
        if current_prod:
            comparison = self.registry.compare_versions(
                model_name,
                current_prod.version,
                new_version
            )
            result["evaluation"] = comparison

            # 개선 여부 확인
            if "mape" in comparison["metrics_comparison"]:
                mape_diff = comparison["metrics_comparison"]["mape"]["difference"]
                if mape_diff and mape_diff < -self.min_improvement:
                    # 개선됨 -> 스테이징으로 승격
                    self.registry.transition_stage(
                        model_name, new_version, ModelStage.STAGING
                    )
                    result["status"] = "staging"

                    if self.auto_promote:
                        # 자동 프로덕션 배포
                        self.registry.transition_stage(
                            model_name, new_version, ModelStage.PRODUCTION
                        )
                        result["status"] = "production"
                        result["deployed"] = True

                        # 훅 실행
                        for hook in self._deployment_hooks:
                            hook(model_name, new_version, result)
                else:
                    result["status"] = "rejected"
                    result["reason"] = f"Improvement ({-mape_diff:.2%}) below threshold ({self.min_improvement:.2%})"
        else:
            # 첫 번째 프로덕션 버전
            self.registry.transition_stage(
                model_name, new_version, ModelStage.PRODUCTION
            )
            result["status"] = "production"
            result["deployed"] = True

        return result

    def rollback(self, model_name: str) -> dict:
        """롤백 (이전 버전으로)"""
        versions = self.registry.get_all_versions(model_name)

        # 프로덕션 버전 찾기
        prod_version = None
        previous_version = None

        for v in sorted(versions, key=lambda x: x.version, reverse=True):
            if v.stage == ModelStage.PRODUCTION:
                prod_version = v
            elif v.stage == ModelStage.ARCHIVED and prod_version:
                previous_version = v
                break

        if not previous_version:
            return {"status": "failed", "reason": "No previous version to rollback to"}

        # 현재 프로덕션 아카이브
        self.registry.transition_stage(
            model_name, prod_version.version, ModelStage.ARCHIVED
        )

        # 이전 버전 프로덕션으로
        self.registry.transition_stage(
            model_name, previous_version.version, ModelStage.PRODUCTION
        )

        return {
            "status": "success",
            "rolled_back_from": prod_version.version,
            "rolled_back_to": previous_version.version
        }


# =============================================================================
# FastAPI Router
# =============================================================================

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1/mlflow", tags=["MLflow"])

# 글로벌 인스턴스
tracker = ExperimentTracker()
registry = ModelRegistry()
pipeline = DeploymentPipeline(registry)


class RegisterModelRequest(BaseModel):
    model_uri: str
    name: str
    description: str = ""
    tags: dict = {}


class TransitionStageRequest(BaseModel):
    name: str
    version: str
    stage: str
    archive_existing: bool = True


class DeployRequest(BaseModel):
    model_name: str
    version: str


@router.get("/models")
async def list_registered_models():
    """등록된 모델 목록"""
    try:
        models = registry.client.search_registered_models()
        return {
            "models": [
                {
                    "name": m.name,
                    "latest_versions": [
                        {"version": v.version, "stage": v.current_stage}
                        for v in m.latest_versions
                    ]
                }
                for m in models
            ]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/models/{name}/versions")
async def get_model_versions(name: str):
    """모델 버전 목록"""
    try:
        versions = registry.get_all_versions(name)
        return {"versions": [v.to_dict() for v in versions]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/models/{name}/versions/{version}")
async def get_model_version(name: str, version: str):
    """모델 버전 상세"""
    try:
        mv = registry.get_model_version(name, version)
        return mv.to_dict()
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/models/register")
async def register_model(request: RegisterModelRequest):
    """모델 등록"""
    try:
        mv = registry.register_model(
            model_uri=request.model_uri,
            name=request.name,
            description=request.description,
            tags=request.tags
        )
        return mv.to_dict()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/models/transition")
async def transition_stage(request: TransitionStageRequest):
    """스테이지 전환"""
    try:
        stage = ModelStage(request.stage)
        mv = registry.transition_stage(
            name=request.name,
            version=request.version,
            stage=stage,
            archive_existing=request.archive_existing
        )
        return mv.to_dict()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/models/deploy")
async def deploy_model(request: DeployRequest):
    """모델 배포"""
    try:
        result = pipeline.evaluate_and_deploy(
            model_name=request.model_name,
            new_version=request.version
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/models/{name}/rollback")
async def rollback_model(name: str):
    """모델 롤백"""
    try:
        result = pipeline.rollback(name)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/experiments")
async def list_experiments():
    """실험 목록"""
    try:
        experiments = mlflow.search_experiments()
        return {
            "experiments": [
                {
                    "id": e.experiment_id,
                    "name": e.name,
                    "artifact_location": e.artifact_location
                }
                for e in experiments
            ]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/experiments/{experiment_name}/runs")
async def list_runs(experiment_name: str, limit: int = 20):
    """실험 실행 목록"""
    try:
        tracker.experiment_name = experiment_name
        runs = tracker.search_runs(max_results=limit)
        return {
            "runs": [
                {
                    "run_id": r.run_id,
                    "status": r.status,
                    "start_time": r.start_time.isoformat(),
                    "metrics": r.metrics,
                    "params": r.params
                }
                for r in runs
            ]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    # 테스트
    print("MLflow Model Registry Test")

    # 실험 추적 테스트
    tracker = ExperimentTracker(experiment_name="test-experiment")

    try:
        run_id = tracker.start_run("test-run", tags={"model_type": "lstm"})
        tracker.log_params({"learning_rate": 0.001, "epochs": 100})
        tracker.log_metrics({"mape": 3.5, "rmse": 1.2})
        tracker.end_run()
        print(f"Run ID: {run_id}")
    except Exception as e:
        print(f"Error: {e}")
