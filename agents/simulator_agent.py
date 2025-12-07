"""
시뮬레이터 에이전트 (SimulatorAgent)

디지털 트윈 기반 공정 시뮬레이션
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from loguru import logger
import numpy as np
from scipy.integrate import odeint


@dataclass
class SludgeProperties:
    """슬러지 물성"""
    initial_moisture: float = 80.0   # %
    density: float = 1050.0          # kg/m³
    specific_heat: float = 3.5       # kJ/(kg·K)
    thermal_conductivity: float = 0.6 # W/(m·K)
    latent_heat: float = 2260.0      # kJ/kg (물의 증발잠열)


@dataclass
class DryerConfig:
    """건조기 설정"""
    type: str = "belt"  # belt, rotary, paddle
    length: float = 10.0   # m
    width: float = 2.0     # m
    residence_time: float = 60.0  # min
    heat_transfer_coef: float = 50.0  # W/(m²·K)


from .base_agent import BaseAgent, AgentConfig


class SimulatorAgent(BaseAgent):
    """
    시뮬레이터 에이전트

    - 디지털 트윈 시뮬레이션
    - What-if 분석
    - 시나리오 테스트
    - 물리 기반 모델링
    """

    def __init__(self):
        config = AgentConfig(
            name="SimulatorAgent",
            description="디지털 트윈 기반 슬러지 건조 시뮬레이션",
            version="1.0.0",
            capabilities=[
                "digital_twin",
                "what_if_analysis",
                "scenario_testing",
                "physics_simulation",
            ],
            parameters={
                "time_step": 1.0,      # minutes
                "simulation_horizon": 120,  # minutes
                "model_type": "hybrid",  # physics, data, hybrid
            }
        )
        super().__init__(config)

        self.sludge = SludgeProperties()
        self.dryer = DryerConfig()

    def validate_input(self, context: Dict[str, Any]) -> bool:
        """입력 검증"""
        return "initial_conditions" in context or "controls" in context

    async def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """시뮬레이션 실행"""
        initial_conditions = context.get("initial_conditions", {
            "moisture": 80.0,
            "temperature": 20.0,
            "mass": 1000.0,
        })

        controls = context.get("controls", {
            "dryer_temp": 200.0,
            "hot_air_temp": 250.0,
            "air_flow": 1500.0,
            "feed_rate": 500.0,
        })

        horizon = context.get("horizon", self.config.parameters["simulation_horizon"])
        time_step = self.config.parameters["time_step"]

        # 시뮬레이션 실행
        trajectory = self._run_simulation(
            initial_conditions, controls, horizon, time_step
        )

        # 결과 분석
        final_state = trajectory[-1]
        kpis = self._calculate_kpis(trajectory, controls)

        # What-if 시나리오 (요청 시)
        scenarios = None
        if context.get("run_scenarios"):
            scenarios = await self._run_scenarios(initial_conditions, controls)

        result = {
            "trajectory": trajectory,
            "final_state": final_state,
            "kpis": kpis,
            "scenarios": scenarios,
            "simulation_time_minutes": horizon,
            "time_step_minutes": time_step,
        }

        logger.info(
            f"Simulation complete: final moisture={final_state['moisture']:.1f}%, "
            f"energy={kpis['total_energy']:.1f}kWh"
        )

        return result

    def _run_simulation(
        self,
        initial: Dict[str, float],
        controls: Dict[str, float],
        horizon: float,
        dt: float
    ) -> List[Dict[str, float]]:
        """물리 기반 시뮬레이션"""
        trajectory = []

        # 상태 변수
        moisture = initial["moisture"]
        temperature = initial["temperature"]
        mass = initial["mass"]

        # 제어 변수
        T_dryer = controls["dryer_temp"]
        T_air = controls["hot_air_temp"]
        v_air = controls["air_flow"]
        feed_rate = controls["feed_rate"]

        time_steps = int(horizon / dt)

        for t in range(time_steps):
            time = t * dt

            # 열전달 계산
            Q_conv = self.dryer.heat_transfer_coef * (T_air - temperature)

            # 증발률 계산 (Clausius-Clapeyron 간소화)
            saturation_pressure = 0.611 * np.exp(17.27 * temperature / (temperature + 237.3))
            evap_rate = 0.01 * v_air / 1000 * (moisture / 100) * saturation_pressure
            evap_rate = max(0, min(evap_rate, moisture / 100 * mass / dt))

            # 에너지 수지
            Q_evap = evap_rate * self.sludge.latent_heat
            Q_net = Q_conv - Q_evap

            # 상태 업데이트
            dT = Q_net / (mass * self.sludge.specific_heat) * dt
            temperature = np.clip(temperature + dT, 20, T_dryer)

            # 수분 변화
            water_evaporated = evap_rate * dt
            water_mass = moisture / 100 * mass
            new_water_mass = max(0, water_mass - water_evaporated)
            dry_mass = mass * (1 - moisture / 100)
            mass = dry_mass + new_water_mass
            moisture = (new_water_mass / mass * 100) if mass > 0 else 0

            # 에너지 소비
            energy = (
                0.5 * (T_dryer / 100) +
                0.3 * (T_air / 100) +
                0.2 * (v_air / 1000)
            ) * dt / 60  # kWh per step

            trajectory.append({
                "time": time,
                "moisture": moisture,
                "temperature": temperature,
                "mass": mass,
                "evaporation_rate": evap_rate,
                "energy": energy,
            })

        return trajectory

    def _calculate_kpis(
        self,
        trajectory: List[Dict],
        controls: Dict
    ) -> Dict[str, float]:
        """KPI 계산"""
        initial = trajectory[0]
        final = trajectory[-1]

        total_energy = sum(t["energy"] for t in trajectory)
        total_evaporation = sum(t["evaporation_rate"] for t in trajectory)

        # 건조 효율
        moisture_removed = initial["moisture"] - final["moisture"]
        drying_efficiency = moisture_removed / (total_energy + 0.01) if total_energy > 0 else 0

        # 비에너지 소비
        water_removed = initial["mass"] * initial["moisture"] / 100 - final["mass"] * final["moisture"] / 100
        specific_energy = total_energy / (water_removed + 0.01) if water_removed > 0 else 0

        # 처리량
        throughput = (initial["mass"] - final["mass"]) / (trajectory[-1]["time"] / 60)  # kg/h

        return {
            "total_energy": total_energy,
            "moisture_removed": moisture_removed,
            "drying_efficiency": drying_efficiency,
            "specific_energy": specific_energy,
            "throughput": throughput,
            "final_moisture": final["moisture"],
            "simulation_duration": trajectory[-1]["time"],
        }

    async def _run_scenarios(
        self,
        initial: Dict,
        base_controls: Dict
    ) -> List[Dict]:
        """What-if 시나리오 분석"""
        scenarios = []

        # 시나리오 정의
        scenario_defs = [
            ("baseline", {}),
            ("high_temp", {"dryer_temp": base_controls["dryer_temp"] * 1.2}),
            ("low_temp", {"dryer_temp": base_controls["dryer_temp"] * 0.8}),
            ("high_airflow", {"air_flow": base_controls["air_flow"] * 1.3}),
            ("low_airflow", {"air_flow": base_controls["air_flow"] * 0.7}),
        ]

        for name, modifications in scenario_defs:
            controls = {**base_controls, **modifications}
            trajectory = self._run_simulation(initial, controls, 120, 1.0)
            kpis = self._calculate_kpis(trajectory, controls)

            scenarios.append({
                "name": name,
                "controls": controls,
                "kpis": kpis,
            })

        return scenarios
