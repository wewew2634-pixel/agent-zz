"""
OpenAPI 문서화 설정

FastAPI 자동 문서화 확장 및 커스터마이징
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.openapi.docs import get_swagger_ui_html, get_redoc_html
from fastapi.openapi.utils import get_openapi
from typing import Dict, Any

# ============================================================
# OpenAPI 메타데이터
# ============================================================

API_TITLE = "KAIST Sludge AI Platform API"
API_VERSION = "1.0.0"
API_DESCRIPTION = """
# KAIST AI 슬러지 건조 최적화 플랫폼 API

인공지능 기반 슬러지 건조 공정 최적화 시스템의 RESTful API입니다.

## 주요 기능

### 🔮 예측 (Predictions)
LSTM + Attention 모델을 사용한 수분함량 예측

### 🎮 제어 (Control)
PPO 강화학습 기반 최적 제어값 결정

### 📊 모니터링 (Monitoring)
VAE 기반 이상탐지 및 시스템 상태 모니터링

### 🤖 에이전트 (Agents)
8개 전문 에이전트 실행 및 관리

### 🎯 시뮬레이션 (Simulation)
디지털 트윈 기반 What-if 분석

## 인증

API는 두 가지 인증 방식을 지원합니다:

### OAuth2 + JWT (사용자 인증)
```
Authorization: Bearer <access_token>
```

### API Key (서비스 간 통신)
```
X-API-Key: <api_key>
```

## Rate Limiting

- 기본: 60 요청/분
- 예측 API: 120 요청/분
- 제어 API: 30 요청/분
- 시뮬레이션 API: 10 요청/분

## 에러 코드

| 코드 | 설명 |
|------|------|
| 400 | 잘못된 요청 |
| 401 | 인증 필요 |
| 403 | 권한 없음 |
| 404 | 리소스 없음 |
| 429 | 요청 한도 초과 |
| 500 | 서버 오류 |

## 연락처

