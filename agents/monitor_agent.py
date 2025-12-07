"""
모니터링 에이전트 (MonitorAgent)

VAE 기반 이상탐지 및 실시간 모니터링
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from datetime import datetime
from loguru import logger
import torch

from .base_agent import BaseAgent, AgentConfig
from ai.models import AnomalyDetector, VAEConfig, create_anomaly_detector


class MonitorAgent(BaseAgent):
    """
    모니터링 에이전트

    - 실시간 이상 탐지
    - 센서 상태 모니터링
    - 경보 생성 및 관리
    - 트렌드 분석
    """

    def __init__(
        self,
        model_path: Optional[str] = None,
        device: str = "cuda" if torch.cuda.is_available() else "cpu"
    ):
        config = AgentConfig(
            name="MonitorAgent",
            description="VAE 기반 이상탐지 및 모니터링",
            version="1.0.0",
            capabilities=[
                "anomaly_detection",
                "sensor_monitoring",
                "alert_generation",
                "trend_analysis",
            ],
            parameters={
                "alert_threshold": 0.8,
                "trend_window": 60,  # minutes
                "max_alerts_per_hour": 10,
            }
        )
        super().__init__(config)

        self.device = device
        self.detector = create_anomaly_detector(model_path)

        # 경보 이력
        self.alert_history: List[Dict] = []
        self._last_alert_time: Optional[datetime] = None

    def validate_input(self, context: Dict[str, Any]) -> bool:
        """입력 검증"""
        if "sensor_data" not in context:
            logger.error("Missing sensor_data")
            return False
        return True

    async def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """모니터링 실행"""
        sensor_data = context["sensor_data"]
        include_trend = context.get("include_trend", True)

        # 텐서 변환
        if isinstance(sensor_data, list):
            data = torch.tensor(sensor_data, dtype=torch.float32)
        else:
            data = sensor_data.clone()

        if data.dim() == 1:
            data = data.unsqueeze(0)

        data = data.to(self.device)

        # 이상 탐지
        detection_result = self.detector.detect(data)

        # 경보 생성
        alerts = self._generate_alerts(detection_result)

        # 시스템 상태 요약
        status = self._summarize_status(detection_result)

        result = {
            "status": status,
            "is_anomaly": detection_result["is_anomaly"].any().item(),
            "anomaly_score": float(detection_result["vae_score"].mean()),
            "severity": int(detection_result["severity"].max()),
            "alerts": alerts,
            "recommendations": detection_result["recommendations"],
            "sensor_health": self._check_sensor_health(data),
        }

        # 트렌드 분석
        if include_trend:
            result["trend"] = self._analyze_trend(data)

        if result["is_anomaly"]:
            logger.warning(
                f"Anomaly detected! Severity: {result['severity']}, "
                f"Score: {result['anomaly_score']:.2f}"
            )

        return result

    def _generate_alerts(self, detection_result: Dict) -> List[Dict]:
        """경보 생성"""
        alerts = []
        now = datetime.now()

        if not detection_result["is_anomaly"].any():
            return alerts

        # 경보 빈도 제한
        if self._last_alert_time:
            time_diff = (now - self._last_alert_time).total_seconds()
            recent_alerts = len([
                a for a in self.alert_history
                if (now - datetime.fromisoformat(a["timestamp"])).seconds < 3600
            ])
            if recent_alerts >= self.config.parameters["max_alerts_per_hour"]:
                return [{"type": "rate_limited", "message": "경보 빈도 제한 초과"}]

        severity = int(detection_result["severity"].max())
        severity_labels = ["정상", "주의", "위험"]

        alert = {
            "id": f"ALT-{now.strftime('%Y%m%d%H%M%S')}",
            "timestamp": now.isoformat(),
            "severity": severity,
            "severity_label": severity_labels[severity],
            "score": float(detection_result["vae_score"].mean()),
            "message": self._format_alert_message(detection_result),
            "recommendations": detection_result["recommendations"],
        }

        alerts.append(alert)
        self.alert_history.append(alert)
        self._last_alert_time = now

        # 이력 크기 제한
        if len(self.alert_history) > 1000:
            self.alert_history = self.alert_history[-500:]

        return alerts

    def _format_alert_message(self, detection_result: Dict) -> str:
        """경보 메시지 포맷팅"""
        violations = detection_result.get("rule_violations", [])
        if violations:
            sensors = [v["sensor"] for v in violations[:3]]
            return f"센서 이상 감지: {', '.join(sensors)}"
        return "운전 패턴 이상 감지"

    def _summarize_status(self, detection_result: Dict) -> str:
        """시스템 상태 요약"""
        if not detection_result["is_anomaly"].any():
            return "NORMAL"

        severity = int(detection_result["severity"].max())
        if severity >= 2:
            return "CRITICAL"
        elif severity >= 1:
            return "WARNING"
        return "NORMAL"

    def _check_sensor_health(self, data: torch.Tensor) -> Dict[str, str]:
        """센서 상태 체크"""
        sensor_names = [
            "input_moisture", "input_temp", "dryer_temp", "hot_air_temp",
            "air_flow", "feed_rate", "ambient_temp", "ambient_humidity",
            "evaporation", "exhaust_temp", "exhaust_humidity", "energy"
        ]

        health = {}
        data_np = data.cpu().numpy().squeeze()

        for i, name in enumerate(sensor_names[:min(len(sensor_names), data.shape[-1])]):
            value = data_np[i] if data.dim() == 1 else data_np[..., i].mean()

            # 간단한 NaN/Inf 체크
            if not torch.isfinite(torch.tensor(value)):
                health[name] = "FAULT"
            else:
                health[name] = "OK"

        return health

    def _analyze_trend(self, data: torch.Tensor) -> Dict[str, Any]:
        """트렌드 분석 (간소화)"""
        # 실제 구현에서는 시계열 데이터 필요
        return {
            "direction": "stable",
            "change_rate": 0.0,
            "forecast": "유지",
        }
