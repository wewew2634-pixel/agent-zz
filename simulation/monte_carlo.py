"""
Monte Carlo 시뮬레이션

사업 리스크 분석 및 재무 시뮬레이션
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
import numpy as np
from scipy import stats
from loguru import logger


@dataclass
class FinancialAssumptions:
    """재무 가정"""
    # 수익
    initial_fee_per_site: Tuple[float, float, float] = (3.0, 4.0, 5.0)  # 억원 (min, mode, max)
    annual_license_per_site: Tuple[float, float, float] = (0.4, 0.5, 0.6)  # 억원
    maintenance_rate: float = 0.15  # 도입비의 15%

    # 고객 확보
    year1_customers: Tuple[int, int, int] = (1, 2, 3)
    year2_customers: Tuple[int, int, int] = (2, 3, 5)
    year3_customers: Tuple[int, int, int] = (3, 5, 7)
    year4_customers: Tuple[int, int, int] = (5, 7, 10)
    year5_customers: Tuple[int, int, int] = (7, 10, 15)

    # 비용
    initial_team_size: int = 3
    salary_per_person: float = 0.8  # 억원/년
    rd_rate: float = 0.20
    sales_rate: float = 0.10
    admin_rate: float = 0.10

    # 할인율
    discount_rate: float = 0.12

    # 고객 이탈
    churn_rate: Tuple[float, float, float] = (0.03, 0.05, 0.08)


@dataclass
class MonteCarloConfig:
    """Monte Carlo 설정"""
    n_simulations: int = 10000
    seed: int = 42
    confidence_level: float = 0.95


class MonteCarloSimulator:
    """
    Monte Carlo 시뮬레이션

    - 재무 시뮬레이션
    - 리스크 분석
    - 민감도 분석
    """

    def __init__(
        self,
        assumptions: Optional[FinancialAssumptions] = None,
        config: Optional[MonteCarloConfig] = None,
    ):
        self.assumptions = assumptions or FinancialAssumptions()
        self.config = config or MonteCarloConfig()

        np.random.seed(self.config.seed)

        self.results: Dict[str, np.ndarray] = {}

    def triangular_sample(self, params: Tuple[float, float, float], size: int) -> np.ndarray:
        """삼각분포 샘플링"""
        low, mode, high = params
        return np.random.triangular(low, mode, high, size)

    def simulate_revenue(self, year: int, n_sims: int) -> np.ndarray:
        """연간 수익 시뮬레이션"""
        a = self.assumptions

        # 고객 수
        customer_params = [
            a.year1_customers,
            a.year2_customers,
            a.year3_customers,
            a.year4_customers,
            a.year5_customers,
        ]

        if year <= 5:
            new_customers = self.triangular_sample(customer_params[year - 1], n_sims).astype(int)
        else:
            new_customers = self.triangular_sample((10, 15, 20), n_sims).astype(int)

        # 누적 고객 (이탈 고려)
        churn = self.triangular_sample(a.churn_rate, n_sims)

        # 간단화: 누적 고객 계산
        if year == 1:
            active_customers = new_customers.astype(float)
        else:
            prev_customers = self.simulate_revenue(year - 1, n_sims) / 1.0  # 재귀 대신 단순화
            active_customers = new_customers + prev_customers * (1 - churn)

        # 실제로는 이전 결과를 캐시해야 함
        # 여기서는 단순화된 버전 사용
        cumulative_customers = np.zeros(n_sims)
        for y in range(1, year + 1):
            params = customer_params[min(y - 1, 4)]
            yearly_new = self.triangular_sample(params, n_sims)
            cumulative_customers += yearly_new * (1 - churn) ** (year - y)

        cumulative_customers = np.maximum(cumulative_customers, 0)

        # 수익 계산
        initial_fee = self.triangular_sample(a.initial_fee_per_site, n_sims) * new_customers
        license_fee = self.triangular_sample(a.annual_license_per_site, n_sims) * cumulative_customers
        maintenance = initial_fee * a.maintenance_rate

        total_revenue = initial_fee + license_fee + maintenance

        return total_revenue  # 억원

    def simulate_cost(self, year: int, n_sims: int, revenue: np.ndarray) -> np.ndarray:
        """연간 비용 시뮬레이션"""
        a = self.assumptions

        # 팀 규모 (수익에 비례하여 성장)
        base_team = a.initial_team_size
        team_growth = np.clip(revenue / 10, 0, 20)  # 매출 10억당 추가 인력
        team_size = base_team + team_growth

        # 인건비
        salary_cost = team_size * a.salary_per_person

        # R&D
        rd_cost = revenue * a.rd_rate

        # 영업/마케팅
        sales_cost = revenue * a.sales_rate

        # 관리비
        admin_cost = revenue * a.admin_rate

        total_cost = salary_cost + rd_cost + sales_cost + admin_cost

        return total_cost

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """전체 시뮬레이션 실행"""
        n_sims = self.config.n_simulations
        years = 5

        logger.info(f"Running {n_sims:,} Monte Carlo simulations...")

        # 연도별 결과
        revenues = np.zeros((years, n_sims))
        costs = np.zeros((years, n_sims))
        profits = np.zeros((years, n_sims))
        cash_flows = np.zeros((years, n_sims))

        for year in range(1, years + 1):
            rev = self.simulate_revenue(year, n_sims)
            cost = self.simulate_cost(year, n_sims, rev)
            profit = rev - cost

            revenues[year - 1] = rev
            costs[year - 1] = cost
            profits[year - 1] = profit

            # 할인된 현금흐름
            discount_factor = (1 + self.assumptions.discount_rate) ** year
            cash_flows[year - 1] = profit / discount_factor

        # NPV
        npv = cash_flows.sum(axis=0)

        # IRR 계산 (간소화)
        total_investment = 3.0  # 초기 투자 3억원
        total_returns = profits.sum(axis=0)
        irr = (total_returns / total_investment) ** (1 / years) - 1

        # BEP (손익분기)
        cumulative_profit = np.cumsum(profits, axis=0)
        bep_year = np.zeros(n_sims)
        for i in range(n_sims):
            bep_idx = np.where(cumulative_profit[:, i] > 0)[0]
            bep_year[i] = bep_idx[0] + 1 if len(bep_idx) > 0 else 6

        self.results = {
            "revenues": revenues,
            "costs": costs,
            "profits": profits,
            "cash_flows": cash_flows,
            "npv": npv,
            "irr": irr,
            "bep_year": bep_year,
            "cumulative_profit": cumulative_profit,
        }

        logger.info("Simulation complete")
        return self.results

    def analyze_results(self) -> Dict[str, Dict]:
        """결과 분석"""
        if not self.results:
            self.run_simulation()

        results = self.results
        ci = self.config.confidence_level

        analysis = {}

        # 5년차 수익
        year5_revenue = results["revenues"][-1]
        analysis["year5_revenue"] = {
            "mean": float(np.mean(year5_revenue)),
            "std": float(np.std(year5_revenue)),
            "median": float(np.median(year5_revenue)),
            "ci_lower": float(np.percentile(year5_revenue, (1 - ci) / 2 * 100)),
            "ci_upper": float(np.percentile(year5_revenue, (1 + ci) / 2 * 100)),
            "unit": "억원",
        }

        # NPV
        npv = results["npv"]
        analysis["npv"] = {
            "mean": float(np.mean(npv)),
            "std": float(np.std(npv)),
            "median": float(np.median(npv)),
            "ci_lower": float(np.percentile(npv, (1 - ci) / 2 * 100)),
            "ci_upper": float(np.percentile(npv, (1 + ci) / 2 * 100)),
            "prob_positive": float(np.mean(npv > 0) * 100),
            "unit": "억원",
        }

        # IRR
        irr = results["irr"]
        analysis["irr"] = {
            "mean": float(np.mean(irr) * 100),
            "std": float(np.std(irr) * 100),
            "median": float(np.median(irr) * 100),
            "unit": "%",
        }

        # BEP
        bep = results["bep_year"]
        analysis["bep"] = {
            "mean": float(np.mean(bep)),
            "median": float(np.median(bep)),
            "mode": float(stats.mode(bep, keepdims=True)[0][0]),
            "prob_within_3years": float(np.mean(bep <= 3) * 100),
            "prob_within_5years": float(np.mean(bep <= 5) * 100),
            "unit": "년",
        }

        # 5년 누적 수익
        total_profit = results["cumulative_profit"][-1]
        analysis["total_profit_5y"] = {
            "mean": float(np.mean(total_profit)),
            "std": float(np.std(total_profit)),
            "ci_lower": float(np.percentile(total_profit, (1 - ci) / 2 * 100)),
            "ci_upper": float(np.percentile(total_profit, (1 + ci) / 2 * 100)),
            "prob_positive": float(np.mean(total_profit > 0) * 100),
            "unit": "억원",
        }

        return analysis

    def sensitivity_analysis(self) -> Dict[str, float]:
        """민감도 분석"""
        base_npv = np.mean(self.results["npv"])

        sensitivities = {}
        perturbation = 0.1  # 10%

        # 주요 변수별 민감도
        variables = [
            ("initial_fee", "initial_fee_per_site"),
            ("license_fee", "annual_license_per_site"),
            ("customers", "year3_customers"),
            ("churn", "churn_rate"),
            ("discount_rate", "discount_rate"),
        ]

        for name, attr in variables:
            original = getattr(self.assumptions, attr)

            if isinstance(original, tuple):
                # 튜플인 경우 mode 값 변경
                new_val = tuple(v * (1 + perturbation) for v in original)
            else:
                new_val = original * (1 + perturbation)

            setattr(self.assumptions, attr, new_val)

            # 재시뮬레이션
            new_results = self.run_simulation()
            new_npv = np.mean(new_results["npv"])

            sensitivity = (new_npv - base_npv) / base_npv / perturbation
            sensitivities[name] = float(sensitivity)

            # 원래 값 복원
            setattr(self.assumptions, attr, original)

        # 원래 결과 복원
        self.run_simulation()

        return sensitivities

    def get_percentile_scenarios(self) -> Dict[str, Dict]:
        """시나리오별 결과"""
        if not self.results:
            self.run_simulation()

        npv = self.results["npv"]
        revenues = self.results["revenues"]

        scenarios = {
            "pessimistic_10th": {
                "percentile": 10,
                "npv": float(np.percentile(npv, 10)),
                "year5_revenue": float(np.percentile(revenues[-1], 10)),
            },
            "base_50th": {
                "percentile": 50,
                "npv": float(np.percentile(npv, 50)),
                "year5_revenue": float(np.percentile(revenues[-1], 50)),
            },
            "optimistic_90th": {
                "percentile": 90,
                "npv": float(np.percentile(npv, 90)),
                "year5_revenue": float(np.percentile(revenues[-1], 90)),
            },
        }

        return scenarios


def run_full_analysis() -> Dict:
    """전체 분석 실행"""
    simulator = MonteCarloSimulator(
        config=MonteCarloConfig(n_simulations=10000)
    )

    # 시뮬레이션 실행
    simulator.run_simulation()

    # 결과 분석
    analysis = simulator.analyze_results()

    # 시나리오
    scenarios = simulator.get_percentile_scenarios()

    # 민감도
    sensitivity = simulator.sensitivity_analysis()

    return {
        "analysis": analysis,
        "scenarios": scenarios,
        "sensitivity": sensitivity,
    }


if __name__ == "__main__":
    results = run_full_analysis()

    print("\n=== Monte Carlo 분석 결과 ===\n")

    print("📊 주요 지표:")
    for key, val in results["analysis"].items():
        print(f"  {key}:")
        for k, v in val.items():
            print(f"    {k}: {v}")
        print()

    print("🎯 시나리오별 결과:")
    for scenario, data in results["scenarios"].items():
        print(f"  {scenario}: NPV {data['npv']:.1f}억원, 5년차 매출 {data['year5_revenue']:.1f}억원")

    print("\n📈 민감도 분석:")
    for var, sens in results["sensitivity"].items():
        direction = "↑" if sens > 0 else "↓"
        print(f"  {var}: {sens:+.2f} ({direction})")
