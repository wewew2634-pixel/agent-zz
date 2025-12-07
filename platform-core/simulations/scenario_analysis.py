"""
시나리오 분석
5개 시나리오 비교 분석
"""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from pathlib import Path
import json
import yaml


@dataclass
class ScenarioResult:
    """시나리오 결과"""
    name: str
    description: str
    multipliers: Dict[str, float]
    five_year_projection: List[Dict[str, float]]
    total_revenue: float
    total_cost: float
    total_profit: float
    bep_year: Optional[int]
    final_customers: int
    valuation: float
    key_assumptions: List[str]


class ScenarioAnalyzer:
    """시나리오 분석기"""

    def __init__(self, config_path: Optional[str] = None):
        self.config = self._load_config(config_path)

    def _load_config(self, config_path: Optional[str] = None) -> Dict[str, Any]:
        if config_path is None:
            config_path = Path(__file__).parent.parent / "config" / "settings.yaml"

        try:
            with open(config_path, "r", encoding="utf-8") as f:
                return yaml.safe_load(f)
        except FileNotFoundError:
            return {}

    def analyze_all_scenarios(self) -> List[ScenarioResult]:
        """모든 시나리오 분석"""
        scenarios = self.config.get("scenarios", {})
        results = []

        for scenario_name, scenario_config in scenarios.items():
            result = self._analyze_scenario(scenario_name, scenario_config)
            results.append(result)

        return results

    def analyze_scenario(self, scenario_name: str) -> ScenarioResult:
        """특정 시나리오 분석"""
        scenarios = self.config.get("scenarios", {})
        scenario_config = scenarios.get(scenario_name, {})

        if not scenario_config:
            raise ValueError(f"알 수 없는 시나리오: {scenario_name}")

        return self._analyze_scenario(scenario_name, scenario_config)

    def _analyze_scenario(self, name: str, config: Dict[str, Any]) -> ScenarioResult:
        """시나리오 분석 수행"""
        multipliers = {
            "customer": config.get("customer_multiplier", 1.0),
            "cost": config.get("cost_multiplier", 1.0),
            "price": config.get("price_multiplier", 1.0),
            "funding": config.get("funding_probability_multiplier", 1.0),
        }

        # 5년 재무 예측
        projections = []
        total_revenue = 0
        total_cost = 0
        cumulative_profit = 0
        bep_year = None
        customers_list = []

        pricing = self.config.get("pricing", {})
        costs = self.config.get("costs", {})
        customer_plan = self.config.get("customer_acquisition", {})

        for year in range(1, 6):
            # 고객 수
            base_customers = customer_plan.get(f"year_{year}", year * 2)
            customers = int(base_customers * multipliers["customer"])
            customers_list.append(customers)

            # 고객 믹스
            mix = customer_plan.get("customer_mix", {"large": 0.2, "medium": 0.5, "small": 0.3})

            # 매출
            new_customers = customers if year == 1 else max(0, customers - customers_list[year-2])

            install_rev = 0
            license_rev = 0
            for size, ratio in mix.items():
                install_rev += new_customers * ratio * pricing.get("installation", {}).get(size, 30000) * multipliers["price"]
                license_rev += customers * ratio * pricing.get("license", {}).get(size, 3000) * multipliers["price"]

            year_revenue = install_rev + license_rev
            total_revenue += year_revenue

            # 비용
            team_key = f"year_{min(year, 3)}"
            team = self.config.get("team", {}).get(team_key, [])

            personnel_cost = 0
            for member in team:
                salary = costs.get("salaries", {}).get(member.get("salary_key", "ai_engineer_junior"), 4500)
                count = member.get("count", 1)
                personnel_cost += salary * count * 1.2

            fixed_cost = sum(costs.get("fixed_monthly", {}).values()) * 12
            rnd_cost = year_revenue * costs.get("rnd_rate", 20) / 100
            sales_cost = year_revenue * costs.get("sales_marketing_rate", 10) / 100

            year_cost = (personnel_cost + fixed_cost + rnd_cost + sales_cost) * multipliers["cost"]
            total_cost += year_cost

            year_profit = year_revenue - year_cost
            cumulative_profit += year_profit

            if cumulative_profit > 0 and bep_year is None:
                bep_year = 2024 + year

            projections.append({
                "year": 2024 + year,
                "customers": customers,
                "revenue": round(year_revenue, 0),
                "cost": round(year_cost, 0),
                "profit": round(year_profit, 0),
                "cumulative_profit": round(cumulative_profit, 0),
            })

        # 밸류에이션
        year_5_revenue = projections[-1]["revenue"]
        valuation = year_5_revenue * 5

        # 핵심 가정
        assumptions = self._get_assumptions(name, multipliers)

        return ScenarioResult(
            name=name,
            description=config.get("name", name),
            multipliers=multipliers,
            five_year_projection=projections,
            total_revenue=round(total_revenue, 0),
            total_cost=round(total_cost, 0),
            total_profit=round(cumulative_profit, 0),
            bep_year=bep_year,
            final_customers=customers_list[-1],
            valuation=round(valuation, 0),
            key_assumptions=assumptions,
        )

    def _get_assumptions(self, name: str, multipliers: Dict[str, float]) -> List[str]:
        """시나리오별 핵심 가정"""
        assumptions_map = {
            "base": [
                "시장 성장률 연 8.5%",
                "고객 획득 목표 100% 달성",
                "가격 및 비용 현행 유지",
            ],
            "optimistic": [
                "시장 반응 예상 초과",
                f"고객 획득 {multipliers['customer']*100:.0f}%",
                f"비용 {multipliers['cost']*100:.0f}% (효율화)",
                f"가격 {multipliers['price']*100:.0f}% (프리미엄)",
            ],
            "pessimistic": [
                "시장 진입 지연",
                f"고객 획득 {multipliers['customer']*100:.0f}%",
                f"비용 {multipliers['cost']*100:.0f}% (추가 투자)",
                f"가격 {multipliers['price']*100:.0f}% (경쟁 압력)",
            ],
            "stress": [
                "최악 시나리오 가정",
                "경쟁사 진입으로 시장 축소",
                "핵심 인력 이탈",
                "기술 개발 지연",
            ],
            "best_case": [
                "모든 가정 최선 달성",
                "정부지원사업 다수 수주",
                "대형 고객 조기 확보",
                "해외 진출 성공",
            ],
        }
        return assumptions_map.get(name, [f"고객 승수 {multipliers['customer']}x"])

    def compare_scenarios(self, results: List[ScenarioResult]) -> Dict[str, Any]:
        """시나리오 비교"""
        comparison = {
            "by_profit": sorted(results, key=lambda x: x.total_profit, reverse=True),
            "by_bep": sorted(results, key=lambda x: x.bep_year or 9999),
            "summary_table": [
                {
                    "scenario": r.name,
                    "description": r.description,
                    "profit": r.total_profit,
                    "bep_year": r.bep_year,
                    "customers": r.final_customers,
                    "valuation": r.valuation,
                }
                for r in results
            ],
            "best_scenario": max(results, key=lambda x: x.total_profit).name,
            "worst_scenario": min(results, key=lambda x: x.total_profit).name,
            "profit_range": {
                "min": min(r.total_profit for r in results),
                "max": max(r.total_profit for r in results),
            },
        }
        return comparison

    def print_comparison(self, results: List[ScenarioResult]) -> None:
        """비교 결과 출력"""
        comparison = self.compare_scenarios(results)

        print("\n" + "=" * 80)
        print("📊 시나리오 비교 분석")
        print("=" * 80)
        print("\n■ 시나리오별 5년 성과")
        print("-" * 80)
        print(f"{'시나리오':<15} | {'5년 손익(만원)':>15} | {'BEP':>8} | {'고객수':>6} | {'밸류(만원)':>12}")
        print("-" * 80)

        for item in comparison["summary_table"]:
            bep = str(item["bep_year"]) if item["bep_year"] else "N/A"
            print(f"{item['description']:<15} | {item['profit']:>15,.0f} | {bep:>8} | {item['customers']:>6} | {item['valuation']:>12,.0f}")

        print("-" * 80)
        print(f"\n✅ 최선 시나리오: {comparison['best_scenario']} ({comparison['profit_range']['max']:,.0f}만원)")
        print(f"❌ 최악 시나리오: {comparison['worst_scenario']} ({comparison['profit_range']['min']:,.0f}만원)")
        print(f"📈 손익 범위: {comparison['profit_range']['min']:,.0f} ~ {comparison['profit_range']['max']:,.0f}만원")
        print("=" * 80)

    def print_scenario_detail(self, result: ScenarioResult) -> None:
        """시나리오 상세 출력"""
        print("\n" + "=" * 60)
        print(f"📋 {result.description} ({result.name})")
        print("=" * 60)

        print("\n■ 핵심 가정")
        for assumption in result.key_assumptions:
            print(f"  - {assumption}")

        print("\n■ 승수 설정")
        for key, value in result.multipliers.items():
            print(f"  - {key}: {value:.1f}x")

        print("\n■ 5년 재무 전망")
        print("-" * 60)
        print(f"{'연도':>6} | {'고객':>4} | {'매출(만원)':>12} | {'비용(만원)':>12} | {'손익(만원)':>12}")
        print("-" * 60)

        for proj in result.five_year_projection:
            print(f"{proj['year']:>6} | {proj['customers']:>4} | {proj['revenue']:>12,.0f} | {proj['cost']:>12,.0f} | {proj['profit']:>12,.0f}")

        print("-" * 60)
        print(f"\n■ 핵심 지표")
        print(f"  - 5년 총 매출: {result.total_revenue:,.0f}만원")
        print(f"  - 5년 총 비용: {result.total_cost:,.0f}만원")
        print(f"  - 5년 누적 손익: {result.total_profit:,.0f}만원")
        print(f"  - 손익분기점: {result.bep_year if result.bep_year else 'N/A'}년")
        print(f"  - 5년차 고객: {result.final_customers}개")
        print(f"  - 예상 밸류에이션: {result.valuation:,.0f}만원")
        print("=" * 60)

    def save_results(self, results: List[ScenarioResult], output_dir: Optional[str] = None) -> str:
        """결과 저장"""
        if output_dir is None:
            output_dir = Path(__file__).parent.parent / "outputs"
        else:
            output_dir = Path(output_dir)

        output_dir.mkdir(parents=True, exist_ok=True)

        from datetime import datetime
        filename = f"scenario_analysis_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        filepath = output_dir / filename

        data = {
            "scenarios": [
                {
                    "name": r.name,
                    "description": r.description,
                    "multipliers": r.multipliers,
                    "five_year_projection": r.five_year_projection,
                    "total_revenue": r.total_revenue,
                    "total_cost": r.total_cost,
                    "total_profit": r.total_profit,
                    "bep_year": r.bep_year,
                    "final_customers": r.final_customers,
                    "valuation": r.valuation,
                    "key_assumptions": r.key_assumptions,
                }
                for r in results
            ],
            "comparison": self.compare_scenarios(results),
        }

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        return str(filepath)
