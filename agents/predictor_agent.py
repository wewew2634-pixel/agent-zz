"""
예측 에이전트 (PredictorAgent)

LSTM 기반 수분함량 및 에너지 소비 예측
"""

from __future__ import annotations

from typing import Any, Dict, Optional
from loguru import logger
import torch

from .base_agent import BaseAgent, AgentConfig
from ai.models import MoisturePredictorLSTM, LSTMConfig, create_predictor


class PredictorAgent(BaseAgent):
    """
    예측 에이전트

    - 수분함량 예측 (1시간 ~ 24시간 ahead)
    - 에너지 소비 예측
    - 건조 시간 예측
    """

    def __init__(
        self,
        model_path: Optional[str] = None,
        device: str = "cuda" if torch.cuda.is_available() else "cpu"
    ):
        config = AgentConfig(
            name="PredictorAgent",
            description="LSTM 기반 수분함량 및 에너지 예측",
            version="1.0.0",
            capabilities=[
                "moisture_prediction",
                "energy_prediction",
                "drying_time_estimation",
            ],
            parameters={
                "prediction_horizon": 24,  # hours
                "confidence_level": 0.95,
            }
        )
        super().__init__(config)

        self.device = device
        self.model = create_predictor(model_path, device)

    def validate_input(self, context: Dict[str, Any]) -> bool:
        """입력 검증"""
        required_keys = ["sensor_data"]
        for key in required_keys:
            if key not in context:
                logger.error(f"Missing required key: {key}")
                return False

        sensor_data = context["sensor_data"]
        if not isinstance(sensor_data, (list, torch.Tensor)):
            logger.error("sensor_data must be list or Tensor")
            return False

        return True

    async def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """예측 실행"""
        sensor_data = context["sensor_data"]
        prediction_horizon = context.get(
            "prediction_horizon",
            self.config.parameters["prediction_horizon"]
        )

        # 텐서 변환
        if isinstance(sensor_data, list):
            sensor_data = torch.tensor(sensor_data, dtype=torch.float32)

        # 배치 차원 추가
        if sensor_data.dim() == 2:
            sensor_data = sensor_data.unsqueeze(0)

        sensor_data = sensor_data.to(self.device)

        # 예측
        self.model.eval()
        with torch.no_grad():
            # 단일 예측
            current_prediction, attention = self.model(
                sensor_data, return_attention=True
            )

            # 미래 시퀀스 예측
            future_predictions = self.model.predict_sequence(
                sensor_data, future_steps=prediction_horizon
            )

        # 신뢰 구간 계산 (간소화)
        std = 2.0  # 예시 표준편차
        confidence_level = self.config.parameters["confidence_level"]
        z_score = 1.96  # 95% CI

        result = {
            "current_moisture": float(current_prediction.squeeze()),
            "future_moisture": future_predictions.squeeze().tolist(),
            "prediction_horizon": prediction_horizon,
            "confidence_interval": {
                "lower": (future_predictions - z_score * std).squeeze().tolist(),
                "upper": (future_predictions + z_score * std).squeeze().tolist(),
            },
            "attention_weights": attention.squeeze().tolist(),
            "estimated_drying_time": self._estimate_drying_time(
                current_prediction, future_predictions
            ),
        }

        logger.info(
            f"Prediction complete: current moisture = "
            f"{result['current_moisture']:.2f}%"
        )

        return result

    def _estimate_drying_time(
        self,
        current: torch.Tensor,
        future: torch.Tensor,
        target_moisture: float = 10.0
    ) -> Optional[int]:
        """목표 수분함량 도달 시간 예측"""
        current_val = current.squeeze().item()
        future_vals = future.squeeze()

        if current_val <= target_moisture:
            return 0

        for i, val in enumerate(future_vals):
            if val <= target_moisture:
                return i + 1

        # 외삽 (선형)
        if len(future_vals) >= 2:
            rate = (future_vals[-1] - future_vals[0]) / len(future_vals)
            if rate < 0:
                remaining = future_vals[-1] - target_moisture
                extra_time = int(remaining / abs(rate))
                return len(future_vals) + extra_time

        return None  # 예측 불가
