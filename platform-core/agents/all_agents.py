"""
8개 전문 에이전트 구현
- MarketAgent: 시장 분석
- TechAgent: 기술/TRL 평가
- FinanceAgent: 재무 시뮬레이션
- FundingAgent: 펀딩 전략
- HRAgent: 팀/채용
- RiskAgent: 리스크 분석
- PolicyAgent: 정책 분석
- ExecutionAgent: 실행 관리
"""

from typing import Any, Dict, List, Optional
from .base_agent import BaseAgent, AgentResult


class MarketAgent(BaseAgent):
    """시장 분석 에이전트"""

    def analyze(self) -> AgentResult:
        market = self.data.get("market", {})
        competitor = self.data.get("competitor", {})
        multipliers = self.get_scenario_multipliers()

        # TAM/SAM/SOM 계산 (data와 config 모두에서 fallback)
        market_size = market.get("market_size", {})
        config_market = self.config.get("market", {})

        # data에서 먼저 찾고, 없으면 config에서 찾음
        tam_data = market_size.get("tam", {})
        tam = tam_data.get("value", config_market.get("tam", 12000)) if isinstance(tam_data, dict) else tam_data

        sam_data = market_size.get("sam", {})
        sam = sam_data.get("value", config_market.get("sam", 3000)) if isinstance(sam_data, dict) else sam_data

        som_data = market_size.get("som", {})
        som_base = som_data.get("value", config_market.get("som", 150)) if isinstance(som_data, dict) else som_data
        som = som_base * multipliers.get("customer_multiplier", 1.0)

        # 시장 성장률
        growth_rate = config_market.get("growth_rate", 8.5)

        # 경쟁사 분석
        domestic_competitors = competitor.get("domestic_competitors", [])
        competitive_position = competitor.get("competitive_positioning", {})

        # 5년 시장 전망
        market_projection = []
        current_tam = tam
        for year in range(1, 6):
            current_tam *= (1 + growth_rate / 100)
            market_projection.append({
                "year": 2024 + year,
                "tam": round(current_tam, 0),
                "sam": round(current_tam * (sam / tam), 0),
                "target_share": round(som / (current_tam * (sam / tam)) * 100, 2)
            })

        data = {
            "market_size": {
                "tam": {"value": tam, "unit": "억원/년", "description": "전체 슬러지 처리 시장"},
                "sam": {"value": sam, "unit": "억원/년", "description": "AI 최적화 도입 가능 시장"},
                "som": {"value": round(som, 0), "unit": "억원/년", "description": "5년 목표 획득 시장"},
            },
            "growth_rate": growth_rate,
            "market_projection": market_projection,
            "competitive_analysis": {
                "total_competitors": len(domestic_competitors),
                "main_competitors": [c["name"] for c in domestic_competitors[:3]],
                "our_strengths": [d["factor"] for d in competitive_position.get("key_differentiators", []) if d.get("score", 0) > 7],
                "our_weaknesses": [d["factor"] for d in competitive_position.get("key_differentiators", []) if d.get("score", 0) < 4],
            },
            "customer_segments": market.get("customer_segments", {}),
            "market_trends": market.get("market_trends", {}),
        }

        summary = f"""
📊 시장 분석 결과 ({self.scenario} 시나리오)

■ 시장 규모 (2024년 기준)
  - TAM (전체 시장): {self.format_currency(tam * 10000, '억원')}
  - SAM (접근 가능): {self.format_currency(sam * 10000, '억원')}
  - SOM (목표 시장): {self.format_currency(som * 10000, '억원')}

■ 시장 성장률: 연 {growth_rate}%

■ 경쟁 현황
  - 주요 경쟁사: {', '.join(data['competitive_analysis']['main_competitors'])}
  - 당사 강점: {', '.join(data['competitive_analysis']['our_strengths'])}
  - 보완 필요: {', '.join(data['competitive_analysis']['our_weaknesses'])}

■ 5년 후 예상
  - TAM: {self.format_currency(market_projection[-1]['tam'] * 10000, '억원')}
  - 목표 점유율: {market_projection[-1]['target_share']}%
"""

        recommendations = [
            "대형 처리장(50개소) 집중 공략으로 초기 레퍼런스 확보",
            "경쟁사 대비 가격 30% 낮게 설정하여 진입장벽 돌파",
            "파일럿 무료 제공으로 기술력 입증 기회 확보",
            "탄소중립 정책 연계 마케팅 강화",
        ]

        warnings = []
        if som / sam * 100 > 10:
            warnings.append(f"목표 시장점유율({som/sam*100:.1f}%)이 높음. 현실적 조정 필요")

        return AgentResult(
            agent_name=self.name,
            status="success",
            timestamp=self.get_timestamp(),
            data=data,
            summary=summary,
            recommendations=recommendations,
            warnings=warnings,
        )


