# =============================================================================
# LLM Integration - Natural Language Report Generator
# KAIST AI Sludge Drying Optimization Platform
# =============================================================================

import json
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Any

import httpx


# =============================================================================
# Enums & Constants
# =============================================================================

class ReportType(Enum):
    """리포트 유형"""
    DAILY = "daily"  # 일일 운영 리포트
    WEEKLY = "weekly"  # 주간 성과 리포트
    MONTHLY = "monthly"  # 월간 종합 리포트
    ANOMALY = "anomaly"  # 이상 감지 리포트
    OPTIMIZATION = "optimization"  # 최적화 결과 리포트
    MAINTENANCE = "maintenance"  # 유지보수 권장 리포트
    CUSTOM = "custom"  # 사용자 정의 리포트


class ReportFormat(Enum):
    """리포트 형식"""
    MARKDOWN = "markdown"
    HTML = "html"
    PDF = "pdf"
    JSON = "json"


class LLMProvider(Enum):
    """LLM 제공자"""
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    LOCAL = "local"  # Ollama, vLLM 등


# =============================================================================
# Data Classes
# =============================================================================

@dataclass
class OperationalData:
    """운영 데이터"""
    timestamp: datetime
    moisture_in: float
    moisture_out: float
    temperature: float
    airflow: float
    energy_consumption: float
    batch_id: str | None = None


@dataclass
class PerformanceMetrics:
    """성과 지표"""
    period_start: datetime
    period_end: datetime
    total_batches: int
    average_drying_time: float  # hours
    energy_efficiency: float  # kWh per kg water removed
    target_achievement_rate: float  # %
    anomaly_count: int
    downtime_hours: float


@dataclass
class ReportContext:
    """리포트 생성 컨텍스트"""
    report_type: ReportType
    start_date: datetime
    end_date: datetime
    operational_data: list[OperationalData]
    performance_metrics: PerformanceMetrics | None
    anomaly_events: list[dict] | None
    user_query: str | None = None


@dataclass
class GeneratedReport:
    """생성된 리포트"""
    id: str
    type: ReportType
    title: str
    summary: str
    content: str
    format: ReportFormat
    generated_at: datetime
    metadata: dict


# =============================================================================
# Prompt Templates
# =============================================================================

SYSTEM_PROMPT = """당신은 KAIST AI 슬러지 건조 최적화 시스템의 전문 리포트 생성 AI입니다.

## 역할
- 운영 데이터를 분석하여 인사이트를 도출합니다
- 전문적이면서도 이해하기 쉬운 한국어 리포트를 작성합니다
- 데이터 기반의 개선 권장사항을 제시합니다

## 리포트 작성 원칙
1. **정확성**: 모든 수치와 통계는 정확하게 기재
2. **명확성**: 전문 용어는 필요시 설명 추가
3. **실용성**: 실행 가능한 권장사항 제시
4. **시각화**: 가능한 경우 표와 차트 활용
5. **간결성**: 핵심 내용 중심으로 작성

## 도메인 지식
- 슬러지 건조: 하수처리장 슬러지를 열풍으로 건조하여 수분함량을 낮추는 공정
- 목표 수분함량: 일반적으로 25% 이하
- 주요 제어 변수: 건조 온도(60-120°C), 풍량(0-100%), 체류 시간
- 핵심 KPI: 에너지 효율(kWh/kg H2O), 처리량(톤/일), 목표 달성률
"""

DAILY_REPORT_PROMPT = """## 일일 운영 리포트 작성

### 입력 데이터
{data_summary}

### 작성 요청
다음 구조로 일일 운영 리포트를 작성해주세요:

1. **요약 (Executive Summary)**
   - 오늘의 핵심 성과 3줄 요약
   - 전일 대비 주요 변화

2. **운영 현황**
   - 처리량 및 효율 지표
   - 에너지 소비 분석
   - 목표 대비 달성률

3. **주요 이벤트**
   - 이상 감지 및 대응
   - 최적화 조치 결과

4. **권장 사항**
   - 단기 개선 조치 (24시간 내)
   - 모니터링 주의 항목

리포트를 마크다운 형식으로 작성해주세요.
"""

