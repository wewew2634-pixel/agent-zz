"""
최적화 에이전트 (OptimizerAgent)

PSO/GA 기반 에너지 효율 최적화
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple, Callable
from dataclasses import dataclass
from loguru import logger
import numpy as np
from scipy.optimize import minimize, differential_evolution


@dataclass
class OptimizationConfig:
    """최적화 설정"""
    method: str = "differential_evolution"  # pso, ga, de
    population_size: int = 50
    max_iterations: int = 100
    tolerance: float = 1e-6

    # 제약 조건
    target_moisture: float = 10.0  # %
    max_energy: float = 500.0      # kWh
    min_throughput: float = 200.0  # kg/h


from .base_agent import BaseAgent, AgentConfig


class OptimizerAgent(BaseAgent):
    """
    최적화 에이전트

    - 에너지 효율 최적화
    - 다목적 최적화 (비용, 품질, 처리량)
    - 운전 조건 탐색
    - What-if 분석
    """

    def __init__(self):
        config = AgentConfig(
            name="OptimizerAgent",
            description="PSO/GA 기반 에너지 효율 최적화",
            version="1.0.0",
            capabilities=[
                "energy_optimization",
                "multi_objective_optimization",
                "pareto_analysis",
                "sensitivity_analysis",
            ],
            parameters={
                "optimization_method": "differential_evolution",
                "energy_weight": 0.4,
                "quality_weight": 0.4,
                "throughput_weight": 0.2,
            }
        )
        super().__init__(config)

        self.opt_config = OptimizationConfig()

        # 변수 범위
        self.bounds = [
            (100, 300),    # dryer_temp (°C)
            (150, 400),    # hot_air_temp (°C)
            (500, 3000),   # air_flow (m³/h)
            (100, 1000),   # feed_rate (kg/h)
        ]

    def validate_input(self, context: Dict[str, Any]) -> bool:
        """입력 검증"""
        return True  # 최적화는 입력 없이도 실행 가능

    async def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """최적화 실행"""
        target_moisture = context.get("target_moisture", self.opt_config.target_moisture)
        max_energy = context.get("max_energy", self.opt_config.max_energy)
        current_state = context.get("current_state", None)

        # 목적 함수 정의
        def objective(x):
            return self._objective_function(x, target_moisture, max_energy)

        # 최적화 실행
        if self.opt_config.method == "differential_evolution":
            result = differential_evolution(
                objective,
                bounds=self.bounds,
                maxiter=self.opt_config.max_iterations,
                tol=self.opt_config.tolerance,
                popsize=self.opt_config.population_size // 4,
                seed=42,
            )
            optimal_x = result.x
            optimal_value = result.fun
            success = result.success
            iterations = result.nit
        else:
            # Scipy minimize as fallback
            x0 = [200, 250, 1500, 500]  # 초기값
            result = minimize(
                objective,
                x0,
                method='SLSQP',
                bounds=self.bounds,
            )
            optimal_x = result.x
            optimal_value = result.fun
            success = result.success
            iterations = result.nit

        # 결과 해석
        optimal_controls = {
            "dryer_temp": float(optimal_x[0]),
            "hot_air_temp": float(optimal_x[1]),
            "air_flow": float(optimal_x[2]),
            "feed_rate": float(optimal_x[3]),
        }

        # 성능 지표 계산
        performance = self._calculate_performance(optimal_x, target_moisture)

        # 민감도 분석
        sensitivity = self._sensitivity_analysis(optimal_x, objective)

        output = {
            "optimal_controls": optimal_controls,
            "objective_value": float(optimal_value),
            "success": success,
            "iterations": iterations,
            "performance": performance,
            "sensitivity": sensitivity,
            "pareto_points": self._get_pareto_points(context) if context.get("include_pareto") else None,
        }

        logger.info(
            f"Optimization complete: objective={optimal_value:.4f}, "
            f"energy={performance['energy_consumption']:.1f}kWh"
        )

        return output

    def _objective_function(
        self,
        x: np.ndarray,
        target_moisture: float,
        max_energy: float
    ) -> float:
        """
        다목적 목적 함수

        최소화 대상:
        1. 에너지 소비
        2. 수분함량 오차
        3. 처리 시간
        """
        dryer_temp, hot_air_temp, air_flow, feed_rate = x

        # 에너지 소비 모델 (간소화)
        energy = (
            0.5 * (dryer_temp / 100) +
            0.3 * (hot_air_temp / 100) +
            0.2 * (air_flow / 1000)
        ) * 10  # kWh

        # 수분함량 예측 (간소화 모델)
        evaporation_rate = (
            0.001 * (hot_air_temp - 100) *
            (air_flow / 1000) * 0.8
        )
        moisture = 80 - evaporation_rate * 100 / (feed_rate / 1000 + 0.01)
        moisture = max(5, min(90, moisture))

        moisture_error = abs(moisture - target_moisture)

        # 처리량 (높을수록 좋음 → 음수화)
        throughput_score = -feed_rate / 1000

        # 가중 합
        weights = self.config.parameters
        objective = (
            weights["energy_weight"] * (energy / max_energy) +
            weights["quality_weight"] * (moisture_error / 10) +
            weights["throughput_weight"] * (throughput_score + 1)
        )

        # 제약 조건 페널티
        if energy > max_energy:
            objective += 10 * (energy - max_energy)
        if moisture > target_moisture + 5:
            objective += 10 * (moisture - target_moisture - 5)

        return objective

    def _calculate_performance(
        self,
        x: np.ndarray,
        target_moisture: float
    ) -> Dict[str, float]:
        """성능 지표 계산"""
        dryer_temp, hot_air_temp, air_flow, feed_rate = x

        energy = (
            0.5 * (dryer_temp / 100) +
            0.3 * (hot_air_temp / 100) +
            0.2 * (air_flow / 1000)
        ) * 10

        evaporation_rate = (
            0.001 * (hot_air_temp - 100) *
            (air_flow / 1000) * 0.8
        )
        moisture = 80 - evaporation_rate * 100 / (feed_rate / 1000 + 0.01)
        moisture = max(5, min(90, moisture))

        return {
            "energy_consumption": energy,
            "predicted_moisture": moisture,
            "moisture_error": abs(moisture - target_moisture),
            "throughput": feed_rate,
            "specific_energy": energy / (feed_rate / 1000) if feed_rate > 0 else 0,
        }

    def _sensitivity_analysis(
        self,
        x: np.ndarray,
        objective: Callable
    ) -> Dict[str, float]:
        """민감도 분석"""
        base_value = objective(x)
        sensitivity = {}

        param_names = ["dryer_temp", "hot_air_temp", "air_flow", "feed_rate"]
        perturbation = 0.01  # 1%

        for i, name in enumerate(param_names):
            x_plus = x.copy()
            x_plus[i] *= (1 + perturbation)

            x_minus = x.copy()
            x_minus[i] *= (1 - perturbation)

            delta = (objective(x_plus) - objective(x_minus)) / (2 * perturbation * x[i])
            sensitivity[name] = float(delta)

        return sensitivity

    def _get_pareto_points(self, context: Dict) -> List[Dict]:
        """파레토 프론티어 계산 (간소화)"""
        # 여러 가중치 조합으로 최적화 수행
        pareto_points = []

        for energy_w in [0.2, 0.4, 0.6, 0.8]:
            quality_w = 1 - energy_w

            # 임시 가중치 설정
            orig_weights = self.config.parameters.copy()
            self.config.parameters["energy_weight"] = energy_w
            self.config.parameters["quality_weight"] = quality_w * 0.8
            self.config.parameters["throughput_weight"] = quality_w * 0.2

            def obj(x):
                return self._objective_function(x, 10.0, 500.0)

            result = differential_evolution(obj, bounds=self.bounds, maxiter=50, seed=42)

            perf = self._calculate_performance(result.x, 10.0)
            pareto_points.append({
                "energy_weight": energy_w,
                "energy": perf["energy_consumption"],
                "moisture_error": perf["moisture_error"],
                "controls": {
                    "dryer_temp": float(result.x[0]),
                    "hot_air_temp": float(result.x[1]),
                    "air_flow": float(result.x[2]),
                    "feed_rate": float(result.x[3]),
                }
            })

            # 가중치 복원
            self.config.parameters = orig_weights

        return pareto_points
