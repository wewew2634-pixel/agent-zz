"""
KAIST AI 슬러지 건조 최적화 플랫폼 - 상수 정의
"""

from enum import Enum
from dataclasses import dataclass
from typing import Dict, List

# 단위 변환
WON_TO_MANWON = 10000  # 원 → 만원
MANWON_TO_BILLION = 10000  # 만원 → 억원


class FacilitySize(Enum):
    """시설 규모"""
    LARGE = "large"      # 10만톤/일 이상
    MEDIUM = "medium"    # 1만~10만톤/일
    SMALL = "small"      # 1만톤/일 미만


class ScenarioType(Enum):
    """시나리오 유형"""
    BASE = "base"
    OPTIMISTIC = "optimistic"
    PESSIMISTIC = "pessimistic"
    STRESS = "stress"
    BEST_CASE = "best_case"


class AgentType(Enum):
    """에이전트 유형"""
    MARKET = "market"
    TECH = "tech"
    FINANCE = "finance"
    FUNDING = "funding"
    HR = "hr"
    RISK = "risk"
    POLICY = "policy"
    EXECUTION = "execution"


class RiskCategory(Enum):
    """리스크 카테고리"""
    TECHNOLOGY = "기술"
    MARKET = "시장"
    COMPETITION = "경쟁"
    PERSONNEL = "인력"
    FINANCIAL = "재무"
    REGULATORY = "규제"


class FundingType(Enum):
    """펀딩 유형"""
    GOVERNMENT = "government"
    SEED = "seed"
    PRE_A = "pre_a"
    SERIES_A = "series_a"
    SERIES_B = "series_b"


class TRL(Enum):
    """Technology Readiness Level"""
    TRL1 = 1  # 기초 연구
    TRL2 = 2  # 응용 연구
    TRL3 = 3  # 개념 증명
    TRL4 = 4  # 실험실 검증
    TRL5 = 5  # 유사 환경 검증
    TRL6 = 6  # 파일럿 실증
    TRL7 = 7  # 시스템 시연
    TRL8 = 8  # 시스템 완성
    TRL9 = 9  # 상용화 완료


@dataclass
class FinancialMetrics:
    """재무 지표"""
    revenue: float = 0.0
    cost: float = 0.0
    profit: float = 0.0
    cumulative_profit: float = 0.0
    cash_balance: float = 0.0
    burn_rate: float = 0.0
    runway_months: float = 0.0


@dataclass
class MarketMetrics:
    """시장 지표"""
    tam: float = 0.0
    sam: float = 0.0
    som: float = 0.0
    market_share: float = 0.0
    customer_count: int = 0
    churn_rate: float = 0.0


@dataclass
class RiskMetrics:
    """리스크 지표"""
    risk_score: float = 0.0
    probability: float = 0.0
    impact: float = 0.0
    mitigation_cost: float = 0.0


# 정부지원사업 정보
GOVERNMENT_PROGRAMS: Dict[str, dict] = {
    "예비창업패키지": {
        "agency": "창업진흥원",
        "max_amount": 10000,  # 만원
        "duration_months": 10,
        "self_contribution": 0.1,
        "requirements": ["예비창업자", "혁신 아이디어"],
        "deadline": "2월, 7월",
        "competition_ratio": 5.0,  # 5:1
    },
    "초기창업패키지": {
        "agency": "창업진흥원",
        "max_amount": 10000,
        "duration_months": 12,
        "self_contribution": 0.1,
        "requirements": ["3년 이내 창업기업"],
        "deadline": "3월",
        "competition_ratio": 4.0,
    },
    "TIPS": {
        "agency": "중소벤처기업부",
        "max_amount": 50000,
        "duration_months": 24,
        "self_contribution": 0.0,
        "requirements": ["VC 투자 유치", "기술 혁신성"],
        "deadline": "상시",
        "competition_ratio": 10.0,
    },
    "창업도약패키지": {
        "agency": "창업진흥원",
        "max_amount": 30000,
        "duration_months": 12,
        "self_contribution": 0.2,
        "requirements": ["3년 이상 창업기업", "매출 실적"],
        "deadline": "4월",
        "competition_ratio": 3.0,
    },
    "창업성장기술개발": {
        "agency": "중소벤처기업부",
        "max_amount": 200000,  # 20억 (2년)
        "duration_months": 24,
        "self_contribution": 0.25,
        "requirements": ["7년 이내 창업기업", "R&D 역량"],
        "deadline": "1월, 7월",
        "competition_ratio": 8.0,
    },
}