WEEKLY_REPORT_PROMPT = """## 주간 성과 리포트 작성

### 입력 데이터
{data_summary}

### 성과 지표
{performance_metrics}

### 작성 요청
다음 구조로 주간 성과 리포트를 작성해주세요:

1. **주간 요약**
   - 핵심 성과 지표 (KPI) 요약
   - 전주 대비 성과 비교
   - 주요 달성 사항

2. **상세 분석**
   - 일별 운영 트렌드 분석
   - 에너지 효율 추이
   - 품질 지표 분석

3. **이상 및 문제점**
   - 발생한 이상 이벤트 요약
   - 다운타임 분석
   - 근본 원인 분석

4. **AI 모델 성능**
   - 예측 정확도
   - 최적화 효과

5. **다음 주 계획**
   - 개선 목표
   - 예정된 유지보수
   - 주의 사항

리포트를 마크다운 형식으로 작성해주세요.
"""

ANOMALY_REPORT_PROMPT = """## 이상 감지 리포트 작성

### 이상 이벤트 정보
{anomaly_data}

### 관련 운영 데이터
{operational_context}

### 작성 요청
다음 구조로 이상 감지 리포트를 작성해주세요:

1. **이상 개요**
   - 감지 시각 및 유형
   - 심각도 수준
   - 영향 범위

2. **상세 분석**
   - 이상 징후 설명
   - 정상 범위 대비 편차
   - 관련 센서 데이터

3. **원인 분석**
   - 가능한 원인 (확률순)
   - 과거 유사 사례

4. **권장 조치**
   - 즉각 대응 조치
   - 후속 모니터링 항목
   - 예방 조치

5. **위험 평가**
   - 미조치 시 예상 결과
   - 추가 확산 가능성

리포트를 마크다운 형식으로 작성해주세요.
"""

OPTIMIZATION_REPORT_PROMPT = """## 최적화 결과 리포트 작성

### 최적화 정보
{optimization_data}

### 작성 요청
다음 구조로 최적화 결과 리포트를 작성해주세요:

1. **최적화 요약**
   - 실행 일시 및 대상
   - 핵심 개선 효과

2. **변경 사항**
   - 이전 설정값 vs 최적화 후 설정값
   - 변경 근거

3. **성과 분석**
   - 에너지 절감량 (kWh, %)
   - 처리 시간 단축
   - 비용 절감 효과

4. **안정성 평가**
   - 운영 안정성 영향
   - 품질 영향

5. **후속 권장사항**
   - 추가 최적화 기회
   - 모니터링 항목

리포트를 마크다운 형식으로 작성해주세요.
"""

CUSTOM_QUERY_PROMPT = """## 사용자 질의 응답

### 질문
{user_query}

### 관련 데이터
{data_summary}

### 작성 요청
사용자의 질문에 대해 데이터 기반으로 상세히 답변해주세요.
- 관련 수치와 통계를 포함
- 시각적 표현(표, 리스트) 활용
- 추가 분석이 필요한 경우 제안

응답을 마크다운 형식으로 작성해주세요.
"""


# =============================================================================
# LLM Clients
# =============================================================================

class LLMClient(ABC):
    """LLM 클라이언트 인터페이스"""

    @abstractmethod
    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 4096
    ) -> str:
        pass


class OpenAIClient(LLMClient):
    """OpenAI API 클라이언트"""

    def __init__(self, api_key: str | None = None, model: str = "gpt-4-turbo-preview"):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self.model = model
        self.base_url = "https://api.openai.com/v1"

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 4096
    ) -> str:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    "temperature": temperature,
                    "max_tokens": max_tokens
                },
                timeout=120.0
            )
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"]