class TechAgent(BaseAgent):
    """기술/TRL 에이전트"""

    def analyze(self) -> AgentResult:
        tech_config = self.config.get("technology", {})
        facility = self.data.get("facility_specs", {})

        current_trl = tech_config.get("current_trl", 4)
        target_trl = tech_config.get("target_trl", 8)
        milestones = tech_config.get("milestones", [])

        # 기술 성능 지표
        performance = facility.get("performance_metrics", {})

        # 15개월 로드맵 생성
        roadmap = []
        current_month = 0
        for ms in milestones:
            duration = ms.get("duration_months", 6)
            roadmap.append({
                "phase": ms.get("name"),
                "start_month": current_month,
                "end_month": current_month + duration,
                "trl_target": ms.get("trl_target"),
                "cost_manwon": ms.get("cost"),
                "key_deliverables": self._get_deliverables(ms.get("name")),
            })
            current_month += duration

        # AI 시스템 요구사항
        ai_requirements = facility.get("ai_system_requirements", {})

        data = {
            "current_trl": current_trl,
            "target_trl": target_trl,
            "trl_gap": target_trl - current_trl,
            "roadmap": roadmap,
            "total_development_months": sum(ms.get("duration_months", 6) for ms in milestones),
            "total_development_cost": sum(ms.get("cost", 0) for ms in milestones),
            "performance_targets": performance,
            "ai_requirements": ai_requirements,
            "patent_strategy": {
                "core_patents": ["AI 슬러지 건조 최적화 알고리즘", "실시간 에너지 효율 예측 시스템"],
                "defensive_patents": ["데이터 수집 방법", "센서 배치 최적화"],
                "timeline": "MVP 완료 후 6개월 내 출원",
            },
        }

        summary = f"""
🔬 기술 분석 결과 ({self.scenario} 시나리오)

■ TRL 현황
  - 현재: TRL {current_trl} (실험실 검증 완료)
  - 목표: TRL {target_trl} (시스템 완성)
  - 갭: {target_trl - current_trl} 단계

■ 개발 로드맵 ({sum(ms.get('duration_months', 6) for ms in milestones)}개월)
"""
        for phase in roadmap:
            summary += f"  - {phase['phase']}: {phase['start_month']+1}~{phase['end_month']}개월 (TRL {phase['trl_target']})\n"

        summary += f"""
■ 총 개발 비용: {self.format_currency(data['total_development_cost'])}

■ 핵심 성능 목표
  - 에너지 효율: 30% 개선
  - 건조 효율: 60% → 85%
  - 가동률: 85% → 95%
"""

        recommendations = [
            "MVP 단계에서 핵심 알고리즘 특허 출원",
            "파일럿 시설 확보하여 TRL 6 달성 가속화",
            "KAIST 연구실과 지속적 협력 유지",
            "오픈소스 라이브러리 활용으로 개발 기간 단축",
        ]

        return AgentResult(
            agent_name=self.name,
            status="success",
            timestamp=self.get_timestamp(),
            data=data,
            summary=summary,
            recommendations=recommendations,
        )

    def _get_deliverables(self, phase_name: str) -> List[str]:
        deliverables = {
            "MVP 개발": ["핵심 알고리즘 구현", "기본 대시보드", "시뮬레이션 환경"],
            "파일럿 실증": ["현장 설치", "데이터 수집 시스템", "성능 검증 보고서"],
            "상용화 개발": ["완제품 소프트웨어", "사용자 매뉴얼", "유지보수 체계"],
            "대규모 실증": ["다중 사이트 운영", "안정성 검증", "고객 피드백 반영"],
        }
        return deliverables.get(phase_name, ["상세 계획 필요"])


