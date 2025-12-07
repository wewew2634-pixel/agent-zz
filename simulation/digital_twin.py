"""
디지털 트윈 시뮬레이션 엔진

물리 기반 + 데이터 기반 하이브리드 모델
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from loguru import logger
import numpy as np
from scipy.integrate import solve_ivp
from scipy.interpolate import interp1d


class DryerType(Enum):
    """건조기 유형"""
    BELT = "belt"
    ROTARY = "rotary"
    PADDLE = "paddle"
    FLASH = "flash"


@dataclass
class SludgeState:
    """슬러지 상태"""
    moisture: float = 80.0       # % (wet basis)
    temperature: float = 25.0    # °C
    mass: float = 1000.0         # kg
    density: float = 1050.0      # kg/m³
    specific_heat: float = 3.5   # kJ/(kg·K)
    volatile_solids: float = 60.0  # % of dry solids


@dataclass
class DryerState:
    """건조기 상태"""
    dryer_temp: float = 200.0    # °C
    hot_air_temp: float = 250.0  # °C
    air_flow: float = 1500.0     # m³/h
    feed_rate: float = 500.0     # kg/h
    belt_speed: float = 0.5      # m/min (belt dryer)
    exhaust_temp: float = 80.0   # °C
    exhaust_humidity: float = 50.0  # %


@dataclass
class EnvironmentState:
    """환경 조건"""
    ambient_temp: float = 20.0   # °C
    ambient_humidity: float = 60.0  # %
    atmospheric_pressure: float = 101.325  # kPa


@dataclass
class DigitalTwinConfig:
    """디지털 트윈 설정"""
    dryer_type: DryerType = DryerType.BELT
    dryer_length: float = 10.0   # m
    dryer_width: float = 2.0     # m
    dryer_height: float = 0.1    # m (bed thickness)
    heat_transfer_coef: float = 50.0  # W/(m²·K)
    mass_transfer_coef: float = 0.01  # m/s
    thermal_efficiency: float = 0.85
    time_step: float = 1.0       # minutes
    num_zones: int = 5           # 건조기 구역 수


class PhysicsEngine:
    """물리 기반 모델링 엔진"""

    def __init__(self, config: DigitalTwinConfig):
        self.config = config

        # 물리 상수
        self.LATENT_HEAT = 2260.0  # kJ/kg (물의 증발잠열)
        self.GAS_CONSTANT = 8.314  # J/(mol·K)
        self.WATER_MOLAR_MASS = 18.015  # g/mol

    def calculate_evaporation_rate(
        self,
        sludge: SludgeState,
        dryer: DryerState,
        env: EnvironmentState
    ) -> float:
        """
        증발률 계산 (kg/h)

        Modified Lewis equation
        """
        # 슬러지 표면의 포화 증기압 (Clausius-Clapeyron)
        T_surface = sludge.temperature
        P_sat = 0.611 * np.exp(17.27 * T_surface / (T_surface + 237.3))  # kPa

        # 공기의 실제 수증기압
        T_air = dryer.hot_air_temp
        P_air = 0.611 * np.exp(17.27 * T_air / (T_air + 237.3))
        P_vapor = P_air * env.ambient_humidity / 100

        # 증발 구동력
        driving_force = P_sat * (sludge.moisture / 100) - P_vapor

        if driving_force <= 0:
            return 0.0

        # 물질 전달 계수 조정 (공기 유속 영향)
        air_velocity = dryer.air_flow / (self.config.dryer_width * self.config.dryer_height * 3600)
        k_m = self.config.mass_transfer_coef * (air_velocity ** 0.8)

        # 증발 면적
        area = self.config.dryer_length * self.config.dryer_width

        # 증발률
        evap_rate = k_m * area * driving_force * 3600  # kg/h

        # 수분 제한
        max_evap = sludge.mass * sludge.moisture / 100
        evap_rate = min(evap_rate, max_evap / self.config.time_step * 60)

        return max(0, evap_rate)

    def calculate_heat_transfer(
        self,
        sludge: SludgeState,
        dryer: DryerState,
        evap_rate: float
    ) -> Tuple[float, float]:
        """
        열전달 계산

        Returns:
            Q_input: 입력 열량 (kW)
            Q_evap: 증발 소모 열량 (kW)
        """
        # 대류 열전달
        area = self.config.dryer_length * self.config.dryer_width
        delta_T = dryer.hot_air_temp - sludge.temperature

        Q_conv = self.config.heat_transfer_coef * area * delta_T / 1000  # kW

        # 증발 잠열
        Q_evap = evap_rate * self.LATENT_HEAT / 3600  # kW

        # 효율 적용
        Q_input = Q_conv * self.config.thermal_efficiency

        return Q_input, Q_evap

    def calculate_energy_consumption(
        self,
        dryer: DryerState,
        dt_hours: float
    ) -> float:
        """에너지 소비 계산 (kWh)"""
        # 히터 전력
        P_heater = (dryer.hot_air_temp - 20) * 0.5  # kW (간소화)

        # 팬 전력
        P_fan = dryer.air_flow / 1000 * 2.0  # kW

        # 드라이브 전력
        P_drive = 5.0  # kW (고정)

        total_power = P_heater + P_fan + P_drive
        energy = total_power * dt_hours

        return energy


class DataDrivenCorrector:
    """데이터 기반 보정 모듈"""

    def __init__(self):
        self.correction_factors: Dict[str, float] = {
            'evaporation': 1.0,
            'heat_transfer': 1.0,
            'energy': 1.0,
        }
        self.historical_errors: List[Dict] = []

    def update(
        self,
        predicted: Dict[str, float],
        actual: Dict[str, float]
    ):
        """예측-실측 비교로 보정 계수 업데이트"""
        for key in self.correction_factors:
            if key in predicted and key in actual:
                if predicted[key] != 0:
                    error_ratio = actual[key] / predicted[key]
                    # 지수 이동 평균으로 업데이트
                    alpha = 0.1
                    self.correction_factors[key] = (
                        alpha * error_ratio +
                        (1 - alpha) * self.correction_factors[key]
                    )

                self.historical_errors.append({
                    'timestamp': datetime.now().isoformat(),
                    'key': key,
                    'predicted': predicted[key],
                    'actual': actual[key],
                    'error': actual[key] - predicted[key],
                })

    def correct(self, key: str, value: float) -> float:
        """보정 적용"""
        return value * self.correction_factors.get(key, 1.0)


class DigitalTwin:
    """
    디지털 트윈 메인 클래스

    물리 기반 모델 + 데이터 기반 보정 하이브리드
    """

    def __init__(self, config: Optional[DigitalTwinConfig] = None):
        self.config = config or DigitalTwinConfig()
        self.physics = PhysicsEngine(self.config)
        self.corrector = DataDrivenCorrector()

        # 현재 상태
        self.sludge = SludgeState()
        self.dryer = DryerState()
        self.environment = EnvironmentState()

        # 시뮬레이션 이력
        self.history: List[Dict] = []
        self.simulation_time: float = 0.0

    def reset(
        self,
        sludge: Optional[SludgeState] = None,
        dryer: Optional[DryerState] = None,
        environment: Optional[EnvironmentState] = None
    ):
        """상태 초기화"""
        self.sludge = sludge or SludgeState()
        self.dryer = dryer or DryerState()
        self.environment = environment or EnvironmentState()
        self.history.clear()
        self.simulation_time = 0.0

    def step(self, dt_minutes: Optional[float] = None) -> Dict[str, Any]:
        """
        시뮬레이션 스텝 실행

        Args:
            dt_minutes: 시간 스텝 (분)

        Returns:
            현재 상태 스냅샷
        """
        dt = dt_minutes or self.config.time_step
        dt_hours = dt / 60

        # 증발률 계산
        evap_rate = self.physics.calculate_evaporation_rate(
            self.sludge, self.dryer, self.environment
        )
        evap_rate = self.corrector.correct('evaporation', evap_rate)

        # 열전달 계산
        Q_input, Q_evap = self.physics.calculate_heat_transfer(
            self.sludge, self.dryer, evap_rate
        )
        Q_input = self.corrector.correct('heat_transfer', Q_input)

        # 상태 업데이트
        self._update_sludge_state(evap_rate, Q_input, Q_evap, dt_hours)
        self._update_dryer_state(evap_rate, dt_hours)

        # 에너지 소비
        energy = self.physics.calculate_energy_consumption(self.dryer, dt_hours)
        energy = self.corrector.correct('energy', energy)

        self.simulation_time += dt

        # 스냅샷
        snapshot = {
            'time': self.simulation_time,
            'sludge': {
                'moisture': self.sludge.moisture,
                'temperature': self.sludge.temperature,
                'mass': self.sludge.mass,
            },
            'dryer': {
                'dryer_temp': self.dryer.dryer_temp,
                'hot_air_temp': self.dryer.hot_air_temp,
                'air_flow': self.dryer.air_flow,
                'feed_rate': self.dryer.feed_rate,
                'exhaust_temp': self.dryer.exhaust_temp,
            },
            'process': {
                'evaporation_rate': evap_rate,
                'heat_input': Q_input,
                'energy_consumption': energy,
            },
        }

        self.history.append(snapshot)
        return snapshot

    def _update_sludge_state(
        self,
        evap_rate: float,
        Q_input: float,
        Q_evap: float,
        dt_hours: float
    ):
        """슬러지 상태 업데이트"""
        # 수분 변화
        water_evaporated = evap_rate * dt_hours  # kg
        water_mass = self.sludge.mass * self.sludge.moisture / 100
        dry_mass = self.sludge.mass - water_mass

        new_water_mass = max(0, water_mass - water_evaporated)
        self.sludge.mass = dry_mass + new_water_mass

        if self.sludge.mass > 0:
            self.sludge.moisture = new_water_mass / self.sludge.mass * 100
        else:
            self.sludge.moisture = 0

        # 온도 변화
        Q_net = Q_input - Q_evap  # kW
        if self.sludge.mass > 0:
            dT = Q_net * 3600 * dt_hours / (self.sludge.mass * self.sludge.specific_heat)
            self.sludge.temperature = np.clip(
                self.sludge.temperature + dT,
                self.environment.ambient_temp,
                self.dryer.hot_air_temp
            )

    def _update_dryer_state(self, evap_rate: float, dt_hours: float):
        """건조기 상태 업데이트"""
        # 배기 온도/습도 추정
        self.dryer.exhaust_temp = (
            self.dryer.hot_air_temp * 0.3 +
            self.sludge.temperature * 0.7
        )

        # 배기 습도
        water_in_air = evap_rate * dt_hours  # kg
        air_mass = self.dryer.air_flow * 1.2 * dt_hours  # kg (공기 밀도 1.2 kg/m³)
        if air_mass > 0:
            specific_humidity = water_in_air / air_mass * 1000  # g/kg
            self.dryer.exhaust_humidity = min(100, 50 + specific_humidity * 5)

    def simulate(
        self,
        duration_minutes: float,
        control_schedule: Optional[List[Dict]] = None
    ) -> List[Dict]:
        """
        전체 시뮬레이션 실행

        Args:
            duration_minutes: 시뮬레이션 기간 (분)
            control_schedule: 제어 스케줄 [{time, controls}, ...]

        Returns:
            전체 이력
        """
        steps = int(duration_minutes / self.config.time_step)

        # 제어 스케줄 보간
        control_interp = None
        if control_schedule:
            control_interp = self._create_control_interpolator(control_schedule)

        for i in range(steps):
            # 제어 업데이트
            if control_interp:
                self._apply_controls(control_interp, self.simulation_time)

            self.step()

        return self.history

    def _create_control_interpolator(
        self,
        schedule: List[Dict]
    ) -> Dict[str, Callable]:
        """제어 보간기 생성"""
        times = [s['time'] for s in schedule]
        interpolators = {}

        for key in ['dryer_temp', 'hot_air_temp', 'air_flow', 'feed_rate']:
            values = [s['controls'].get(key, getattr(self.dryer, key)) for s in schedule]
            interpolators[key] = interp1d(
                times, values,
                kind='linear',
                bounds_error=False,
                fill_value=(values[0], values[-1])
            )

        return interpolators

    def _apply_controls(
        self,
        interpolators: Dict[str, Callable],
        time: float
    ):
        """제어 적용"""
        for key, interp in interpolators.items():
            setattr(self.dryer, key, float(interp(time)))

    def what_if(
        self,
        scenarios: List[Dict[str, Any]],
        duration_minutes: float = 120
    ) -> Dict[str, List[Dict]]:
        """
        What-if 분석

        Args:
            scenarios: [{name, controls}, ...]
            duration_minutes: 시뮬레이션 기간

        Returns:
            시나리오별 결과
        """
        results = {}
        original_state = (
            SludgeState(**self.sludge.__dict__),
            DryerState(**self.dryer.__dict__),
        )

        for scenario in scenarios:
            name = scenario['name']
            controls = scenario.get('controls', {})

            # 상태 리셋
            self.reset(
                sludge=SludgeState(**original_state[0].__dict__),
                dryer=DryerState(**{**original_state[1].__dict__, **controls}),
            )

            # 시뮬레이션
            history = self.simulate(duration_minutes)

            # KPI 계산
            kpis = self._calculate_kpis(history)

            results[name] = {
                'history': history,
                'kpis': kpis,
                'controls': controls,
            }

        # 원래 상태 복원
        self.sludge = original_state[0]
        self.dryer = original_state[1]

        return results

    def _calculate_kpis(self, history: List[Dict]) -> Dict[str, float]:
        """KPI 계산"""
        if not history:
            return {}

        initial = history[0]
        final = history[-1]

        total_energy = sum(h['process']['energy_consumption'] for h in history)
        total_evaporation = sum(h['process']['evaporation_rate'] for h in history)

        moisture_removed = initial['sludge']['moisture'] - final['sludge']['moisture']
        water_removed = (
            initial['sludge']['mass'] * initial['sludge']['moisture'] / 100 -
            final['sludge']['mass'] * final['sludge']['moisture'] / 100
        )

        return {
            'final_moisture': final['sludge']['moisture'],
            'moisture_removed': moisture_removed,
            'total_energy_kwh': total_energy,
            'specific_energy': total_energy / (water_removed + 0.01),
            'drying_efficiency': moisture_removed / (total_energy + 0.01),
            'simulation_duration': history[-1]['time'],
        }

    def get_state(self) -> Dict[str, Any]:
        """현재 상태 조회"""
        return {
            'sludge': self.sludge.__dict__,
            'dryer': self.dryer.__dict__,
            'environment': self.environment.__dict__,
            'simulation_time': self.simulation_time,
            'history_length': len(self.history),
        }


if __name__ == "__main__":
    # 테스트
    twin = DigitalTwin()
    twin.reset()

    # 시뮬레이션 실행
    history = twin.simulate(120)  # 2시간

    print(f"Initial moisture: {history[0]['sludge']['moisture']:.1f}%")
    print(f"Final moisture: {history[-1]['sludge']['moisture']:.1f}%")
    print(f"Total energy: {sum(h['process']['energy_consumption'] for h in history):.1f} kWh")