class AnthropicClient(LLMClient):
    """Anthropic Claude API 클라이언트"""

    def __init__(self, api_key: str | None = None, model: str = "claude-3-sonnet-20240229"):
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY")
        self.model = model
        self.base_url = "https://api.anthropic.com/v1"

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 4096
    ) -> str:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.base_url}/messages",
                headers={
                    "x-api-key": self.api_key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json"
                },
                json={
                    "model": self.model,
                    "system": system_prompt,
                    "messages": [
                        {"role": "user", "content": user_prompt}
                    ],
                    "temperature": temperature,
                    "max_tokens": max_tokens
                },
                timeout=120.0
            )
            response.raise_for_status()
            data = response.json()
            return data["content"][0]["text"]


class LocalLLMClient(LLMClient):
    """로컬 LLM 클라이언트 (Ollama 호환)"""

    def __init__(self, base_url: str = "http://localhost:11434", model: str = "llama2"):
        self.base_url = base_url
        self.model = model

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 4096
    ) -> str:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.base_url}/api/generate",
                json={
                    "model": self.model,
                    "prompt": f"{system_prompt}\n\n{user_prompt}",
                    "stream": False,
                    "options": {
                        "temperature": temperature,
                        "num_predict": max_tokens
                    }
                },
                timeout=300.0
            )
            response.raise_for_status()
            data = response.json()
            return data["response"]


# =============================================================================
# Data Formatter
# =============================================================================

class DataFormatter:
    """데이터를 LLM 프롬프트용으로 포맷팅"""

    @staticmethod
    def format_operational_data(data: list[OperationalData]) -> str:
        """운영 데이터 포맷팅"""
        if not data:
            return "데이터 없음"

        # 통계 계산
        moisture_in_avg = sum(d.moisture_in for d in data) / len(data)
        moisture_out_avg = sum(d.moisture_out for d in data) / len(data)
        temp_avg = sum(d.temperature for d in data) / len(data)
        energy_total = sum(d.energy_consumption for d in data)

        summary = f"""
### 운영 데이터 요약
- **기간**: {data[0].timestamp.strftime('%Y-%m-%d %H:%M')} ~ {data[-1].timestamp.strftime('%Y-%m-%d %H:%M')}
- **데이터 포인트**: {len(data)}개

### 주요 지표
| 지표 | 평균 | 최소 | 최대 |
|------|------|------|------|
| 입구 수분함량 (%) | {moisture_in_avg:.1f} | {min(d.moisture_in for d in data):.1f} | {max(d.moisture_in for d in data):.1f} |
| 출구 수분함량 (%) | {moisture_out_avg:.1f} | {min(d.moisture_out for d in data):.1f} | {max(d.moisture_out for d in data):.1f} |
| 건조 온도 (°C) | {temp_avg:.1f} | {min(d.temperature for d in data):.1f} | {max(d.temperature for d in data):.1f} |
| 풍량 (%) | {sum(d.airflow for d in data) / len(data):.1f} | {min(d.airflow for d in data):.1f} | {max(d.airflow for d in data):.1f} |

### 에너지
- **총 소비량**: {energy_total:.1f} kWh
- **평균 소비량**: {energy_total / len(data):.2f} kWh/측정

### 수분 제거 효율
- **평균 수분 감소율**: {((moisture_in_avg - moisture_out_avg) / moisture_in_avg * 100):.1f}%
"""
        return summary

    @staticmethod
    def format_performance_metrics(metrics: PerformanceMetrics) -> str:
        """성과 지표 포맷팅"""
        if not metrics:
            return "성과 지표 없음"

        return f"""
### 성과 지표
- **분석 기간**: {metrics.period_start.strftime('%Y-%m-%d')} ~ {metrics.period_end.strftime('%Y-%m-%d')}
- **총 배치 수**: {metrics.total_batches}개
- **평균 건조 시간**: {metrics.average_drying_time:.1f}시간
- **에너지 효율**: {metrics.energy_efficiency:.2f} kWh/kg H₂O
- **목표 달성률**: {metrics.target_achievement_rate:.1f}%
- **이상 발생 횟수**: {metrics.anomaly_count}회
- **다운타임**: {metrics.downtime_hours:.1f}시간
"""

    @staticmethod
    def format_anomaly_events(events: list[dict]) -> str:
        """이상 이벤트 포맷팅"""
        if not events:
            return "이상 이벤트 없음"

        lines = ["### 이상 이벤트 목록\n"]
        for i, event in enumerate(events, 1):
            lines.append(f"""
**{i}. {event.get('type', '알 수 없음')}**
- 발생 시각: {event.get('timestamp', 'N/A')}
- 심각도: {event.get('severity', 'N/A')}
- 상세: {event.get('description', 'N/A')}
- 영향 센서: {', '.join(event.get('affected_sensors', []))}
""")
        return "\n".join(lines)