class FinanceAgent(BaseAgent):
    """재무 시뮬레이션 에이전트"""

    def analyze(self) -> AgentResult:
        pricing = self.config.get("pricing", {})
        costs = self.config.get("costs", {})
        customer_plan = self.config.get("customer_acquisition", {})
        multipliers = self.get_scenario_multipliers()

        # 5년 재무 예측
        projections = []
        cumulative_profit = 0
        bep_year = None

        for year in range(1, 6):
            # 고객 수 (시나리오 반영)
            base_customers = customer_plan.get(f"year_{year}", year * 2)
            customers = int(base_customers * multipliers.get("customer_multiplier", 1.0))

            # 고객 믹스
            mix = customer_plan.get("customer_mix", {"large": 0.2, "medium": 0.5, "small": 0.3})

            # 매출 계산
            revenue = self._calculate_revenue(customers, mix, pricing, multipliers, year)

            # 비용 계산
            cost = self._calculate_costs(year, costs, revenue, multipliers)

            # 손익
            profit = revenue - cost
            cumulative_profit += profit

            if cumulative_profit > 0 and bep_year is None:
                bep_year = 2024 + year

            projections.append({
                "year": 2024 + year,
                "customers": customers,
                "revenue": round(revenue, 0),
                "cost": round(cost, 0),
                "profit": round(profit, 0),
                "cumulative_profit": round(cumulative_profit, 0),
                "margin": round(profit / revenue * 100, 1) if revenue > 0 else 0,
            })

        # 밸류에이션 (5년차 매출 기준 PSR 5배)
        year_5_revenue = projections[-1]["revenue"]
        valuation = year_5_revenue * 5

        # 유닛 이코노믹스
        avg_installation = (pricing["installation"]["large"] * 0.2 +
                           pricing["installation"]["medium"] * 0.5 +
                           pricing["installation"]["small"] * 0.3)
        avg_license = (pricing["license"]["large"] * 0.2 +
                      pricing["license"]["medium"] * 0.5 +
                      pricing["license"]["small"] * 0.3)

        ltv = avg_installation + avg_license * 5  # 5년 LTV
        cac = 3000  # 고객획득비용 추정 (3천만원)

        data = {
            "projections": projections,
            "bep_year": bep_year,
            "five_year_cumulative": round(cumulative_profit, 0),
            "valuation": round(valuation, 0),
            "unit_economics": {
                "avg_installation": avg_installation,
                "avg_annual_license": avg_license,
                "ltv": ltv,
                "cac": cac,
                "ltv_cac_ratio": round(ltv / cac, 1),
            },
            "key_metrics": {
                "year_5_revenue": year_5_revenue,
                "year_5_margin": projections[-1]["margin"],
                "cagr": round(((projections[-1]["revenue"] / projections[0]["revenue"]) ** 0.25 - 1) * 100, 1) if projections[0]["revenue"] > 0 else 0,
            }
        }

        summary = f"""
💰 재무 분석 결과 ({self.scenario} 시나리오)

■ 5년 재무 전망
"""
        summary += "  연도    | 고객 | 매출(만원)  | 비용(만원)  | 손익(만원)  | 마진\n"
        summary += "  --------|------|------------|------------|------------|------\n"
        for p in projections:
            summary += f"  {p['year']} | {p['customers']:3d}  | {p['revenue']:>10,.0f} | {p['cost']:>10,.0f} | {p['profit']:>10,.0f} | {p['margin']:>4.1f}%\n"

        summary += f"""
■ 핵심 지표
  - 손익분기점(BEP): {bep_year if bep_year else 'N/A'}년
  - 5년 누적 손익: {self.format_currency(cumulative_profit)}
  - 5년차 예상 밸류에이션: {self.format_currency(valuation)} (PSR 5x 기준)

■ 유닛 이코노믹스
  - LTV: {self.format_currency(ltv)}
  - CAC: {self.format_currency(cac)}
  - LTV/CAC: {data['unit_economics']['ltv_cac_ratio']}x
"""

        recommendations = [
            "초기 고객 확보에 마케팅 비용 집중 투자",
            "라이선스 매출 비중 확대로 반복 수익 안정화",
            "대형 고객 중심 영업으로 객단가 상승",
        ]

        warnings = []
        if bep_year is None:
            warnings.append("5년 내 손익분기점 도달 어려움. 비용 절감 또는 매출 확대 필요")
        if data["unit_economics"]["ltv_cac_ratio"] < 3:
            warnings.append(f"LTV/CAC 비율({data['unit_economics']['ltv_cac_ratio']}x)이 낮음. 최소 3x 이상 필요")

        return AgentResult(
            agent_name=self.name,
            status="success" if bep_year else "warning",
            timestamp=self.get_timestamp(),
            data=data,
            summary=summary,
            recommendations=recommendations,
            warnings=warnings,
        )

    def _calculate_revenue(self, customers: int, mix: dict, pricing: dict, multipliers: dict, year: int) -> float:
        """매출 계산 (churn_rate 반영)"""
        price_mult = multipliers.get("price_multiplier", 1.0)
        churn_rate = self.config.get("customer_acquisition", {}).get("churn_rate", 5) / 100

        # 이전 년도 고객 수 계산
        customer_plan = self.config.get("customer_acquisition", {})
        prev_customers = 0
        if year > 1:
            prev_base = customer_plan.get(f"year_{year-1}", (year-1) * 2)
            prev_customers = int(prev_base * multipliers.get("customer_multiplier", 1.0))

        # 신규 고객 (첫해는 전체, 이후는 증가분)
        new_customers = customers if year == 1 else max(0, customers - prev_customers)

        # 기존 고객 (이탈률 적용)
        existing_customers = 0
        if year > 1:
            existing_customers = int(prev_customers * (1 - churn_rate))

        # 실제 활성 고객 수 (신규 + 기존 유지)
        active_customers = new_customers + existing_customers

        # 도입비 (신규 고객만)
        installation_revenue = 0
        for size, ratio in mix.items():
            installation_revenue += new_customers * ratio * pricing["installation"].get(size, 30000) * price_mult

        # 라이선스 (활성 고객)
        license_revenue = 0
        for size, ratio in mix.items():
            license_revenue += active_customers * ratio * pricing["license"].get(size, 3000) * price_mult

        # 유지보수 (2년차부터, 기존 고객)
        maintenance_revenue = 0
        if year > 1:
            for size, ratio in mix.items():
                maintenance_revenue += existing_customers * ratio * pricing["installation"].get(size, 30000) * pricing.get("maintenance_rate", 15) / 100

        return installation_revenue + license_revenue + maintenance_revenue

    def _calculate_costs(self, year: int, costs: dict, revenue: float, multipliers: dict) -> float:
        """비용 계산"""
        cost_mult = multipliers.get("cost_multiplier", 1.0)

        # 인건비 (year_0, year_1, year_2, year_3 기준으로 매핑)
        team_config = self.config.get("team", {})
        # year 1 -> year_1, year 2 -> year_2, year 3+ -> year_3
        if year <= 3:
            team_key = f"year_{year}"
        else:
            team_key = "year_3"
        team = team_config.get(team_key, team_config.get("year_1", []))

        salaries = costs.get("salaries", {})
        benefits_rate = costs.get("benefits_rate", 20) / 100

        personnel_cost = 0
        for member in team:
            salary = salaries.get(member.get("salary_key", "ai_engineer_junior"), 4500)
            count = member.get("count", 1)
            personnel_cost += salary * count * (1 + benefits_rate)

        # 고정비
        fixed = costs.get("fixed_monthly", {})
        fixed_cost = sum(fixed.values()) * 12

        # R&D (매출 비례)
        rnd_cost = revenue * costs.get("rnd_rate", 20) / 100

        # 영업/마케팅 (매출 비례)
        sales_cost = revenue * costs.get("sales_marketing_rate", 10) / 100

        return (personnel_cost + fixed_cost + rnd_cost + sales_cost) * cost_mult


