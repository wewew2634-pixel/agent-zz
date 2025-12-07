"""
AI 모델 패키지

KAIST AI 슬러지 건조 최적화 시스템의 핵심 AI 모델들
"""

from .lstm_predictor import (
    LSTMConfig,
    MoisturePredictorLSTM,
    MoistureLoss,
    create_predictor,
)

from .rl_controller import (
    RLConfig,
    PPOController,
    SludgeDryingEnv,
    create_controller,
)

from .autoencoder import (
    VAEConfig,
    SludgeVAE,
    AnomalyDetector,
    create_anomaly_detector,
)

__all__ = [
    # LSTM Predictor
    "LSTMConfig",
    "MoisturePredictorLSTM",
    "MoistureLoss",
    "create_predictor",
    # RL Controller
    "RLConfig",
    "PPOController",
    "SludgeDryingEnv",
    "create_controller",
    # Autoencoder
    "VAEConfig",
    "SludgeVAE",
    "AnomalyDetector",
    "create_anomaly_detector",
]
