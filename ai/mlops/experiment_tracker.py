"""
MLflow 실험 추적 모듈

학습 실험의 파라미터, 메트릭, 아티팩트를 추적합니다.
"""

from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import mlflow
from mlflow.tracking import MlflowClient
import torch
import torch.nn as nn

logger = logging.getLogger(__name__)


# ============================================================
# 설정
# ============================================================

@dataclass
class MLflowConfig:
    """MLflow 설정"""
    tracking_uri: str = os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000")
    experiment_name: str = "sludge-ai"
    artifact_location: str = "./mlruns"
    registry_uri: str = os.getenv("MLFLOW_REGISTRY_URI", "sqlite:///mlruns.db")


# ============================================================
# 실험 추적기
# ============================================================

class ExperimentTracker:
    """
    MLflow 실험 추적기

    사용법:
        tracker = ExperimentTracker("moisture-prediction")
        with tracker.start_run(run_name="lstm-v1"):
            tracker.log_params({"hidden_size": 128, "num_layers": 3})
            # ... 학습 ...
            tracker.log_metrics({"mape": 0.05, "rmse": 0.1})
            tracker.log_model(model, "lstm_predictor")
    """

    def __init__(
        self,
        experiment_name: str,
        config: Optional[MLflowConfig] = None
    ):
        self.config = config or MLflowConfig()
        self.experiment_name = experiment_name
        self._client: Optional[MlflowClient] = None
        self._current_run_id: Optional[str] = None

        self._setup_mlflow()

    def _setup_mlflow(self) -> None:
        """MLflow 초기화"""
        mlflow.set_tracking_uri(self.config.tracking_uri)

        # 실험 생성 또는 조회
        experiment = mlflow.get_experiment_by_name(self.experiment_name)
        if experiment is None:
            mlflow.create_experiment(
                self.experiment_name,
                artifact_location=self.config.artifact_location
            )

        mlflow.set_experiment(self.experiment_name)
        self._client = MlflowClient()

        logger.info(f"MLflow initialized: {self.config.tracking_uri}")

    @contextmanager
    def start_run(
        self,
        run_name: Optional[str] = None,
        tags: Optional[Dict[str, str]] = None,
        nested: bool = False
    ):
        """
        실험 실행 시작

        Args:
            run_name: 실행 이름
            tags: 태그
            nested: 중첩 실행 여부
        """
        tags = tags or {}
        tags.update({
            "project": "sludge-ai",
            "timestamp": datetime.now().isoformat(),
        })

        with mlflow.start_run(run_name=run_name, tags=tags, nested=nested) as run:
            self._current_run_id = run.info.run_id
            logger.info(f"Started MLflow run: {run_name} ({self._current_run_id})")
            try:
                yield run
            finally:
                self._current_run_id = None
                logger.info(f"Ended MLflow run: {run_name}")

    def log_params(self, params: Dict[str, Any]) -> None:
        """
        파라미터 로깅

        Args:
            params: 파라미터 딕셔너리
        """
        # MLflow는 문자열 값만 지원하므로 변환
        for key, value in params.items():
            if isinstance(value, (list, dict)):
                import json
                mlflow.log_param(key, json.dumps(value))
            else:
                mlflow.log_param(key, value)

    def log_metrics(
        self,
        metrics: Dict[str, float],
        step: Optional[int] = None
    ) -> None:
        """
        메트릭 로깅

        Args:
            metrics: 메트릭 딕셔너리
            step: 스텝 번호
        """
        mlflow.log_metrics(metrics, step=step)

    def log_metric(
        self,
        key: str,
        value: float,
        step: Optional[int] = None
    ) -> None:
        """단일 메트릭 로깅"""
        mlflow.log_metric(key, value, step=step)

    def log_model(
        self,
        model: nn.Module,
        artifact_path: str,
        input_example: Optional[torch.Tensor] = None,
        registered_model_name: Optional[str] = None,
        signature: Optional[Any] = None
    ) -> None:
        """
        PyTorch 모델 로깅

        Args:
            model: PyTorch 모델
            artifact_path: 아티팩트 경로
            input_example: 입력 예시
            registered_model_name: 모델 레지스트리 등록 이름
            signature: 모델 시그니처
        """
        mlflow.pytorch.log_model(
            pytorch_model=model,
            artifact_path=artifact_path,
            input_example=input_example,
            registered_model_name=registered_model_name,
            signature=signature
        )

        logger.info(f"Logged model: {artifact_path}")

    def log_artifact(
        self,
        local_path: Union[str, Path],
        artifact_path: Optional[str] = None
    ) -> None:
        """
        아티팩트 로깅

        Args:
            local_path: 로컬 파일 경로
            artifact_path: 아티팩트 디렉토리
        """
        mlflow.log_artifact(str(local_path), artifact_path)

    def log_artifacts(
        self,
        local_dir: Union[str, Path],
        artifact_path: Optional[str] = None
    ) -> None:
        """아티팩트 디렉토리 로깅"""
        mlflow.log_artifacts(str(local_dir), artifact_path)

    def log_figure(
        self,
        figure,
        artifact_file: str
    ) -> None:
        """matplotlib/plotly 그래프 로깅"""
        mlflow.log_figure(figure, artifact_file)

    def set_tag(self, key: str, value: str) -> None:
        """태그 설정"""
        mlflow.set_tag(key, value)

    def set_tags(self, tags: Dict[str, str]) -> None:
        """여러 태그 설정"""
        mlflow.set_tags(tags)

    def get_run(self, run_id: str) -> Any:
        """실행 정보 조회"""
        return self._client.get_run(run_id)

    def search_runs(
        self,
        filter_string: str = "",
        max_results: int = 100,
        order_by: Optional[List[str]] = None
    ) -> List[Any]:
        """
        실행 검색

        Args:
            filter_string: 필터 문자열 (예: "metrics.mape < 0.05")
            max_results: 최대 결과 수
            order_by: 정렬 기준

        Returns:
            실행 목록
        """
        experiment = mlflow.get_experiment_by_name(self.experiment_name)
        if experiment is None:
            return []

        return mlflow.search_runs(
            experiment_ids=[experiment.experiment_id],
            filter_string=filter_string,
            max_results=max_results,
            order_by=order_by or ["metrics.mape ASC"]
        )

    def get_best_run(
        self,
        metric: str = "mape",
        ascending: bool = True
    ) -> Optional[Any]:
        """
        최적 실행 조회

        Args:
            metric: 기준 메트릭
            ascending: 오름차순 여부 (낮을수록 좋은 경우 True)

        Returns:
            최적 실행 또는 None
        """
        order = "ASC" if ascending else "DESC"
        runs = self.search_runs(
            filter_string=f"metrics.{metric} > 0",
            max_results=1,
            order_by=[f"metrics.{metric} {order}"]
        )

        if runs.empty:
            return None

        return runs.iloc[0]