class FundingAgent(BaseAgent):
    """펀딩 전략 에이전트"""

    def analyze(self) -> AgentResult:
        funding_config = self.config.get("funding", {})
        multipliers = self.get_scenario_multipliers()
        prob_mult = multipliers.get("funding_probability_multiplier", 1.0)

        # 정부지원사업 분석
        gov_programs = funding_config.get("government", [])
        gov_analysis = []
        total_gov_expected = 0

        for prog in gov_programs:
            adjusted_prob = min(prog.get("probability", 0.5) * prob_mult, 1.0)
            expected_value = prog.get("amount", 0) * adjusted_prob
            total_gov_expected += expected_value

            gov_analysis.append({
                "name": prog.get("name"),
                "amount": prog.get("amount"),
                "probability": round(adjusted_prob * 100, 0),
                "expected_value": round(expected_value, 0),
                "timing_month": prog.get("timing_month"),
                "requires_vc": prog.get("requires_vc", False),
            })

        # 투자 유치 분석
        investments = funding_config.get("investment", [])
        inv_analysis = []
        total_inv_expected = 0

        for inv in investments:
            adjusted_prob = min(inv.get("probability", 0.3) * prob_mult, 1.0)
            expected_value = inv.get("target_amount", 0) * adjusted_prob
            total_inv_expected += expected_value

            dilution = inv.get("target_amount", 0) / (inv.get("valuation_pre", 100000) + inv.get("target_amount", 0)) * 100

            inv_analysis.append({
                "round": inv.get("round"),
                "target_amount": inv.get("target_amount"),
                "valuation_pre": inv.get("valuation_pre"),
                "dilution": round(dilution, 1),
                "probability": round(adjusted_prob * 100, 0),
                "expected_value": round(expected_value, 0),
                "timing_month": inv.get("timing_month"),
            })

        # 희석 모델 (전체 라운드 진행 시)
        founder_stake = 100
        for inv in inv_analysis:
            founder_stake *= (1 - inv["dilution"] / 100)

        # 펀딩 로드맵
        funding_timeline = sorted(
            [{"type": "정부", **g} for g in gov_analysis] +
            [{"type": "투자", **i} for i in inv_analysis],
            key=lambda x: x.get("timing_month", 0)
        )

        data = {
            "government_programs": gov_analysis,
            "investment_rounds": inv_analysis,
            "total_government_expected": round(total_gov_expected, 0),
            "total_investment_expected": round(total_inv_expected, 0),
            "total_funding_expected": round(total_gov_expected + total_inv_expected, 0),
            "founder_stake_after_all_rounds": round(founder_stake, 1),
            "funding_timeline": funding_timeline,
        }

        summary = f"""
💵 펀딩 분석 결과 ({self.scenario} 시나리오)

■ 정부지원사업
"""
        for g in gov_analysis:
            summary += f"  - {g['name']}: {self.format_currency(g['amount'])} (확률 {g['probability']}%, 기대값 {self.format_currency(g['expected_value'])})\n"
        summary += f"  → 정부지원 기대값 합계: {self.format_currency(total_gov_expected)}\n"

        summary += f"""
■ 투자 유치
"""
        for i in inv_analysis:
            summary += f"  - {i['round']}: {self.format_currency(i['target_amount'])} @ {self.format_currency(i['valuation_pre'])} (희석 {i['dilution']}%)\n"
        summary += f"  → 투자 기대값 합계: {self.format_currency(total_inv_expected)}\n"

        summary += f"""
■ 총 펀딩 기대값: {self.format_currency(data['total_funding_expected'])}
■ 전체 라운드 후 창업자 지분: {data['founder_stake_after_all_rounds']}%
"""

        recommendations = [
            "예비창업패키지 1순위 지원 (높은 확률, 빠른 지원금)",
            "시드 투자와 TIPS 동시 추진으로 시너지 창출",
            "Series A 전 매출 실적 확보로 밸류에이션 극대화",
            "창업자 지분 50% 이상 유지 권장",
        ]

        warnings = []
        if data["founder_stake_after_all_rounds"] < 50:
            warnings.append(f"전체 라운드 후 창업자 지분이 {data['founder_stake_after_all_rounds']}%로 낮아짐")

        return AgentResult(
            agent_name=self.name,
            status="success",
            timestamp=self.get_timestamp(),
            data=data,
            summary=summary,
            recommendations=recommendations,
            warnings=warnings,
        )


