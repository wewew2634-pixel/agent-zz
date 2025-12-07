"""
기본 에이전트 클래스
모든 전문 에이전트의 기반이 되는 추상 클래스
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional
from pathlib import Path
import json
import yaml


@dataclass
class AgentResult:
    """에이전트 실행 결과"""
    agent_name: str
    status: str  # success, warning, error
    timestamp: str
    data: Dict[str, Any]
    summary: str
    recommendations: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "agent_name": self.agent_name,
            "status": self.status,
            "timestamp": self.timestamp,
            "data": self.data,
            "summary": self.summary,
            "recommendations": self.recommendations,
            "warnings": self.warnings,
            "errors": self.errors,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)


class BaseAgent(ABC):
    """기본 에이전트 추상 클래스"""

    def __init__(self, config_path: Optional[str] = None):
        self.name = self.__class__.__name__
        self.config = self._load_config(config_path)
        self.data = self._load_data()
        self.scenario = "base"

    def _load_config(self, config_path: Optional[str] = None) -> Dict[str, Any]:
        """설정 파일 로드"""
        if config_path is None:
            config_path = Path(__file__).parent.parent / "config" / "settings.yaml"

        try:
            with open(config_path, "r", encoding="utf-8") as f:
                return yaml.safe_load(f)
        except FileNotFoundError:
            print(f"설정 파일을 찾을 수 없습니다: {config_path}")
            return {}

    def _load_data(self) -> Dict[str, Any]:
        """데이터 파일들 로드"""
        data_dir = Path(__file__).parent.parent / "data"
        data = {}

        data_files = [
            "market_data.json",
            "competitor_data.json",
            "facility_specs.json",
            "policy_data.json",
        ]

        for filename in data_files:
            filepath = data_dir / filename
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    key = filename.replace(".json", "").replace("_data", "")
                    data[key] = json.load(f)
            except FileNotFoundError:
                print(f"데이터 파일을 찾을 수 없습니다: {filepath}")

        return data

    def set_scenario(self, scenario: str) -> None:
        """시나리오 설정"""
        valid_scenarios = ["base", "optimistic", "pessimistic", "stress", "best_case"]
        if scenario in valid_scenarios:
            self.scenario = scenario
        else:
            raise ValueError(f"유효하지 않은 시나리오: {scenario}. 가능한 값: {valid_scenarios}")

    def get_scenario_multipliers(self) -> Dict[str, float]:
        """시나리오별 승수 반환"""
        scenarios = self.config.get("scenarios", {})
        return scenarios.get(self.scenario, {
            "customer_multiplier": 1.0,
            "cost_multiplier": 1.0,
            "price_multiplier": 1.0,
            "funding_probability_multiplier": 1.0,
        })

    @abstractmethod
    def analyze(self) -> AgentResult:
        """분석 수행 (하위 클래스에서 구현)"""
        pass

    def run(self, scenario: str = "base") -> AgentResult:
        """에이전트 실행"""
        self.set_scenario(scenario)
        return self.analyze()

    def format_currency(self, value: float, unit: str = "만원") -> str:
        """통화 포맷팅"""
        if unit == "억원":
            return f"{value / 10000:,.1f}억원"
        return f"{value:,.0f}만원"

    def format_percentage(self, value: float) -> str:
        """퍼센트 포맷팅"""
        return f"{value:.1f}%"

    def get_timestamp(self) -> str:
        """현재 타임스탬프 반환"""
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def save_result(self, result: AgentResult, output_dir: Optional[str] = None) -> str:
        """결과 저장"""
        if output_dir is None:
            output_dir = Path(__file__).parent.parent / "outputs"
        else:
            output_dir = Path(output_dir)

        output_dir.mkdir(parents=True, exist_ok=True)

        filename = f"{self.name}_{self.scenario}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        filepath = output_dir / filename

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(result.to_json())

        return str(filepath)

    def print_result(self, result: AgentResult) -> None:
        """결과 출력"""
        print("\n" + "=" * 60)
        print(f"🤖 {result.agent_name} 분석 결과")
        print(f"📅 {result.timestamp}")
        print(f"📊 시나리오: {self.scenario}")
        print("=" * 60)
        print(f"\n📋 요약:\n{result.summary}")

        if result.recommendations:
            print("\n💡 권장 사항:")
            for i, rec in enumerate(result.recommendations, 1):
                print(f"  {i}. {rec}")

        if result.warnings:
            print("\n⚠️ 주의 사항:")
            for warning in result.warnings:
                print(f"  - {warning}")

        if result.errors:
            print("\n❌ 오류:")
            for error in result.errors:
                print(f"  - {error}")

        print("\n" + "=" * 60)
