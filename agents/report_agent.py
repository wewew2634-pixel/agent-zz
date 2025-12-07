"""
리포팅 에이전트 (ReportAgent)

자동 보고서 생성 및 대시보드 데이터 제공
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass
from loguru import logger
import json


@dataclass
class ReportConfig:
    """보고서 설정"""
    type: str = "daily"  # daily, weekly, monthly
    format: str = "json"  # json, markdown, html
    include_charts: bool = True
    language: str = "ko"


from .base_agent import BaseAgent, AgentConfig


class ReportAgent(BaseAgent):
    """
    리포팅 에이전트

    - 일일/주간/월간 보고서 생성
    - 대시보드 데이터 집계
    - KPI 추적 및 분석
    - 이상치 하이라이트
    """

    def __init__(self):
        config = AgentConfig(
            name="ReportAgent",
            description="자동 보고서 생성 및 대시보드 데이터",
            version="1.0.0",
            capabilities=[
                "daily_report",
                "weekly_report",
                "monthly_report",
                "dashboard_data",
                "kpi_tracking",
            ],
            parameters={
                "default_format": "json",
                "include_recommendations": True,
                "anomaly_threshold": 2.0,
            }
        )
        super().__init__(config)

        # KPI 정의
        self.kpi_definitions = {
            "energy_efficiency": {
                "name": "에너지 효율",
                "unit": "kg/kWh",
                "target": 2.0,
                "direction": "higher_better",
            },
            "moisture_accuracy": {
                "name": "수분함량 정확도",
                "unit": "%",
                "target": 95.0,
                "direction": "higher_better",
            },
            "throughput": {
                "name": "처리량",
                "unit": "톤/일",
                "target": 50.0,
                "direction": "higher_better",
            },
            "uptime": {
                "name": "가동률",
                "unit": "%",
                "target": 95.0,
                "direction": "higher_better",
            },
            "carbon_reduction": {
                "name": "탄소 감축",
                "unit": "tCO2/일",
                "target": 5.0,
                "direction": "higher_better",
            },
        }

    def validate_input(self, context: Dict[str, Any]) -> bool:
        """입력 검증"""
        return True

    async def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """보고서 생성"""
        report_type = context.get("report_type", "daily")
        report_format = context.get("format", self.config.parameters["default_format"])
        date_range = context.get("date_range", self._get_default_date_range(report_type))
        operational_data = context.get("operational_data", self._generate_sample_data())

        # KPI 계산
        kpis = self._calculate_kpis(operational_data)

        # 트렌드 분석
        trends = self._analyze_trends(operational_data)

        # 이상치 탐지
        anomalies = self._detect_anomalies(operational_data)

        # 권장사항 생성
        recommendations = self._generate_recommendations(kpis, trends, anomalies)

        # 요약 생성
        summary = self._generate_summary(kpis, trends, anomalies)

        # 보고서 구조화
        report = {
            "metadata": {
                "report_type": report_type,
                "generated_at": datetime.now().isoformat(),
                "date_range": date_range,
                "format": report_format,
            },
            "summary": summary,
            "kpis": kpis,
            "trends": trends,
            "anomalies": anomalies,
            "recommendations": recommendations,
            "operational_data": self._aggregate_data(operational_data),
        }

        # 포맷 변환
        if report_format == "markdown":
            report["formatted"] = self._to_markdown(report)
        elif report_format == "html":
            report["formatted"] = self._to_html(report)

        logger.info(f"{report_type.capitalize()} report generated")

        return report

    def _get_default_date_range(self, report_type: str) -> Dict[str, str]:
        """기본 날짜 범위"""
        today = datetime.now().date()

        if report_type == "daily":
            start = today - timedelta(days=1)
            end = today
        elif report_type == "weekly":
            start = today - timedelta(days=7)
            end = today
        else:  # monthly
            start = today - timedelta(days=30)
            end = today

        return {
            "start": start.isoformat(),
            "end": end.isoformat(),
        }

    def _generate_sample_data(self) -> List[Dict]:
        """샘플 운영 데이터 생성"""
        import random
        data = []

        for i in range(24):
            data.append({
                "timestamp": (datetime.now() - timedelta(hours=24-i)).isoformat(),
                "moisture_in": 80 + random.uniform(-5, 5),
                "moisture_out": 10 + random.uniform(-2, 2),
                "energy_consumption": 100 + random.uniform(-20, 30),
                "throughput": 2000 + random.uniform(-200, 200),
                "dryer_temp": 200 + random.uniform(-10, 10),
                "uptime_percent": 100 if random.random() > 0.05 else 0,
            })

        return data

    def _calculate_kpis(self, data: List[Dict]) -> Dict[str, Dict]:
        """KPI 계산"""
        kpis = {}

        # 에너지 효율
        total_energy = sum(d.get("energy_consumption", 0) for d in data)
        total_throughput = sum(d.get("throughput", 0) for d in data)
        energy_efficiency = total_throughput / (total_energy + 0.01)

        kpis["energy_efficiency"] = {
            **self.kpi_definitions["energy_efficiency"],
            "value": energy_efficiency,
            "status": self._get_kpi_status("energy_efficiency", energy_efficiency),
            "change": "+5.2%",  # 예시
        }

        # 수분함량 정확도
        moisture_errors = [
            abs(d.get("moisture_out", 10) - 10) for d in data
        ]
        avg_error = sum(moisture_errors) / len(moisture_errors) if moisture_errors else 0
        accuracy = max(0, 100 - avg_error * 5)

        kpis["moisture_accuracy"] = {
            **self.kpi_definitions["moisture_accuracy"],
            "value": accuracy,
            "status": self._get_kpi_status("moisture_accuracy", accuracy),
            "change": "+1.5%",
        }

        # 처리량
        daily_throughput = total_throughput / 1000  # kg -> ton

        kpis["throughput"] = {
            **self.kpi_definitions["throughput"],
            "value": daily_throughput,
            "status": self._get_kpi_status("throughput", daily_throughput),
            "change": "+3.0%",
        }

        # 가동률
        uptime = sum(d.get("uptime_percent", 0) for d in data) / len(data)

        kpis["uptime"] = {
            **self.kpi_definitions["uptime"],
            "value": uptime,
            "status": self._get_kpi_status("uptime", uptime),
            "change": "-0.5%",
        }

        # 탄소 감축
        carbon_reduction = energy_efficiency * 0.5 * 0.424  # 예시 계수

        kpis["carbon_reduction"] = {
            **self.kpi_definitions["carbon_reduction"],
            "value": carbon_reduction,
            "status": self._get_kpi_status("carbon_reduction", carbon_reduction),
            "change": "+4.0%",
        }

        return kpis

    def _get_kpi_status(self, kpi_name: str, value: float) -> str:
        """KPI 상태 판정"""
        definition = self.kpi_definitions.get(kpi_name, {})
        target = definition.get("target", 0)
        direction = definition.get("direction", "higher_better")

        if direction == "higher_better":
            if value >= target:
                return "achieved"
            elif value >= target * 0.9:
                return "on_track"
            else:
                return "below_target"
        else:
            if value <= target:
                return "achieved"
            elif value <= target * 1.1:
                return "on_track"
            else:
                return "above_target"

    def _analyze_trends(self, data: List[Dict]) -> Dict[str, Dict]:
        """트렌드 분석"""
        trends = {}

        if len(data) < 2:
            return trends

        # 시간 순 정렬
        sorted_data = sorted(data, key=lambda x: x.get("timestamp", ""))

        metrics = ["moisture_out", "energy_consumption", "throughput"]

        for metric in metrics:
            values = [d.get(metric, 0) for d in sorted_data]

            if not values:
                continue

            first_half = values[:len(values)//2]
            second_half = values[len(values)//2:]

            first_avg = sum(first_half) / len(first_half)
            second_avg = sum(second_half) / len(second_half)

            change_percent = ((second_avg - first_avg) / (first_avg + 0.01)) * 100

            trends[metric] = {
                "direction": "up" if change_percent > 1 else "down" if change_percent < -1 else "stable",
                "change_percent": change_percent,
                "first_period_avg": first_avg,
                "second_period_avg": second_avg,
            }

        return trends

    def _detect_anomalies(self, data: List[Dict]) -> List[Dict]:
        """이상치 탐지"""
        anomalies = []
        threshold = self.config.parameters["anomaly_threshold"]

        metrics = ["moisture_out", "energy_consumption", "dryer_temp"]

        for metric in metrics:
            values = [d.get(metric, 0) for d in data]
            if not values:
                continue

            mean = sum(values) / len(values)
            variance = sum((v - mean) ** 2 for v in values) / len(values)
            std = variance ** 0.5

            for i, d in enumerate(data):
                value = d.get(metric, 0)
                z_score = abs(value - mean) / (std + 0.01)

                if z_score > threshold:
                    anomalies.append({
                        "timestamp": d.get("timestamp"),
                        "metric": metric,
                        "value": value,
                        "z_score": z_score,
                        "expected_range": f"{mean - 2*std:.1f} ~ {mean + 2*std:.1f}",
                        "severity": "high" if z_score > 3 else "medium",
                    })

        return anomalies

    def _generate_recommendations(
        self,
        kpis: Dict,
        trends: Dict,
        anomalies: List
    ) -> List[Dict]:
        """권장사항 생성"""
        recommendations = []

        # KPI 기반 권장사항
        for kpi_name, kpi_data in kpis.items():
            if kpi_data.get("status") == "below_target":
                recommendations.append({
                    "category": "performance",
                    "priority": "high",
                    "title": f"{kpi_data['name']} 개선 필요",
                    "description": f"현재 {kpi_data['value']:.1f}{kpi_data['unit']}로 목표 {kpi_data['target']}{kpi_data['unit']} 미달",
                    "actions": [
                        "운전 조건 최적화 검토",
                        "장비 상태 점검",
                        "프로세스 개선 방안 검토",
                    ],
                })

        # 트렌드 기반 권장사항
        for metric, trend in trends.items():
            if metric == "energy_consumption" and trend["direction"] == "up":
                recommendations.append({
                    "category": "efficiency",
                    "priority": "medium",
                    "title": "에너지 소비 증가 추세",
                    "description": f"에너지 소비가 {abs(trend['change_percent']):.1f}% 증가 추세",
                    "actions": [
                        "열효율 점검",
                        "단열 상태 확인",
                        "운전 스케줄 최적화",
                    ],
                })

        # 이상치 기반 권장사항
        if len(anomalies) > 3:
            recommendations.append({
                "category": "quality",
                "priority": "high",
                "title": "다수 이상치 발생",
                "description": f"{len(anomalies)}건의 이상치 감지됨",
                "actions": [
                    "센서 교정 확인",
                    "입력 슬러지 품질 점검",
                    "공정 안정성 분석",
                ],
            })

        return recommendations

    def _generate_summary(
        self,
        kpis: Dict,
        trends: Dict,
        anomalies: List
    ) -> Dict:
        """요약 생성"""
        achieved = sum(1 for k in kpis.values() if k.get("status") == "achieved")
        total = len(kpis)

        return {
            "kpi_achievement": f"{achieved}/{total}",
            "kpi_achievement_percent": (achieved / total * 100) if total > 0 else 0,
            "anomaly_count": len(anomalies),
            "overall_status": (
                "excellent" if achieved == total and not anomalies
                else "good" if achieved >= total * 0.8
                else "needs_improvement"
            ),
            "highlights": [
                f"KPI {achieved}개 목표 달성",
                f"이상치 {len(anomalies)}건 감지",
            ],
        }

    def _aggregate_data(self, data: List[Dict]) -> Dict:
        """데이터 집계"""
        if not data:
            return {}

        metrics = ["moisture_out", "energy_consumption", "throughput", "dryer_temp"]
        aggregated = {}

        for metric in metrics:
            values = [d.get(metric, 0) for d in data]
            if values:
                aggregated[metric] = {
                    "min": min(values),
                    "max": max(values),
                    "avg": sum(values) / len(values),
                    "count": len(values),
                }

        return aggregated

    def _to_markdown(self, report: Dict) -> str:
        """Markdown 변환"""
        md = []
        md.append(f"# {report['metadata']['report_type'].capitalize()} Report")
        md.append(f"\n생성일시: {report['metadata']['generated_at']}\n")

        md.append("## 요약")
        summary = report["summary"]
        md.append(f"- KPI 달성: {summary['kpi_achievement']} ({summary['kpi_achievement_percent']:.0f}%)")
        md.append(f"- 이상치: {summary['anomaly_count']}건")
        md.append(f"- 상태: {summary['overall_status']}\n")

        md.append("## KPI 현황")
        for name, kpi in report["kpis"].items():
            status_emoji = "✅" if kpi["status"] == "achieved" else "⚠️"
            md.append(f"- {status_emoji} **{kpi['name']}**: {kpi['value']:.1f}{kpi['unit']} (목표: {kpi['target']}{kpi['unit']})")

        if report["recommendations"]:
            md.append("\n## 권장사항")
            for rec in report["recommendations"]:
                md.append(f"- **{rec['title']}**: {rec['description']}")

        return "\n".join(md)

    def _to_html(self, report: Dict) -> str:
        """HTML 변환"""
        return f"""
        <html>
        <head><title>{report['metadata']['report_type'].capitalize()} Report</title></head>
        <body>
        <h1>{report['metadata']['report_type'].capitalize()} Report</h1>
        <p>Generated: {report['metadata']['generated_at']}</p>
        <pre>{json.dumps(report, indent=2, ensure_ascii=False)}</pre>
        </body>
        </html>
        """
