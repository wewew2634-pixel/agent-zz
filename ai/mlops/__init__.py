"""
MLOps 모듈

KAIST AI 슬러지 건조 최적화 시스템의 MLOps 기능을 제공합니다.

Features:
- MLflow 실험 추적
- 모델 버전 관리
- 자동 재학습 파이프라인
- 모델 배포 관리
"""

from ai.mlops.experiment_tracker import (
    ExperimentTracker,
    log_params,
    log_metrics,
    log_model,
    start_run,
    end_run,
)
from ai.mlops.model_registry import (
    ModelRegistry,
    register_model,
    transition_model_stage,
    get_latest_model,
)
from ai.mlops.auto_retrain import (
    AutoRetrainer,
    DriftDetector,
    RetrainTrigger,
)

__all__ = [
    # Experiment Tracking
    "ExperimentTracker",
    "log_params",
    "log_metrics",
    "log_model",
    "start_run",
    "end_run",
    # Model Registry
    "ModelRegistry",
    "register_model",
    "transition_model_stage",
    "get_latest_model",
    # Auto Retrain
    "AutoRetrainer",
    "DriftDetector",
    "RetrainTrigger",
]
