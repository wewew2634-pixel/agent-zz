# =============================================================================
# Control Resolver
# =============================================================================

from datetime import datetime
from strawberry.types import Info


async def get_control_settings(info: Info):
    """현재 제어 설정"""
    from ..schema import ControlSettings, ControlMode

    return ControlSettings(
        mode=ControlMode.AUTO,
        temperature=85.0,
        airflow=75.0,
        humidity=40.0,
        energy_saving_mode=False,
        auto_optimize=True,
        last_updated=datetime.now(),
        updated_by="system"
    )


async def get_ai_recommendation(info: Info):
    """AI 권장 설정"""
    from ..schema import AIRecommendation

    return AIRecommendation(
        temperature=82.0,
        airflow=78.0,
        humidity=35.0,
        expected_energy_savings=15.2,
        confidence=0.92,
        reasoning="현재 수분함량(35.2%)과 목표(25%)를 고려할 때, 온도를 82°C로 낮추고 "
                  "풍량을 78%로 높이면 에너지 효율이 15.2% 개선될 것으로 예측됩니다. "
                  "이는 최근 7일간의 운영 데이터 분석 결과입니다."
    )


async def update_control_settings(info: Info, settings):
    """제어 설정 변경"""
    from ..schema import ControlSettings, ControlMode

    # 현재 설정 가져오기
    current = await get_control_settings(info)

    # 업데이트
    return ControlSettings(
        mode=settings.mode if settings.mode else current.mode,
        temperature=settings.temperature if settings.temperature else current.temperature,
        airflow=settings.airflow if settings.airflow else current.airflow,
        humidity=settings.humidity if settings.humidity else current.humidity,
        energy_saving_mode=settings.energy_saving_mode if settings.energy_saving_mode is not None else current.energy_saving_mode,
        auto_optimize=settings.auto_optimize if settings.auto_optimize is not None else current.auto_optimize,
        last_updated=datetime.now(),
        updated_by="user"  # 실제로는 인증된 사용자 정보
    )


async def apply_ai_recommendation(info: Info):
    """AI 권장 설정 적용"""
    from ..schema import ControlSettings, ControlMode

    recommendation = await get_ai_recommendation(info)

    return ControlSettings(
        mode=ControlMode.SEMI_AUTO,
        temperature=recommendation.temperature,
        airflow=recommendation.airflow,
        humidity=recommendation.humidity,
        energy_saving_mode=True,
        auto_optimize=True,
        last_updated=datetime.now(),
        updated_by="ai_recommendation"
    )


async def emergency_stop(info: Info, reason: str):
    """비상 정지"""
    # 실제로는 PLC 통신 등
    print(f"[EMERGENCY STOP] Reason: {reason}")
    return True


async def run_optimization(info: Info, target_metric: str):
    """최적화 실행"""
    from ..schema import AIRecommendation

    # 최적화 로직 실행 (시뮬레이션)
    if target_metric == "energy":
        return AIRecommendation(
            temperature=80.0,
            airflow=82.0,
            humidity=32.0,
            expected_energy_savings=18.5,
            confidence=0.88,
            reasoning="에너지 최적화 모드: 온도를 낮추고 풍량을 높여 열효율을 극대화합니다."
        )
    elif target_metric == "time":
        return AIRecommendation(
            temperature=95.0,
            airflow=90.0,
            humidity=28.0,
            expected_energy_savings=-5.0,  # 에너지 증가
            confidence=0.91,
            reasoning="시간 최적화 모드: 고온 고풍량으로 건조 시간을 단축합니다."
        )
    else:
        return await get_ai_recommendation(info)