class HRAgent(BaseAgent):
    """팀/채용 에이전트"""

    def analyze(self) -> AgentResult:
        team_config = self.config.get("team", {})
        salaries = self.config.get("costs", {}).get("salaries", {})
        benefits_rate = self.config.get("costs", {}).get("benefits_rate", 20) / 100

        # 연도별 팀 구성 분석
        team_by_year = {}
        for year in [0, 1, 2, 3]:
            year_key = f"year_{year}"
            team = team_config.get(year_key, [])

            total_cost = 0
            members = []
            for member in team:
                salary = salaries.get(member.get("salary_key", "ai_engineer_junior"), 4500)
                count = member.get("count", 1)
                total_with_benefits = salary * (1 + benefits_rate) * count
                total_cost += total_with_benefits

                members.append({
                    "role": member.get("role"),
                    "count": count,
                    "salary_per_person": salary,
                    "total_cost": round(total_with_benefits, 0),
                })

            team_by_year[year] = {
                "headcount": sum(m.get("count", 1) for m in team),
                "members": members,
                "total_annual_cost": round(total_cost, 0),
                "monthly_burn": round(total_cost / 12, 0),
            }

        # 채용 로드맵
        hiring_plan = []
        prev_headcount = 0
        for year in [0, 1, 2, 3]:
            current_headcount = team_by_year[year]["headcount"]
            if current_headcount > prev_headcount:
                hiring_plan.append({
                    "year": year,
                    "new_hires": current_headcount - prev_headcount,
                    "priority_roles": self._get_priority_roles(year),
                })
            prev_headcount = current_headcount

        # 역할별 급여 벤치마크
        salary_benchmark = {
            role: {
                "our_offer": salary,
                "market_average": int(salary * 1.1),  # 시장 대비 약간 낮게 가정
                "competitiveness": "보통" if salary < int(salary * 1.1) else "경쟁력 있음"
            }
            for role, salary in salaries.items()
        }

        data = {
            "team_by_year": team_by_year,
            "hiring_plan": hiring_plan,
            "salary_benchmark": salary_benchmark,
            "total_5_year_personnel_cost": sum(
                team_by_year.get(min(y, 3), team_by_year.get(3, {})).get("total_annual_cost", 0)
                for y in range(5)
            ),
            "key_positions": {
                "must_have": ["CEO/사업개발", "CTO/AI개발", "AI 엔지니어"],
                "nice_to_have": ["영업 매니저", "운영/CS"],
                "future": ["해외사업", "마케팅"],
            }
        }

        summary = f"""
👥 팀/인력 분석 결과 ({self.scenario} 시나리오)

■ 팀 구성 계획
"""
        for year, info in team_by_year.items():
            summary += f"\n  [{year}년차] 총 {info['headcount']}명, 인건비 {self.format_currency(info['total_annual_cost'])}/년\n"
            for m in info["members"]:
                summary += f"    - {m['role']}: {m['count']}명 × {self.format_currency(m['salary_per_person'])}\n"

        summary += f"""
■ 채용 우선순위
"""
        for hp in hiring_plan:
            summary += f"  {hp['year']}년차: {hp['new_hires']}명 채용 - {', '.join(hp['priority_roles'])}\n"

        summary += f"""
■ 5년 총 인건비: {self.format_currency(data['total_5_year_personnel_cost'])}
"""

        recommendations = [
            "초기 3명은 풀타임 공동창업자로 구성 권장",
            "AI 엔지니어는 KAIST 석박사 채용으로 기술력 확보",
            "스톡옵션 15-20% 풀 확보하여 핵심 인력 유치",
            "초기엔 인턴/파트타임 활용으로 비용 절감",
        ]

        return AgentResult(
            agent_name=self.name,
            status="success",
            timestamp=self.get_timestamp(),
            data=data,
            summary=summary,
            recommendations=recommendations,
        )

    def _get_priority_roles(self, year: int) -> List[str]:
        if year == 0:
            return ["CEO", "CTO", "AI 엔지니어"]
        elif year == 1:
            return ["AI 엔지니어 (주니어)", "영업/BD"]
        elif year == 2:
            return ["AI 엔지니어 (시니어) 추가", "운영/CS"]
        else:
            return ["AI 엔지니어 추가", "영업 매니저", "사업개발"]