# =============================================================================
# Report Generator
# =============================================================================

class ReportGenerator:
    """LLM 기반 리포트 생성기"""

    def __init__(
        self,
        provider: LLMProvider = LLMProvider.OPENAI,
        api_key: str | None = None,
        model: str | None = None
    ):
        self.provider = provider
        self.formatter = DataFormatter()

        # LLM 클라이언트 초기화
        if provider == LLMProvider.OPENAI:
            self.client = OpenAIClient(api_key, model or "gpt-4-turbo-preview")
        elif provider == LLMProvider.ANTHROPIC:
            self.client = AnthropicClient(api_key, model or "claude-3-sonnet-20240229")
        else:
            self.client = LocalLLMClient(model=model or "llama2")

    async def generate_report(
        self,
        context: ReportContext,
        format: ReportFormat = ReportFormat.MARKDOWN
    ) -> GeneratedReport:
        """리포트 생성"""
        # 프롬프트 선택 및 구성
        user_prompt = self._build_prompt(context)

        # LLM 호출
        content = await self.client.generate(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=user_prompt,
            temperature=0.7
        )

        # 포맷 변환
        if format == ReportFormat.HTML:
            content = self._markdown_to_html(content)
        elif format == ReportFormat.JSON:
            content = self._to_json_report(content)

        # 리포트 생성
        report = GeneratedReport(
            id=f"report_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            type=context.report_type,
            title=self._get_report_title(context.report_type, context.start_date, context.end_date),
            summary=self._extract_summary(content),
            content=content,
            format=format,
            generated_at=datetime.now(),
            metadata={
                "provider": self.provider.value,
                "data_points": len(context.operational_data),
                "period_start": context.start_date.isoformat(),
                "period_end": context.end_date.isoformat()
            }
        )

        return report

    def _build_prompt(self, context: ReportContext) -> str:
        """프롬프트 생성"""
        data_summary = self.formatter.format_operational_data(context.operational_data)

        if context.report_type == ReportType.DAILY:
            return DAILY_REPORT_PROMPT.format(data_summary=data_summary)

        elif context.report_type == ReportType.WEEKLY:
            perf_metrics = self.formatter.format_performance_metrics(context.performance_metrics)
            return WEEKLY_REPORT_PROMPT.format(
                data_summary=data_summary,
                performance_metrics=perf_metrics
            )

        elif context.report_type == ReportType.ANOMALY:
            anomaly_data = self.formatter.format_anomaly_events(context.anomaly_events or [])
            return ANOMALY_REPORT_PROMPT.format(
                anomaly_data=anomaly_data,
                operational_context=data_summary
            )

        elif context.report_type == ReportType.CUSTOM:
            return CUSTOM_QUERY_PROMPT.format(
                user_query=context.user_query or "운영 현황을 요약해주세요.",
                data_summary=data_summary
            )

        else:
            return DAILY_REPORT_PROMPT.format(data_summary=data_summary)

    def _get_report_title(
        self,
        report_type: ReportType,
        start_date: datetime,
        end_date: datetime
    ) -> str:
        """리포트 제목 생성"""
        titles = {
            ReportType.DAILY: f"일일 운영 리포트 ({start_date.strftime('%Y-%m-%d')})",
            ReportType.WEEKLY: f"주간 성과 리포트 ({start_date.strftime('%Y-%m-%d')} ~ {end_date.strftime('%Y-%m-%d')})",
            ReportType.MONTHLY: f"월간 종합 리포트 ({start_date.strftime('%Y년 %m월')})",
            ReportType.ANOMALY: f"이상 감지 리포트 ({datetime.now().strftime('%Y-%m-%d %H:%M')})",
            ReportType.OPTIMIZATION: f"최적화 결과 리포트 ({datetime.now().strftime('%Y-%m-%d')})",
            ReportType.MAINTENANCE: f"유지보수 권장 리포트 ({datetime.now().strftime('%Y-%m-%d')})",
            ReportType.CUSTOM: "분석 리포트"
        }
        return titles.get(report_type, "리포트")

    def _extract_summary(self, content: str) -> str:
        """리포트에서 요약 추출"""
        lines = content.split("\n")
        summary_lines = []
        in_summary = False

        for line in lines:
            if "요약" in line or "Summary" in line:
                in_summary = True
                continue
            if in_summary:
                if line.startswith("#") and "요약" not in line:
                    break
                if line.strip():
                    summary_lines.append(line.strip())
                if len(summary_lines) >= 3:
                    break

        return " ".join(summary_lines[:3]) if summary_lines else content[:200] + "..."

    def _markdown_to_html(self, markdown: str) -> str:
        """마크다운을 HTML로 변환"""
        # 간단한 변환 (실제로는 markdown 라이브러리 사용)
        html = markdown
        html = html.replace("# ", "<h1>").replace("\n# ", "</h1>\n<h1>")
        html = html.replace("## ", "<h2>").replace("\n## ", "</h2>\n<h2>")
        html = html.replace("### ", "<h3>").replace("\n### ", "</h3>\n<h3>")
        html = html.replace("**", "<strong>").replace("**", "</strong>")
        html = html.replace("\n\n", "</p><p>")
        return f"<html><body>{html}</body></html>"

    def _to_json_report(self, content: str) -> str:
        """JSON 형식으로 변환"""
        sections = content.split("\n## ")
        result = {
            "sections": []
        }
        for section in sections:
            if section.strip():
                lines = section.split("\n")
                result["sections"].append({
                    "title": lines[0].strip("# "),
                    "content": "\n".join(lines[1:]).strip()
                })
        return json.dumps(result, ensure_ascii=False, indent=2)