# ============================================================
# 편의 함수
# ============================================================

_default_tracker: Optional[ExperimentTracker] = None


def get_tracker(experiment_name: str = "sludge-ai") -> ExperimentTracker:
    """기본 추적기 조회"""
    global _default_tracker
    if _default_tracker is None:
        _default_tracker = ExperimentTracker(experiment_name)
    return _default_tracker


def start_run(
    run_name: Optional[str] = None,
    tags: Optional[Dict[str, str]] = None,
    experiment_name: str = "sludge-ai"
):
    """편의 함수: 실행 시작"""
    tracker = get_tracker(experiment_name)
    return tracker.start_run(run_name, tags)


def end_run() -> None:
    """편의 함수: 실행 종료"""
    mlflow.end_run()


def log_params(params: Dict[str, Any]) -> None:
    """편의 함수: 파라미터 로깅"""
    tracker = get_tracker()
    tracker.log_params(params)


def log_metrics(
    metrics: Dict[str, float],
    step: Optional[int] = None
) -> None:
    """편의 함수: 메트릭 로깅"""
    mlflow.log_metrics(metrics, step=step)


def log_model(
    model: nn.Module,
    artifact_path: str,
    registered_model_name: Optional[str] = None
) -> None:
    """편의 함수: 모델 로깅"""
    tracker = get_tracker()
    tracker.log_model(model, artifact_path, registered_model_name=registered_model_name)


# ============================================================
# 자동 로깅 데코레이터
# ============================================================

def autolog_training(experiment_name: str = "sludge-ai"):
    """
    학습 함수 자동 로깅 데코레이터

    Example:
        @autolog_training("moisture-prediction")
        def train_lstm(config: dict) -> dict:
            # ... 학습 로직 ...
            return {"mape": 0.05, "model": model}
    """
    def decorator(func):
        from functools import wraps

        @wraps(func)
        def wrapper(*args, **kwargs):
            tracker = ExperimentTracker(experiment_name)

            # 함수 이름에서 run 이름 생성
            run_name = f"{func.__name__}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

            with tracker.start_run(run_name=run_name):
                # 파라미터 로깅 (kwargs)
                if kwargs:
                    tracker.log_params(kwargs)

                # 함수 실행
                result = func(*args, **kwargs)

                # 결과 로깅
                if isinstance(result, dict):
                    # 메트릭 추출
                    metrics = {
                        k: v for k, v in result.items()
                        if isinstance(v, (int, float)) and not isinstance(v, bool)
                    }
                    if metrics:
                        tracker.log_metrics(metrics)

                    # 모델 추출
                    if "model" in result and isinstance(result["model"], nn.Module):
                        tracker.log_model(result["model"], "model")

                return result

        return wrapper
    return decorator