class RiskAgent(BaseAgent):
    """리스크 분석 에이전트"""

    def analyze(self) -> AgentResult:
        risks = self.config.get("risks", [])
        kill_criteria = self.config.get("simulation", {}).get("kill_criteria", {})

        # 5년 예상 매출 (기본 시나리오 기준, 약 10억원/년 = 100000만원/년)
        estimated_annual_revenue = 100000  # 만원

        # 리스크 매트릭스 분석
        risk_analysis = []
        total_expected_cost = 0

        for risk in risks:
            prob = risk.get("probability", 0.3)
            impact_cost = risk.get("impact_cost", 0)

            # 매출 감소 영향을 비용으로 환산
            revenue_reduction = risk.get("impact_revenue_reduction", 0)
            revenue_impact = revenue_reduction * estimated_annual_revenue * 5  # 5년 영향

            # 가격 인하 영향
            price_reduction = risk.get("impact_price_reduction", 0)
            price_impact = price_reduction * estimated_annual_revenue * 5  # 5년 영향

            # 총 예상 비용
            total_impact = impact_cost + revenue_impact + price_impact
            expected_cost = prob * total_impact
            total_expected_cost += expected_cost

            risk_score = self._calculate_risk_score(prob, risk)

            risk_analysis.append({
                "id": risk.get("id"),
                "name": risk.get("name"),
                "category": risk.get("category"),
                "probability": prob,
                "probability_level": self._prob_level(prob),
                "impact_cost": impact_cost,
                "impact_delay_months": risk.get("impact_delay_months", 0),
                "expected_cost": round(expected_cost, 0),
                "risk_score": risk_score,
                "risk_level": self._risk_level(risk_score),
                "mitigation": self._get_mitigation(risk.get("id")),
            })

        # 리스크 우선순위 정렬
        risk_analysis.sort(key=lambda x: x["risk_score"], reverse=True)

        # Kill Criteria
        kill_conditions = {
            "max_consecutive_loss_months": kill_criteria.get("max_consecutive_loss_months", 24),
            "max_cumulative_loss": kill_criteria.get("max_cumulative_loss", 100000),
            "min_cash_balance": kill_criteria.get("min_cash_balance", 5000),
        }

        data = {
            "risks": risk_analysis,
            "total_expected_risk_cost": round(total_expected_cost, 0),
            "high_risks": [r for r in risk_analysis if r["risk_level"] == "높음"],
            "medium_risks": [r for r in risk_analysis if r["risk_level"] == "중간"],
            "low_risks": [r for r in risk_analysis if r["risk_level"] == "낮음"],
            "kill_criteria": kill_conditions,
            "risk_summary": {
                "total_risks": len(risks),
                "high_count": len([r for r in risk_analysis if r["risk_level"] == "높음"]),
                "medium_count": len([r for r in risk_analysis if r["risk_level"] == "중간"]),
                "low_count": len([r for r in risk_analysis if r["risk_level"] == "낮음"]),
            }
        }

        summary = f"""
⚠️ 리스크 분석 결과 ({self.scenario} 시나리오)

■ 리스크 매트릭스
"""
        summary += "  리스크            | 확률  | 영향(비용) | 리스크 수준\n"
        summary += "  ------------------|-------|-----------|------------\n"
        for r in risk_analysis:
            summary += f"  {r['name']:<16} | {r['probability']*100:>4.0f}% | {r['impact_cost']:>9,.0f} | {r['risk_level']}\n"

        summary += f"""
■ 리스크 요약
  - 총 리스크: {data['risk_summary']['total_risks']}개
  - 높음: {data['risk_summary']['high_count']}개 / 중간: {data['risk_summary']['medium_count']}개 / 낮음: {data['risk_summary']['low_count']}개
  - 예상 리스크 비용: {self.format_currency(total_expected_cost)}

■ Kill Criteria (사업 중단 조건)
  - 연속 적자: {kill_conditions['max_consecutive_loss_months']}개월
  - 누적 손실: {self.format_currency(kill_conditions['max_cumulative_loss'])}
  - 최소 현금: {self.format_currency(kill_conditions['min_cash_balance'])}
"""

        recommendations = [
            "기술 개발 지연 대비 버퍼 기간 확보 (1-2개월)",
            "고객 확보 리스크 완화를 위한 파일럿 무료 제공",
            "핵심 인력 이탈 방지를 위한 스톡옵션 + 기술 문서화",
            "6개월 이상 런웨이 유지하며 펀딩 진행",
        ]

        warnings = []
        if data["risk_summary"]["high_count"] >= 2:
            warnings.append(f"높은 리스크가 {data['risk_summary']['high_count']}개 있음. 우선 완화 필요")

        return AgentResult(
            agent_name=self.name,
            status="warning" if data["risk_summary"]["high_count"] >= 2 else "success",
            timestamp=self.get_timestamp(),
            data=data,
            summary=summary,
            recommendations=recommendations,
            warnings=warnings,
        )

    def _calculate_risk_score(self, prob: float, risk: dict) -> float:
        impact = risk.get("impact_cost", 0) / 10000  # 만원 → 억원 스케일
        impact += risk.get("impact_delay_months", 0) * 0.5  # 지연 1개월 = 0.5점
        impact += risk.get("impact_revenue_reduction", 0) * 10  # 매출 감소 10% = 1점
        return round(prob * impact, 2)

    def _prob_level(self, prob: float) -> str:
        if prob >= 0.5:
            return "높음"
        elif prob >= 0.2:
            return "중간"
        return "낮음"

    def _risk_level(self, score: float) -> str:
        if score >= 3:
            return "높음"
        elif score >= 1:
            return "중간"
        return "낮음"

    def _get_mitigation(self, risk_id: str) -> str:
        mitigations = {
            "tech_delay": "MVP 우선 개발, 애자일 방법론 적용",
            "customer_failure": "파일럿 무료 제공, 레퍼런스 구축",
            "competitor_entry": "특허 확보, 빠른 시장 선점",
            "key_person_leave": "스톡옵션, 기술 문서화, 지식 공유",
            "funding_failure": "다단계 펀딩, 정부지원 병행",
            "policy_change": "다양한 수익원 확보, 정책 모니터링",
        }
        return mitigations.get(risk_id, "완화 전략 수립 필요")


