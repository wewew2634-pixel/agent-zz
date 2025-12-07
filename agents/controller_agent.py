"""
제어 에이전트 (ControllerAgent)

강화학습(PPO) 기반 최적 제어값 결정
"""

from __future__ import annotations

from typing import Any, Dict, Optional
from loguru import logger
import torch

from .base_agent import BaseAgent, AgentConfig
from ai.models import PPOController, RLConfig, create_controller


class ControllerAgent(BaseAgent):
    """
    제어 에이전트

    - 최적 건조기 온도 결정
    - 최적 열풍 온도/풍량 결정
    - 슬러지 투입량 조절
    - 에너지 효율 최적화
    """

    def __init__(
        self,
        model_path: Optional[str] = None,
        device: str = "cuda" if torch.cuda.is_available() else "cpu"
    ):
        config = AgentConfig(
            name="ControllerAgent",
            description="PPO 기반 슬러지 건조 공정 최적 제어",
            version="1.0.0",
            capabilities=[
                "optimal_control",
                "energy_optimization",
                "setpoint_recommendation",
            ],
            parameters={
                "control_mode": "automatic",  # automatic, advisory
                "safety_margin": 0.1,
                "energy_weight": 0.3,
            }
        )
        super().__init__(config)

        self.device = device
        self.controller = create_controller(model_path)

        # 제어 범위
        self.control_bounds = {
            'dryer_temp': (100.0, 300.0),      # °C
            'hot_air_temp': (150.0, 400.0),    # °C
            'air_flow': (500.0, 3000.0),       # m³/h
            'feed_rate': (100.0, 1000.0),      # kg/h
        }

    def validate_input(self, context: Dict[str, Any]) -> bool:
        """입력 검증"""
        required_keys = ["current_state"]
        for key in required_keys:
            if key not in context:
                logger.error(f"Missing required key: {key}")
                return False
        return True

    async def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """제어값 결정"""
        current_state = context["current_state"]
        target_moisture = context.get("target_moisture", 10.0)
        deterministic = context.get("deterministic", True)

        # 텐서 변환
        if isinstance(current_state, list):
            state = torch.tensor(current_state, dtype=torch.float32)
        else:
            state = current_state.clone()

        if state.dim() == 1:
            state = state.unsqueeze(0)

        state = state.to(self.device)

        # 최적 제어값 결정
        action, log_prob = self.controller.select_action(state, deterministic)
        action = action.cpu()

        # 제어값 스케일링
        scaled_action = self._scale_action(action.squeeze())

        # 안전 제약 적용
        safe_action = self._apply_safety_constraints(scaled_action, current_state)

        # 예상 에너지 소비 계산
        estimated_energy = self._estimate_energy(safe_action)

        result = {
            "recommended_controls": {
                "dryer_temp": float(safe_action["dryer_temp"]),
                "hot_air_temp": float(safe_action["hot_air_temp"]),
                "air_flow": float(safe_action["air_flow"]),
                "feed_rate": float(safe_action["feed_rate"]),
            },
            "raw_action": action.squeeze().tolist(),
            "target_moisture": target_moisture,
            "estimated_energy_kwh": estimated_energy,
            "control_mode": self.config.parameters["control_mode"],
            "safety_applied": True,
        }

        logger.info(
            f"Control recommendation: "
            f"dryer_temp={safe_action['dryer_temp']:.1f}°C, "
            f"air_flow={safe_action['air_flow']:.0f}m³/h"
        )

        return result

    def _scale_action(self, action: torch.Tensor) -> Dict[str, float]:
        """[-1, 1] 행동을 실제 제어값으로 스케일링"""
        scaled = {}
        for i, (name, (low, high)) in enumerate(self.control_bounds.items()):
            normalized = (action[i].item() + 1) / 2  # [0, 1]
            scaled[name] = low + normalized * (high - low)
        return scaled

    def _apply_safety_constraints(
        self,
        action: Dict[str, float],
        current_state: Any
    ) -> Dict[str, float]:
        """안전 제약 적용"""
        safe = action.copy()
        margin = self.config.parameters["safety_margin"]

        # 최대 온도 제한
        safe["dryer_temp"] = min(safe["dryer_temp"], 280.0)
        safe["hot_air_temp"] = min(safe["hot_air_temp"], 380.0)

        # 급격한 변화 제한 (현재 상태가 제공된 경우)
        if isinstance(current_state, list) and len(current_state) >= 16:
            current_controls = current_state[12:16]
            max_change = {
                "dryer_temp": 20.0,      # °C per step
                "hot_air_temp": 30.0,
                "air_flow": 200.0,       # m³/h
                "feed_rate": 100.0,      # kg/h
            }
            for i, (name, max_delta) in enumerate(max_change.items()):
                current = current_controls[i]
                proposed = safe[name]
                if abs(proposed - current) > max_delta:
                    direction = 1 if proposed > current else -1
                    safe[name] = current + direction * max_delta

        return safe

    def _estimate_energy(self, action: Dict[str, float]) -> float:
        """예상 에너지 소비 계산 (kWh)"""
        # 간소화된 에너지 모델
        energy = (
            0.5 * (action["dryer_temp"] / 100) +
            0.3 * (action["hot_air_temp"] / 100) +
            0.2 * (action["air_flow"] / 1000)
        )
        return energy
