"""
몬테카를로 시뮬레이션
확률적 비즈니스 시뮬레이션을 통한 리스크 분석
"""

import random
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
from pathlib import Path
import json
import yaml
import statistics


@dataclass
class SimulationResult:
    """시뮬레이션 결과"""
    iteration: int
    scenario: str
    five_year_revenue: float
    five_year_cost: float
    five_year_profit: float
    bep_year: Optional[int]
    funding_success: bool
    risks_occurred: List[str]
    final_customers: int
    final_valuation: float


@dataclass
class MonteCarloSummary:
    """몬테카를로 시뮬레이션 요약"""
    iterations: int
    mean_profit: float
    std_profit: float
    median_profit: float
    percentile_10: float
    percentile_90: float
    success_rate: float  # BEP 달성 비율
    funding_success_rate: float
    avg_risks_occurred: float
    mean_customers: float
    mean_valuation: float


class MonteCarloSimulator:
    """몬테카를로 시뮬레이터"""

    def __init__(self, config_path: Optional[str] = None):
        self.config = self._load_config(config_path)
        self.sim_config = self.config.get("simulation", {})
        self.iterations = self.sim_config.get("monte_carlo", {}).get("iterations", 1000)
        self.seed = self.sim_config.get("monte_carlo", {}).get("random_seed", 42)
        random.seed(self.seed)

    def _load_config(self, config_path: Optional[str] = None) -> Dict[str, Any]:
        if config_path is None:
            config_path = Path(__file__).parent.parent / "config" / "settings.yaml"

        try:
            with open(config_path, "r", encoding="utf-8") as f:
                return yaml.safe_load(f)
        except FileNotFoundError:
            return {}

    def run(self, scenario: str = "base") -> Tuple[List[SimulationResult], MonteCarloSummary]:
        """몬테카를로 시뮬레이션 실행"""
        # 시드 재설정으로 재현성 보장
        random.seed(self.seed)

        results = []

        for i in range(self.iterations):
            result = self._run_single_iteration(i, scenario)
            results.append(result)

        summary = self._calculate_summary(results)
        return results, summary

    def _run_single_iteration(self, iteration: int, scenario: str) -> SimulationResult:
        """단일 반복 실행"""
        # 시나리오 승수 가져오기
        scenarios = self.config.get("scenarios", {})
        base_multipliers = scenarios.get(scenario, {
            "customer_multiplier": 1.0,
            "cost_multiplier": 1.0,
            "price_multiplier": 1.0,
            "funding_probability_multiplier": 1.0,
        })

        # 확률적 변동 추가 (정규분포)
        customer_mult = self._add_variance(base_multipliers.get("customer_multiplier", 1.0), 0.2)
        cost_mult = self._add_variance(base_multipliers.get("cost_multiplier", 1.0), 0.15)
        price_mult = self._add_variance(base_multipliers.get("price_multiplier", 1.0), 0.1)
        funding_mult = self._add_variance(base_multipliers.get("funding_probability_multiplier", 1.0), 0.2)

        # 5년 재무 시뮬레이션
        revenue, cost, profit, customers = self._simulate_financials(
            customer_mult, cost_mult, price_mult
        )

        # BEP 계산
        bep_year = self._calculate_bep(revenue, cost)

        # 펀딩 시뮬레이션
        funding_success = self._simulate_funding(funding_mult)

        # 리스크 시뮬레이션
        risks_occurred = self._simulate_risks()

        # 리스크 영향 적용
        profit = self._apply_risk_impacts(profit, risks_occurred)

        # 밸류에이션 (5년차 매출 기준)
        valuation = revenue[-1] * random.uniform(4, 6) if revenue[-1] > 0 else 0

        return SimulationResult(
            iteration=iteration,
            scenario=scenario,
            five_year_revenue=sum(revenue),
            five_year_cost=sum(cost),
            five_year_profit=profit,
            bep_year=bep_year,
            funding_success=funding_success,
            risks_occurred=risks_occurred,
            final_customers=customers[-1],
            final_valuation=valuation,
        )

    def _add_variance(self, base: float, std: float) -> float:
        """정규분포 변동 추가"""
        return max(0.1, random.gauss(base, std * base))

    def _simulate_financials(
        self, customer_mult: float, cost_mult: float, price_mult: float
    ) -> Tuple[List[float], List[float], float, List[int]]:
        """재무 시뮬레이션"""
        pricing = self.config.get("pricing", {})
        costs = self.config.get("costs", {})
        customer_plan = self.config.get("customer_acquisition", {})

        revenue_by_year = []
        cost_by_year = []
        customers_by_year = []
        cumulative_profit = 0

        for year in range(1, 6):
            # 고객 수
            base_customers = customer_plan.get(f"year_{year}", year * 2)
            customers = max(1, int(base_customers * customer_mult))
            customers_by_year.append(customers)

            # 고객 믹스
            mix = customer_plan.get("customer_mix", {"large": 0.2, "medium": 0.5, "small": 0.3})

            # 매출
            new_customers = customers if year == 1 else max(0, customers - customers_by_year[year-2])

            install_rev = 0
            license_rev = 0
            for size, ratio in mix.items():
                install_rev += new_customers * ratio * pricing.get("installation", {}).get(size, 30000) * price_mult
                license_rev += customers * ratio * pricing.get("license", {}).get(size, 3000) * price_mult

            year_revenue = install_rev + license_rev
            revenue_by_year.append(year_revenue)

            # 비용
            team_key = f"year_{min(year, 3)}"
            team = self.config.get("team", {}).get(team_key, [])

            personnel_cost = 0
            for member in team:
                salary = costs.get("salaries", {}).get(member.get("salary_key", "ai_engineer_junior"), 4500)
                count = member.get("count", 1)
                personnel_cost += salary * count * 1.2  # 복리후생 포함

            fixed_cost = sum(costs.get("fixed_monthly", {}).values()) * 12
            rnd_cost = year_revenue * costs.get("rnd_rate", 20) / 100
            sales_cost = year_revenue * costs.get("sales_marketing_rate", 10) / 100

            year_cost = (personnel_cost + fixed_cost + rnd_cost + sales_cost) * cost_mult
            cost_by_year.append(year_cost)

            cumulative_profit += (year_revenue - year_cost)

        return revenue_by_year, cost_by_year, cumulative_profit, customers_by_year

    def _calculate_bep(self, revenue: List[float], cost: List[float]) -> Optional[int]:
        """손익분기점 계산"""
        cumulative = 0
        for i, (r, c) in enumerate(zip(revenue, cost)):
            cumulative += (r - c)
            if cumulative > 0:
                return 2025 + i
        return None

    def _simulate_funding(self, funding_mult: float) -> bool:
        """펀딩 성공 시뮬레이션"""
        funding_config = self.config.get("funding", {})

        # 최소 하나 이상의 펀딩 성공 여부
        for prog in funding_config.get("government", []):
            prob = min(prog.get("probability", 0.5) * funding_mult, 1.0)
            if random.random() < prob:
                return True

        for inv in funding_config.get("investment", []):
            prob = min(inv.get("probability", 0.3) * funding_mult, 1.0)
            if random.random() < prob:
                return True

        return False

    def _simulate_risks(self) -> List[str]:
        """리스크 발생 시뮬레이션"""
        risks = self.config.get("risks", [])
        occurred = []

        for risk in risks:
            if random.random() < risk.get("probability", 0.3):
                occurred.append(risk.get("id", "unknown"))

        return occurred

    def _apply_risk_impacts(self, profit: float, risks_occurred: List[str]) -> float:
        """리스크 영향 적용"""
        risks = self.config.get("risks", [])
        risk_map = {r.get("id"): r for r in risks}

        for risk_id in risks_occurred:
            risk = risk_map.get(risk_id, {})
            # 비용 증가
            profit -= risk.get("impact_cost", 0)
            # 매출 감소 (비율)
            if "impact_revenue_reduction" in risk:
                profit *= (1 - risk.get("impact_revenue_reduction", 0))

        return profit

    def _calculate_summary(self, results: List[SimulationResult]) -> MonteCarloSummary:
        """결과 요약 계산"""
        profits = [r.five_year_profit for r in results]
        customers = [r.final_customers for r in results]
        valuations = [r.final_valuation for r in results]
        risks_counts = [len(r.risks_occurred) for r in results]

        return MonteCarloSummary(
            iterations=len(results),
            mean_profit=statistics.mean(profits),
            std_profit=statistics.stdev(profits) if len(profits) > 1 else 0,
            median_profit=statistics.median(profits),
            percentile_10=sorted(profits)[int(len(profits) * 0.1)],
            percentile_90=sorted(profits)[int(len(profits) * 0.9)],
            success_rate=sum(1 for r in results if r.bep_year is not None) / len(results) * 100,
            funding_success_rate=sum(1 for r in results if r.funding_success) / len(results) * 100,
            avg_risks_occurred=statistics.mean(risks_counts),
            mean_customers=statistics.mean(customers),
            mean_valuation=statistics.mean(valuations),
        )

    def print_summary(self, summary: MonteCarloSummary) -> None:
        """요약 출력"""
        print("\n" + "=" * 60)
        print("🎲 몬테카를로 시뮬레이션 결과")
        print("=" * 60)
        print(f"\n📊 시뮬레이션 횟수: {summary.iterations:,}회")
        print(f"\n■ 5년 누적 손익 (만원)")
        print(f"  - 평균: {summary.mean_profit:,.0f}")
        print(f"  - 중앙값: {summary.median_profit:,.0f}")
        print(f"  - 표준편차: {summary.std_profit:,.0f}")
        print(f"  - 10% 분위: {summary.percentile_10:,.0f}")
        print(f"  - 90% 분위: {summary.percentile_90:,.0f}")
        print(f"\n■ 성공 지표")
        print(f"  - BEP 달성률: {summary.success_rate:.1f}%")
        print(f"  - 펀딩 성공률: {summary.funding_success_rate:.1f}%")
        print(f"  - 평균 리스크 발생: {summary.avg_risks_occurred:.1f}개")
        print(f"\n■ 5년차 예상")
        print(f"  - 평균 고객 수: {summary.mean_customers:.1f}개")
        print(f"  - 평균 밸류에이션: {summary.mean_valuation:,.0f}만원")
        print("=" * 60)

    def save_results(
        self, results: List[SimulationResult], summary: MonteCarloSummary, output_dir: Optional[str] = None
    ) -> str:
        """결과 저장"""
        if output_dir is None:
            output_dir = Path(__file__).parent.parent / "outputs"
        else:
            output_dir = Path(output_dir)

        output_dir.mkdir(parents=True, exist_ok=True)

        from datetime import datetime
        filename = f"monte_carlo_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        filepath = output_dir / filename

        data = {
            "summary": {
                "iterations": summary.iterations,
                "mean_profit": summary.mean_profit,
                "std_profit": summary.std_profit,
                "median_profit": summary.median_profit,
                "percentile_10": summary.percentile_10,
                "percentile_90": summary.percentile_90,
                "success_rate": summary.success_rate,
                "funding_success_rate": summary.funding_success_rate,
                "avg_risks_occurred": summary.avg_risks_occurred,
                "mean_customers": summary.mean_customers,
                "mean_valuation": summary.mean_valuation,
            },
            "sample_results": [
                {
                    "iteration": r.iteration,
                    "five_year_profit": r.five_year_profit,
                    "bep_year": r.bep_year,
                    "funding_success": r.funding_success,
                    "risks_occurred": r.risks_occurred,
                }
                for r in results[:100]  # 처음 100개만 저장
            ]
        }

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        return str(filepath)