# =============================================================================
# Conversational Agent
# =============================================================================

class ConversationalAgent:
    """대화형 분석 에이전트"""

    def __init__(self, report_generator: ReportGenerator):
        self.generator = report_generator
        self.conversation_history: list[dict] = []

    async def ask(
        self,
        question: str,
        data: list[OperationalData] | None = None
    ) -> str:
        """사용자 질문에 답변"""
        # 대화 히스토리 추가
        self.conversation_history.append({
            "role": "user",
            "content": question
        })

        # 컨텍스트 생성
        context = ReportContext(
            report_type=ReportType.CUSTOM,
            start_date=datetime.now() - timedelta(days=1),
            end_date=datetime.now(),
            operational_data=data or [],
            performance_metrics=None,
            anomaly_events=None,
            user_query=question
        )

        # 리포트 생성
        report = await self.generator.generate_report(context)

        # 응답 저장
        self.conversation_history.append({
            "role": "assistant",
            "content": report.content
        })

        return report.content

    def reset_conversation(self) -> None:
        """대화 히스토리 초기화"""
        self.conversation_history = []


# =============================================================================
# FastAPI Router
# =============================================================================

from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1/reports", tags=["Reports"])

# 글로벌 리포트 생성기
report_generator = ReportGenerator(provider=LLMProvider.OPENAI)
conversational_agent = ConversationalAgent(report_generator)


class GenerateReportRequest(BaseModel):
    report_type: str
    start_date: str | None = None
    end_date: str | None = None
    format: str = "markdown"