# VC 투자 단계별 정보
INVESTMENT_STAGES: Dict[str, dict] = {
    "Seed": {
        "typical_amount_min": 10000,   # 1억
        "typical_amount_max": 50000,   # 5억
        "typical_valuation_min": 50000,   # 5억
        "typical_valuation_max": 200000,  # 20억
        "typical_dilution": 0.15,
        "typical_investors": ["엔젤", "시드 VC", "AC"],
    },
    "Pre-A": {
        "typical_amount_min": 50000,
        "typical_amount_max": 150000,
        "typical_valuation_min": 200000,
        "typical_valuation_max": 700000,
        "typical_dilution": 0.20,
        "typical_investors": ["시드 VC", "초기 VC"],
    },
    "Series A": {
        "typical_amount_min": 100000,
        "typical_amount_max": 500000,
        "typical_valuation_min": 500000,
        "typical_valuation_max": 2000000,
        "typical_dilution": 0.20,
        "typical_investors": ["초기 VC", "성장 VC"],
    },
    "Series B": {
        "typical_amount_min": 300000,
        "typical_amount_max": 1000000,
        "typical_valuation_min": 1500000,
        "typical_valuation_max": 5000000,
        "typical_dilution": 0.15,
        "typical_investors": ["성장 VC", "PE"],
    },
}

# 환경 산업 관련 정책 인센티브
POLICY_INCENTIVES: Dict[str, dict] = {
    "탄소중립 설비투자": {
        "benefit_type": "세액공제",
        "benefit_rate": 0.10,  # 10%
        "max_amount": None,
        "requirements": ["환경설비 인증"],
    },
    "녹색인증": {
        "benefit_type": "금융우대",
        "benefit_rate": 0.02,  # 금리 2%p 우대
        "requirements": ["녹색기술 인증"],
    },
    "환경신기술 인증": {
        "benefit_type": "공공조달 우대",
        "benefit_rate": 0.10,  # 가점 10%
        "requirements": ["기술 실증 완료"],
    },
    "RE100 지원": {
        "benefit_type": "보조금",
        "benefit_rate": 0.30,  # 설비비 30%
        "max_amount": 100000,  # 10억 한도
    },
}

# 슬러지 건조 기술 스펙
SLUDGE_DRYING_SPECS: dict = {
    "energy_consumption": {
        "conventional": 800,  # kWh/톤 (기존 방식)
        "ai_optimized": 560,  # kWh/톤 (AI 최적화 후)
        "reduction_rate": 0.30,  # 30% 절감
    },
    "drying_efficiency": {
        "conventional": 0.65,  # 65% 효율
        "ai_optimized": 0.85,  # 85% 효율
    },
    "carbon_emission": {
        "conventional": 0.5,  # tCO2/톤 슬러지
        "ai_optimized": 0.3,  # tCO2/톤 슬러지
        "reduction_rate": 0.40,  # 40% 감소
    },
    "processing_time": {
        "conventional": 24,  # 시간
        "ai_optimized": 18,  # 시간
    },
}

# 월별 현금흐름 기본값
DEFAULT_MONTHLY_BURN: int = 2000  # 만원 (2천만원/월)

# 손익분기점 계산용
DEFAULT_GROSS_MARGIN: float = 0.70  # 매출총이익률 70%

# 할인율 (WACC)
DEFAULT_DISCOUNT_RATE: float = 0.12  # 12%

# 프로젝트 기간
DEFAULT_PROJECTION_YEARS: int = 5
DEFAULT_PROJECTION_MONTHS: int = 60

# 시뮬레이션 설정
MONTE_CARLO_ITERATIONS: int = 1000
MONTE_CARLO_SEED: int = 42

# 출력 형식
CURRENCY_FORMAT: str = "{:,.0f}만원"
PERCENTAGE_FORMAT: str = "{:.1f}%"
