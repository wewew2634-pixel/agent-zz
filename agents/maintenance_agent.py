"""
유지보수 에이전트 (MaintenanceAgent)

예지보전 및 장비 수명 예측
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from loguru import logger
import numpy as np


@dataclass
class EquipmentStatus:
    """장비 상태"""
    id: str
    name: str
    type: str
    operating_hours: float
    last_maintenance: datetime
    health_score: float = 100.0
    failure_probability: float = 0.0
    components: Dict[str, float] = field(default_factory=dict)


from .base_agent import BaseAgent, AgentConfig


class MaintenanceAgent(BaseAgent):
    """
    유지보수 에이전트

    - 예지보전 (Predictive Maintenance)
    - 장비 수명 예측 (RUL)
    - 유지보수 스케줄링
    - 부품 교체 권장
    """

    def __init__(self):
        config = AgentConfig(
            name="MaintenanceAgent",
            description="예지보전 및 장비 수명 예측",
            version="1.0.0",
            capabilities=[
                "predictive_maintenance",
                "rul_prediction",
                "maintenance_scheduling",
                "spare_parts_planning",
            ],
            parameters={
                "health_threshold": 70.0,
                "maintenance_interval_days": 30,
                "prediction_horizon_days": 90,
            }
        )
        super().__init__(config)

        # 장비 목록
        self.equipment: Dict[str, EquipmentStatus] = {}

        # 고장 이력
        self.failure_history: List[Dict] = []

        # 컴포넌트별 수명 특성 (Weibull 파라미터)
        self.component_life = {
            "belt": {"shape": 2.5, "scale": 5000},      # hours
            "bearing": {"shape": 3.0, "scale": 8000},
            "motor": {"shape": 2.0, "scale": 20000},
            "heater": {"shape": 1.8, "scale": 10000},
            "fan": {"shape": 2.2, "scale": 15000},
            "sensor": {"shape": 1.5, "scale": 25000},
        }

    def validate_input(self, context: Dict[str, Any]) -> bool:
        """입력 검증"""
        return True

    async def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """유지보수 분석 실행"""
        equipment_data = context.get("equipment", [])
        sensor_data = context.get("sensor_data", None)
        prediction_horizon = context.get(
            "horizon_days",
            self.config.parameters["prediction_horizon_days"]
        )

        # 장비 상태 업데이트
        self._update_equipment(equipment_data)

        # 건강 점수 계산
        health_scores = self._calculate_health_scores(sensor_data)

        # RUL 예측
        rul_predictions = self._predict_rul()

        # 유지보수 스케줄 생성
        maintenance_schedule = self._generate_maintenance_schedule(
            prediction_horizon
        )

        # 부품 교체 권장
        spare_parts = self._recommend_spare_parts(rul_predictions)

        # 경보
        alerts = self._generate_alerts(health_scores, rul_predictions)

        result = {
            "equipment_status": [e.__dict__ for e in self.equipment.values()],
            "health_scores": health_scores,
            "rul_predictions": rul_predictions,
            "maintenance_schedule": maintenance_schedule,
            "spare_parts_recommendation": spare_parts,
            "alerts": alerts,
            "summary": self._generate_summary(health_scores, alerts),
        }

        if alerts:
            logger.warning(f"Maintenance alerts: {len(alerts)} issues detected")

        return result

    def _update_equipment(self, equipment_data: List[Dict]):
        """장비 상태 업데이트"""
        if not equipment_data:
            # 기본 장비 목록 생성
            default_equipment = [
                {"id": "DRY-001", "name": "Belt Dryer #1", "type": "belt_dryer",
                 "operating_hours": 5000, "last_maintenance": "2024-06-01"},
                {"id": "FAN-001", "name": "Hot Air Fan #1", "type": "fan",
                 "operating_hours": 8000, "last_maintenance": "2024-05-15"},
                {"id": "HTR-001", "name": "Heater Unit #1", "type": "heater",
                 "operating_hours": 6500, "last_maintenance": "2024-07-01"},
                {"id": "CONV-001", "name": "Conveyor Belt", "type": "conveyor",
                 "operating_hours": 4500, "last_maintenance": "2024-08-01"},
            ]
            equipment_data = default_equipment

        for eq in equipment_data:
            self.equipment[eq["id"]] = EquipmentStatus(
                id=eq["id"],
                name=eq["name"],
                type=eq["type"],
                operating_hours=eq.get("operating_hours", 0),
                last_maintenance=datetime.fromisoformat(eq["last_maintenance"])
                    if isinstance(eq.get("last_maintenance"), str)
                    else eq.get("last_maintenance", datetime.now()),
                components=eq.get("components", {}),
            )

    def _calculate_health_scores(
        self,
        sensor_data: Optional[Dict]
    ) -> Dict[str, float]:
        """건강 점수 계산"""
        scores = {}

        for eq_id, eq in self.equipment.items():
            # 기본 점수: 운전 시간 기반 감가
            base_score = 100.0

            # 운전 시간에 따른 감소
            operating_factor = np.exp(-eq.operating_hours / 50000)
            base_score *= (0.5 + 0.5 * operating_factor)

            # 마지막 유지보수 이후 시간
            days_since_maintenance = (datetime.now() - eq.last_maintenance).days
            maintenance_factor = np.exp(-days_since_maintenance / 180)
            base_score *= (0.7 + 0.3 * maintenance_factor)

            # 센서 데이터 기반 조정 (있는 경우)
            if sensor_data and eq_id in sensor_data:
                vibration = sensor_data[eq_id].get("vibration", 0)
                temperature = sensor_data[eq_id].get("temperature", 0)

                if vibration > 5.0:  # mm/s 기준
                    base_score -= (vibration - 5.0) * 5
                if temperature > 80:  # °C 기준
                    base_score -= (temperature - 80) * 2

            scores[eq_id] = max(0, min(100, base_score))
            eq.health_score = scores[eq_id]

        return scores

    def _predict_rul(self) -> Dict[str, Dict]:
        """잔여 수명 (RUL) 예측"""
        predictions = {}

        for eq_id, eq in self.equipment.items():
            # Weibull 분포 기반 예측
            eq_type = eq.type.split("_")[0] if "_" in eq.type else eq.type

            if eq_type in self.component_life:
                params = self.component_life[eq_type]
            else:
                params = {"shape": 2.0, "scale": 10000}

            shape, scale = params["shape"], params["scale"]
            current_hours = eq.operating_hours

            # RUL 계산 (조건부 생존 함수)
            survival_prob = np.exp(-(current_hours / scale) ** shape)
            mean_rul = scale * (1 - (current_hours / scale) ** shape)
            mean_rul = max(0, mean_rul)

            # 신뢰 구간
            rul_lower = mean_rul * 0.7
            rul_upper = mean_rul * 1.3

            # 일수로 변환 (24시간/일 가정, 가동률 70%)
            hours_per_day = 24 * 0.7

            predictions[eq_id] = {
                "equipment_name": eq.name,
                "current_hours": current_hours,
                "rul_hours": mean_rul,
                "rul_days": mean_rul / hours_per_day,
                "confidence_interval": {
                    "lower_days": rul_lower / hours_per_day,
                    "upper_days": rul_upper / hours_per_day,
                },
                "failure_probability_30days": 1 - np.exp(
                    -((current_hours + 30 * hours_per_day) / scale) ** shape
                ) + np.exp(-(current_hours / scale) ** shape),
                "health_score": eq.health_score,
            }

            eq.failure_probability = predictions[eq_id]["failure_probability_30days"]

        return predictions

    def _generate_maintenance_schedule(
        self,
        horizon_days: int
    ) -> List[Dict]:
        """유지보수 스케줄 생성"""
        schedule = []
        today = datetime.now().date()

        for eq_id, eq in self.equipment.items():
            # 마지막 유지보수 이후 일수
            days_since = (datetime.now() - eq.last_maintenance).days

            # 다음 유지보수 예정일
            interval = self.config.parameters["maintenance_interval_days"]
            if eq.health_score < self.config.parameters["health_threshold"]:
                interval = interval // 2  # 상태 불량 시 주기 단축

            next_maintenance = eq.last_maintenance + timedelta(days=interval)

            if next_maintenance.date() <= today + timedelta(days=horizon_days):
                schedule.append({
                    "equipment_id": eq_id,
                    "equipment_name": eq.name,
                    "scheduled_date": next_maintenance.date().isoformat(),
                    "maintenance_type": "preventive" if eq.health_score >= 70 else "corrective",
                    "priority": "high" if eq.health_score < 50 else "normal",
                    "estimated_duration_hours": 4 if eq.health_score >= 70 else 8,
                    "health_score": eq.health_score,
                })

        # 날짜순 정렬
        schedule.sort(key=lambda x: x["scheduled_date"])

        return schedule

    def _recommend_spare_parts(
        self,
        rul_predictions: Dict
    ) -> List[Dict]:
        """부품 교체 권장"""
        recommendations = []

        for eq_id, pred in rul_predictions.items():
            if pred["rul_days"] < 30:
                eq = self.equipment[eq_id]
                recommendations.append({
                    "equipment_id": eq_id,
                    "equipment_name": eq.name,
                    "urgency": "immediate" if pred["rul_days"] < 7 else "soon",
                    "estimated_replacement_date": (
                        datetime.now() + timedelta(days=pred["rul_days"])
                    ).date().isoformat(),
                    "recommended_parts": self._get_parts_list(eq.type),
                    "estimated_cost": self._estimate_parts_cost(eq.type),
                })

        return recommendations

    def _get_parts_list(self, equipment_type: str) -> List[str]:
        """장비 유형별 부품 목록"""
        parts_map = {
            "belt_dryer": ["Belt", "Rollers", "Drive motor", "Sensors"],
            "belt": ["Belt", "Tensioner", "Pulleys"],
            "fan": ["Fan blade", "Motor", "Bearings", "Belt"],
            "heater": ["Heating element", "Thermostat", "Insulation"],
            "conveyor": ["Belt", "Rollers", "Motor", "Gearbox"],
        }
        return parts_map.get(equipment_type, ["General parts kit"])

    def _estimate_parts_cost(self, equipment_type: str) -> float:
        """부품 비용 추정 (만원)"""
        cost_map = {
            "belt_dryer": 500,
            "belt": 100,
            "fan": 200,
            "heater": 300,
            "conveyor": 150,
        }
        return cost_map.get(equipment_type, 100) * 10000  # 원

    def _generate_alerts(
        self,
        health_scores: Dict,
        rul_predictions: Dict
    ) -> List[Dict]:
        """경보 생성"""
        alerts = []

        for eq_id, score in health_scores.items():
            eq = self.equipment[eq_id]
            pred = rul_predictions.get(eq_id, {})

            if score < 50:
                alerts.append({
                    "equipment_id": eq_id,
                    "equipment_name": eq.name,
                    "type": "critical_health",
                    "severity": "critical",
                    "message": f"장비 건강 점수 심각: {score:.1f}%",
                    "action": "즉시 점검 필요",
                })
            elif score < 70:
                alerts.append({
                    "equipment_id": eq_id,
                    "equipment_name": eq.name,
                    "type": "low_health",
                    "severity": "warning",
                    "message": f"장비 건강 점수 저하: {score:.1f}%",
                    "action": "예방 정비 권장",
                })

            if pred.get("rul_days", 365) < 7:
                alerts.append({
                    "equipment_id": eq_id,
                    "equipment_name": eq.name,
                    "type": "imminent_failure",
                    "severity": "critical",
                    "message": f"장비 고장 임박: {pred['rul_days']:.0f}일 이내",
                    "action": "부품 교체 또는 장비 교체 필요",
                })

        return alerts

    def _generate_summary(
        self,
        health_scores: Dict,
        alerts: List
    ) -> Dict:
        """요약 생성"""
        avg_health = np.mean(list(health_scores.values()))
        critical_count = sum(1 for a in alerts if a["severity"] == "critical")
        warning_count = sum(1 for a in alerts if a["severity"] == "warning")

        return {
            "average_health": avg_health,
            "total_equipment": len(health_scores),
            "critical_alerts": critical_count,
            "warning_alerts": warning_count,
            "overall_status": (
                "critical" if critical_count > 0
                else "warning" if warning_count > 0
                else "good"
            ),
        }