class AskQuestionRequest(BaseModel):
    question: str


class ReportResponse(BaseModel):
    id: str
    title: str
    summary: str
    content: str
    format: str
    generated_at: str


# 리포트 저장소 (실제로는 DB 사용)
report_store: dict[str, GeneratedReport] = {}


@router.post("/generate", response_model=ReportResponse)
async def generate_report(request: GenerateReportRequest, background_tasks: BackgroundTasks):
    """리포트 생성"""
    try:
        # 날짜 파싱
        start_date = datetime.fromisoformat(request.start_date) if request.start_date else datetime.now() - timedelta(days=1)
        end_date = datetime.fromisoformat(request.end_date) if request.end_date else datetime.now()

        # 리포트 타입 변환
        report_type = ReportType(request.report_type)
        report_format = ReportFormat(request.format)

        # 샘플 데이터 (실제로는 DB에서 조회)
        sample_data = [
            OperationalData(
                timestamp=datetime.now() - timedelta(hours=i),
                moisture_in=75.0 + (i % 5),
                moisture_out=30.0 + (i % 3),
                temperature=85.0 + (i % 10),
                airflow=75.0,
                energy_consumption=42.0 + (i % 5),
                batch_id=f"BATCH-{i:03d}"
            )
            for i in range(24)
        ]

        # 컨텍스트 생성
        context = ReportContext(
            report_type=report_type,
            start_date=start_date,
            end_date=end_date,
            operational_data=sample_data,
            performance_metrics=PerformanceMetrics(
                period_start=start_date,
                period_end=end_date,
                total_batches=24,
                average_drying_time=3.5,
                energy_efficiency=0.85,
                target_achievement_rate=92.5,
                anomaly_count=2,
                downtime_hours=0.5
            ),
            anomaly_events=None
        )

        # 리포트 생성
        report = await report_generator.generate_report(context, report_format)

        # 저장
        report_store[report.id] = report

        return ReportResponse(
            id=report.id,
            title=report.title,
            summary=report.summary,
            content=report.content,
            format=report.format.value,
            generated_at=report.generated_at.isoformat()
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/ask")
async def ask_question(request: AskQuestionRequest):
    """대화형 질문 응답"""
    try:
        response = await conversational_agent.ask(request.question)
        return {"response": response}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/history")
async def get_report_history():
    """리포트 히스토리 조회"""
    return {
        "reports": [
            {
                "id": r.id,
                "type": r.type.value,
                "title": r.title,
                "generated_at": r.generated_at.isoformat()
            }
            for r in report_store.values()
        ]
    }


@router.get("/{report_id}")
async def get_report(report_id: str):
    """리포트 상세 조회"""
    if report_id not in report_store:
        raise HTTPException(status_code=404, detail="Report not found")

    report = report_store[report_id]
    return ReportResponse(
        id=report.id,
        title=report.title,
        summary=report.summary,
        content=report.content,
        format=report.format.value,
        generated_at=report.generated_at.isoformat()
    )


if __name__ == "__main__":
    import asyncio

    async def main():
        # 테스트 데이터
        test_data = [
            OperationalData(
                timestamp=datetime.now() - timedelta(hours=i),
                moisture_in=75.0 + (i % 5),
                moisture_out=30.0 + (i % 3),
                temperature=85.0 + (i % 10),
                airflow=75.0,
                energy_consumption=42.0 + (i % 5)
            )
            for i in range(24)
        ]

        # 로컬 테스트용 (실제 API 키 필요)
        generator = ReportGenerator(provider=LLMProvider.LOCAL)

        context = ReportContext(
            report_type=ReportType.DAILY,
            start_date=datetime.now() - timedelta(days=1),
            end_date=datetime.now(),
            operational_data=test_data,
            performance_metrics=None,
            anomaly_events=None
        )

        print("Generating report...")
        # report = await generator.generate_report(context)
        # print(report.content)

    asyncio.run(main())