- **기술 지원**: ai-support@kaist.ac.kr
- **GitHub**: https://github.com/kaist-ai/sludge-ai
"""

TAGS_METADATA = [
    {
        "name": "sensors",
        "description": "센서 데이터 수집 및 조회. 실시간 공정 데이터를 관리합니다.",
    },
    {
        "name": "predictions",
        "description": "AI 기반 예측. LSTM + Attention 모델을 사용한 수분함량 예측을 수행합니다.",
    },
    {
        "name": "control",
        "description": "최적 제어. PPO 강화학습 기반 제어값 결정 및 실행을 담당합니다.",
    },
    {
        "name": "monitoring",
        "description": "시스템 모니터링. 이상탐지, 알림, 시스템 상태를 관리합니다.",
    },
    {
        "name": "agents",
        "description": "AI 에이전트. 8개 전문 에이전트의 실행 및 상태를 관리합니다.",
    },
    {
        "name": "simulation",
        "description": "디지털 트윈 시뮬레이션. What-if 분석 및 시나리오 관리를 수행합니다.",
    },
    {
        "name": "auth",
        "description": "인증 및 인가. OAuth2/JWT 기반 사용자 인증을 처리합니다.",
    },
]

CONTACT_INFO = {
    "name": "KAIST AI Lab",
    "url": "https://ai.kaist.ac.kr",
    "email": "ai-support@kaist.ac.kr",
}

LICENSE_INFO = {
    "name": "Proprietary",
    "url": "https://kaist.ac.kr/license",
}

SERVERS = [
    {
        "url": "http://localhost:8000",
        "description": "개발 서버",
    },
    {
        "url": "https://api.sludge-ai.kaist.ac.kr",
        "description": "프로덕션 서버",
    },
    {
        "url": "https://staging.sludge-ai.kaist.ac.kr",
        "description": "스테이징 서버",
    },
]


# ============================================================
# OpenAPI 스키마 생성
# ============================================================

def custom_openapi(app: FastAPI) -> Dict[str, Any]:
    """커스텀 OpenAPI 스키마 생성"""
    if app.openapi_schema:
        return app.openapi_schema

    openapi_schema = get_openapi(
        title=API_TITLE,
        version=API_VERSION,
        description=API_DESCRIPTION,
        routes=app.routes,
        tags=TAGS_METADATA,
    )

    # 서버 정보 추가
    openapi_schema["servers"] = SERVERS

    # 연락처 및 라이선스 정보
    openapi_schema["info"]["contact"] = CONTACT_INFO
    openapi_schema["info"]["license"] = LICENSE_INFO

    # 보안 스키마 정의
    openapi_schema["components"]["securitySchemes"] = {
        "OAuth2PasswordBearer": {
            "type": "oauth2",
            "flows": {
                "password": {
                    "tokenUrl": "/api/v1/auth/login",
                    "scopes": {
                        "read": "읽기 권한",
                        "write": "쓰기 권한",
                        "admin": "관리자 권한",
                    },
                },
            },
        },
        "BearerAuth": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
        },
        "ApiKeyAuth": {
            "type": "apiKey",
            "in": "header",
            "name": "X-API-Key",
        },
    }

    # 전역 보안 요구사항
    openapi_schema["security"] = [
        {"BearerAuth": []},
        {"ApiKeyAuth": []},
    ]

    app.openapi_schema = openapi_schema
    return app.openapi_schema


def setup_openapi(app: FastAPI) -> None:
    """OpenAPI 설정 적용"""
    app.openapi = lambda: custom_openapi(app)


# ============================================================
# API 문서 페이지 커스터마이징
# ============================================================

def get_custom_swagger_ui(app: FastAPI):
    """커스텀 Swagger UI"""
    @app.get("/docs", include_in_schema=False)
    async def custom_swagger_ui_html():
        return get_swagger_ui_html(
            openapi_url=app.openapi_url,
            title=f"{API_TITLE} - Swagger UI",
            oauth2_redirect_url=app.swagger_ui_oauth2_redirect_url,
            swagger_js_url="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js",
            swagger_css_url="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css",
            swagger_favicon_url="https://fastapi.tiangolo.com/img/favicon.png",
        )


def get_custom_redoc(app: FastAPI):
    """커스텀 ReDoc"""
    @app.get("/redoc", include_in_schema=False)
    async def custom_redoc_html():
        return get_redoc_html(
            openapi_url=app.openapi_url,
            title=f"{API_TITLE} - ReDoc",
            redoc_js_url="https://cdn.jsdelivr.net/npm/redoc@latest/bundles/redoc.standalone.js",
            redoc_favicon_url="https://fastapi.tiangolo.com/img/favicon.png",
            with_google_fonts=True,
        )


# ============================================================
# 예제 요청/응답
# ============================================================

EXAMPLE_SENSOR_DATA = {
    "timestamp": "2025-01-15T10:30:00Z",
    "moisture": 45.2,
    "temperature": 142.5,
    "air_flow": 3.5,
    "paddle_speed": 22.0,
    "energy_consumption": 285.3,
    "humidity": 55.0,
    "pressure": 101.3,
}

EXAMPLE_PREDICTION_RESPONSE = {
    "success": True,
    "data": {
        "timestamp": "2025-01-15T10:30:00Z",
        "current": 45.2,
        "predicted_1h": 38.5,
        "predicted_4h": 25.2,
        "predicted_24h": 18.3,
        "confidence": 0.94,
        "trend": "decreasing",
    },
    "message": None,
    "timestamp": "2025-01-15T10:30:00Z",
}

EXAMPLE_CONTROL_ACTION = {
    "timestamp": "2025-01-15T10:30:00Z",
    "target_temperature": 145.0,
    "air_flow_delta": 0.3,
    "paddle_speed_multiplier": 1.1,
    "confidence": 0.89,
    "expected_reward": 12.5,
}

EXAMPLE_ANOMALY_RESULT = {
    "timestamp": "2025-01-15T10:30:00Z",
    "anomaly_score": 0.15,
    "level": "normal",
    "is_anomaly": False,
    "reconstruction_error": 0.08,
    "kl_divergence": 0.12,
    "affected_sensors": [],
    "description": None,
}

EXAMPLE_SIMULATION_PARAMS = {
    "initial_moisture": 75.0,
    "target_moisture": 20.0,
    "temperature": 140.0,
    "air_flow": 3.5,
    "duration": 6,
    "step_size": 5,
}

EXAMPLE_SIMULATION_RESULT = {
    "timestamps": [0, 60, 120, 180, 240, 300, 360],
    "moisture_profile": [75.0, 62.5, 50.0, 38.5, 28.0, 22.0, 18.5],
    "temperature_profile": [140, 142, 145, 143, 140, 138, 135],
    "energy_profile": [50, 100, 150, 195, 235, 270, 300],
    "total_energy": 300,
    "completion_time": 320,
    "final_moisture": 18.5,
}

# 예제 모음
EXAMPLES = {
    "sensor_data": EXAMPLE_SENSOR_DATA,
    "prediction_response": EXAMPLE_PREDICTION_RESPONSE,
    "control_action": EXAMPLE_CONTROL_ACTION,
    "anomaly_result": EXAMPLE_ANOMALY_RESULT,
    "simulation_params": EXAMPLE_SIMULATION_PARAMS,
    "simulation_result": EXAMPLE_SIMULATION_RESULT,
}