class PolicyAgent(BaseAgent):
    """정책 분석 에이전트"""

    def analyze(self) -> AgentResult:
        policy = self.data.get("policy", {})

        # 탄소중립 정책 분석
        carbon_policy = policy.get("carbon_neutrality", {})

        # 지원 프로그램 분석
        support_programs = policy.get("support_programs", {})

        # 인증 분석
        certifications = policy.get("certifications", {})
        env_certs = certifications.get("environmental", [])
        tech_certs = certifications.get("technology", [])

        # 인센티브 타임라인
        incentive_timeline = policy.get("incentive_timeline", {})

        # 공공조달 정책
        procurement = policy.get("public_procurement", {})

        data = {
            "carbon_neutrality": carbon_policy,
            "support_programs": support_programs,
            "certifications": {
                "environmental": env_certs,
                "technology": tech_certs,
                "priority": ["환경신기술 인증 (NET)", "녹색기술 인증"],
            },
            "incentive_timeline": incentive_timeline,
            "public_procurement": procurement,
            "key_opportunities": [
                "폐기물 부문 46.8% 감축 목표 → 슬러지 에너지 효율화 수요",
                "녹색기술 인증 시 금융우대 + 공공조달 가점",
                "환경신기술 인증 시 공공기관 우선 구매",
            ],
        }

        summary = f"""
📜 정책 분석 결과 ({self.scenario} 시나리오)

■ 탄소중립 정책
  - 2050 목표: 탄소중립 달성
  - 2030 NDC: 2018년 대비 40% 감축
  - 폐기물 부문: 46.8% 감축 목표 → 우리 솔루션에 직접적 기회

■ 핵심 인증 전략
"""
        for cert in env_certs[:2]:
            summary += f"  - {cert['name']}: {', '.join(cert.get('benefits', []))}\n"

        summary += f"""
■ 주요 지원 프로그램
"""
        for prog in support_programs.get("technology_development", [])[:2]:
            summary += f"  - {prog['name']}: 최대 {prog['max_per_project_billion']}억원, 지원율 {prog['support_rate']*100:.0f}%\n"

        summary += f"""
■ 인센티브 타임라인
"""
        for year, actions in incentive_timeline.items():
            summary += f"  {year}: {', '.join(actions)}\n"

        recommendations = [
            "2025년 환경신기술 인증 신청 준비",
            "녹색기술 인증으로 금융우대 및 조달 가점 확보",
            "환경기술개발사업 R&D 과제 참여",
            "혁신제품 지정으로 수의계약 가능성 확보",
        ]

        return AgentResult(
            agent_name=self.name,
            status="success",
            timestamp=self.get_timestamp(),
            data=data,
            summary=summary,
            recommendations=recommendations,
        )


