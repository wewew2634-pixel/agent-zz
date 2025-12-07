# =============================================================================
# Report Resolver
# =============================================================================

from datetime import datetime, timedelta
from typing import Optional
from strawberry.types import Info


# 메모리 저장소 (실제로는 DB)
report_store = {}


async def get_reports(info: Info, report_type=None, limit: int = 10):
    """리포트 목록"""
    from ..schema import Report, ReportType

    # 샘플 데이터
    reports = [
        Report(
            id="report-001",
            type=ReportType.DAILY,
            title="일일 운영 리포트 (2024-01-15)",
            summary="오늘 총 8개 배치 처리, 에너지 효율 12% 개선",
            content="# 일일 운영 리포트\n\n## 요약\n- 처리량: 8배치\n- 에너지 절감: 12%",
            generated_at=datetime.now() - timedelta(hours=6),
            format="markdown"
        ),
        Report(
            id="report-002",
            type=ReportType.WEEKLY,
            title="주간 성과 리포트 (2024-01-08 ~ 2024-01-14)",
            summary="주간 목표 달성률 94%, 이상 발생 2건",
            content="# 주간 성과 리포트\n\n## 요약\n- 목표 달성률: 94%\n- 이상 발생: 2건",
            generated_at=datetime.now() - timedelta(days=1),
            format="markdown"
        ),
        Report(
            id="report-003",
            type=ReportType.ANOMALY,
            title="이상 감지 리포트 - 압력 상승",
            summary="송풍기 압력 이상 감지, 필터 점검 권장",
            content="# 이상 감지 리포트\n\n## 이상 개요\n- 유형: 압력 상승\n- 심각도: 중간",
            generated_at=datetime.now() - timedelta(hours=2),
            format="markdown"
        ),
    ]

    if report_type:
        reports = [r for r in reports if r.type == report_type]

    return reports[:limit]


async def get_report(info: Info, report_id: str):
    """리포트 상세"""
    reports = await get_reports(info, limit=100)
    for report in reports:
        if report.id == report_id:
            return report
    return None


async def generate_report(info: Info, input):
    """리포트 생성"""
    from ..schema import Report

    # LLM 리포트 생성 호출 (시뮬레이션)
    report_id = f"report-{datetime.now().strftime('%Y%m%d%H%M%S')}"

    report = Report(
        id=report_id,
        type=input.type,
        title=f"{input.type.value.capitalize()} 리포트 ({datetime.now().strftime('%Y-%m-%d')})",
        summary="AI가 생성한 리포트 요약입니다.",
        content=f"""# {input.type.value.capitalize()} 리포트

## 생성 시각
{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

## 요약
이 리포트는 AI에 의해 자동 생성되었습니다.

## 상세 내용
{input.custom_query if input.custom_query else '자동 분석 결과가 여기에 표시됩니다.'}
""",
        generated_at=datetime.now(),
        format="markdown"
    )

    report_store[report_id] = report
    return report