class ExecutionAgent(BaseAgent):
    """실행 관리 에이전트"""

    def analyze(self) -> AgentResult:
        tech_milestones = self.config.get("technology", {}).get("milestones", [])

        # 마일스톤 생성
        milestones = []
        current_month = 0

        for ms in tech_milestones:
            duration = ms.get("duration_months", 6)
            milestones.append({
                "name": ms.get("name"),
                "start_month": current_month,
                "end_month": current_month + duration,
                "status": "pending",
                "deliverables": self._get_deliverables(ms.get("name")),
                "success_criteria": self._get_success_criteria(ms.get("name")),
            })
            current_month += duration

        # 분기별 스프린트
        sprints = []
        for q in range(1, 9):  # 8분기 (2년)
            sprint = {
                "quarter": q,
                "theme": self._get_sprint_theme(q),
                "goals": self._get_sprint_goals(q),
                "key_metrics": self._get_sprint_metrics(q),
            }
            sprints.append(sprint)

        # 즉시 실행 액션 아이템
        action_items = [
            {"priority": 1, "task": "KAIST 실험실 파트너십 확정", "owner": "CEO", "deadline": "1주"},
            {"priority": 2, "task": "예비창업패키지 지원서 작성", "owner": "CEO", "deadline": "2주"},
            {"priority": 3, "task": "MVP 기능 정의 및 설계", "owner": "CTO", "deadline": "2주"},
            {"priority": 4, "task": "파일럿 후보 시설 3개소 접촉", "owner": "CEO", "deadline": "4주"},
            {"priority": 5, "task": "특허 선행 조사", "owner": "CTO", "deadline": "4주"},
        ]

        data = {
            "milestones": milestones,
            "sprints": sprints[:4],  # 첫 4분기
            "action_items": action_items,
            "timeline_summary": {
                "total_months": current_month,
                "phases": len(milestones),
                "current_phase": milestones[0]["name"] if milestones else "시작 전",
            }
        }

        summary = f"""
📋 실행 계획 ({self.scenario} 시나리오)

■ 마일스톤
"""
        for ms in milestones:
            summary += f"  [{ms['start_month']+1}~{ms['end_month']}개월] {ms['name']}\n"
            for d in ms["deliverables"][:2]:
                summary += f"    - {d}\n"

        summary += f"""
■ 1년차 분기별 목표
"""
        for sprint in sprints[:4]:
            summary += f"  Q{sprint['quarter']}: {sprint['theme']} - {sprint['goals'][0]}\n"

        summary += f"""
■ 즉시 실행 액션 아이템 (TOP 5)
"""
        for item in action_items:
            summary += f"  {item['priority']}. [{item['deadline']}] {item['task']} (@{item['owner']})\n"

        recommendations = [
            "주간 스프린트 회의로 진행 상황 점검",
            "월간 마일스톤 리뷰 + 계획 조정",
            "분기별 전략 검토 및 피벗 여부 결정",
            "핵심 지표(KPI) 대시보드 구축",
        ]

        return AgentResult(
            agent_name=self.name,
            status="success",
            timestamp=self.get_timestamp(),
            data=data,
            summary=summary,
            recommendations=recommendations,
        )

    def _get_deliverables(self, phase: str) -> List[str]:
        deliverables = {
            "MVP 개발": ["핵심 AI 알고리즘", "프로토타입 대시보드", "시뮬레이션 환경", "기술 문서"],
            "파일럿 실증": ["현장 설치 완료", "3개월 운영 데이터", "성능 검증 보고서", "고객 피드백"],
            "상용화 개발": ["정식 제품 v1.0", "사용자 매뉴얼", "설치 가이드", "교육 프로그램"],
            "대규모 실증": ["5개 이상 사이트", "안정성 검증", "스케일링 테스트", "SLA 정의"],
        }
        return deliverables.get(phase, ["상세 계획 필요"])

    def _get_success_criteria(self, phase: str) -> List[str]:
        criteria = {
            "MVP 개발": ["알고리즘 정확도 80% 이상", "시뮬레이션 에너지 절감 25%"],
            "파일럿 실증": ["실제 에너지 절감 20% 이상", "시스템 가동률 90%"],
            "상용화 개발": ["3개 이상 유료 고객", "고객 만족도 4/5"],
            "대규모 실증": ["에너지 절감 30%", "99% 가동률"],
        }
        return criteria.get(phase, ["기준 정의 필요"])

    def _get_sprint_theme(self, quarter: int) -> str:
        themes = {
            1: "기술 기반 구축",
            2: "MVP 완성",
            3: "파일럿 준비",
            4: "첫 고객 확보",
            5: "제품 고도화",
            6: "시장 확대",
            7: "수익성 개선",
            8: "스케일업 준비",
        }
        return themes.get(quarter, "성장")

    def _get_sprint_goals(self, quarter: int) -> List[str]:
        goals = {
            1: ["팀 구성 완료", "개발 환경 세팅", "예비창업패키지 지원"],
            2: ["MVP 개발 완료", "파일럿 사이트 확보", "시드 투자 IR"],
            3: ["파일럿 설치", "데이터 수집 시작", "TIPS 지원"],
            4: ["파일럿 성과 검증", "첫 유료 고객 계약", "시드 투자 마감"],
            5: ["제품 v1.0 출시", "2-3개 추가 고객", "운영 체계 구축"],
            6: ["5개 고객 달성", "Pre-A 투자 시작", "해외 시장 조사"],
            7: ["10개 고객 목표", "수익성 개선", "팀 확장"],
            8: ["Series A 준비", "해외 진출 계획", "제품 로드맵 v2"],
        }
        return goals.get(quarter, ["목표 설정 필요"])

    def _get_sprint_metrics(self, quarter: int) -> List[str]:
        metrics = {
            1: ["팀원 수", "개발 진척률", "펀딩 지원 수"],
            2: ["MVP 완성도", "파일럿 MOU 수", "IR 미팅 수"],
            3: ["설치 완료율", "데이터 수집량", "투자 관심 수"],
            4: ["에너지 절감률", "고객 계약 수", "투자 유치액"],
            5: ["제품 완성도", "고객 수", "월 반복 매출"],
            6: ["고객 수", "투자 진행률", "해외 접촉 수"],
            7: ["고객 수", "영업이익률", "인원 수"],
            8: ["투자 유치액", "해외 고객 수", "매출 성장률"],
        }
        return metrics.get(quarter, ["지표 설정 필요"])


# 에이전트 팩토리
def get_agent(agent_type: str) -> BaseAgent:
    """에이전트 타입으로 에이전트 인스턴스 반환"""
    agents = {
        "market": MarketAgent,
        "tech": TechAgent,
        "finance": FinanceAgent,
        "funding": FundingAgent,
        "hr": HRAgent,
        "risk": RiskAgent,
        "policy": PolicyAgent,
        "execution": ExecutionAgent,
    }

    agent_class = agents.get(agent_type.lower())
    if agent_class is None:
        raise ValueError(f"알 수 없는 에이전트 타입: {agent_type}. 가능한 값: {list(agents.keys())}")

    return agent_class()


def run_all_agents(scenario: str = "base") -> Dict[str, AgentResult]:
    """모든 에이전트 순차 실행"""
    agent_types = ["market", "tech", "finance", "funding", "hr", "risk", "policy", "execution"]
    results = {}

    for agent_type in agent_types:
        agent = get_agent(agent_type)
        result = agent.run(scenario)
        results[agent_type] = result
        print(f"✅ {agent_type.upper()} 에이전트 완료")

    return results
