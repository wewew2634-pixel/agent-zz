"""
FastAPI 메인 애플리케이션

KAIST AI 슬러지 건조 최적화 시스템 API
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any, Dict, Optional
from fastapi import FastAPI, HTTPException, Depends, WebSocket, WebSocketDisconnect, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from loguru import logger
import asyncio
import time
import torch

# 내부 모듈
from agents import (
    AgentOrchestrator,
    AgentRegistry,
    PredictorAgent,
    ControllerAgent,
    MonitorAgent,
    OptimizerAgent,
    SimulatorAgent,
    SchedulerAgent,
    MaintenanceAgent,
    ReportAgent,
)

# OpenAPI 문서화
from api.docs.openapi import (
    setup_openapi,
    get_custom_swagger_ui,
    get_custom_redoc,
    TAGS_METADATA,
)

# 보안 모듈
from api.security.rate_limit import RateLimiter, rate_limit_middleware
from api.security.auth import get_current_user, get_current_active_user, User
from api.security.rbac import require_permissions, Permission


# Pydantic 모델
class PredictionRequest(BaseModel):
    sensor_data: list[list[float]] = Field(..., description="센서 데이터 (seq_len, features)")
    prediction_horizon: int = Field(default=24, ge=1, le=72, description="예측 시간 (시간)")


class PredictionResponse(BaseModel):
    current_moisture: float
    future_moisture: list[float]
    confidence_interval: Dict[str, list[float]]
    estimated_drying_time: Optional[int]


class ControlRequest(BaseModel):
    current_state: list[float] = Field(..., description="현재 상태 (16차원)")
    target_moisture: float = Field(default=10.0, ge=5.0, le=30.0)
    deterministic: bool = Field(default=True)


class ControlResponse(BaseModel):
    recommended_controls: Dict[str, float]
    estimated_energy_kwh: float
    safety_applied: bool


class MonitorRequest(BaseModel):
    sensor_data: list[float] = Field(..., description="센서 데이터 (12차원)")


class MonitorResponse(BaseModel):
    status: str
    is_anomaly: bool
    anomaly_score: float
    severity: int
    recommendations: list[str]


class SimulationRequest(BaseModel):
    initial_conditions: Dict[str, float] = Field(default_factory=lambda: {
        "moisture": 80.0,
        "temperature": 20.0,
        "mass": 1000.0,
    })
    controls: Dict[str, float] = Field(default_factory=lambda: {
        "dryer_temp": 200.0,
        "hot_air_temp": 250.0,
        "air_flow": 1500.0,
        "feed_rate": 500.0,
    })
    horizon: int = Field(default=120, ge=10, le=480)
    run_scenarios: bool = Field(default=False)


class OptimizationRequest(BaseModel):
    target_moisture: float = Field(default=10.0)
    max_energy: float = Field(default=500.0)
    include_pareto: bool = Field(default=False)


class ScheduleRequest(BaseModel):
    jobs: list[Dict[str, Any]] = Field(default_factory=list)
    horizon_hours: int = Field(default=24)


class ReportRequest(BaseModel):
    report_type: str = Field(default="daily")
    format: str = Field(default="json")


# 전역 상태
class AppState:
    orchestrator: Optional[AgentOrchestrator] = None
    device: str = "cuda" if torch.cuda.is_available() else "cpu"
    websocket_connections: list[WebSocket] = []


state = AppState()


# 라이프사이클
@asynccontextmanager
async def lifespan(app: FastAPI):
    """앱 시작/종료 시 실행"""
    logger.info("Starting Sludge AI MVP API...")

    # 에이전트 초기화
    state.orchestrator = AgentOrchestrator()

    # 에이전트 등록
    agents = [
        PredictorAgent(device=state.device),
        ControllerAgent(device=state.device),
        MonitorAgent(device=state.device),
        OptimizerAgent(),
        SimulatorAgent(),
        SchedulerAgent(),
        MaintenanceAgent(),
        ReportAgent(),
    ]

    for agent in agents:
        AgentRegistry.register(agent)

    logger.info(f"Registered {len(agents)} agents on {state.device}")

    yield

    # 정리
    AgentRegistry.clear()
    logger.info("Sludge AI MVP API shutdown complete")


# 전역 Rate Limiter
rate_limiter = RateLimiter(requests_per_minute=60)


# FastAPI 앱
app = FastAPI(
    title="KAIST AI 슬러지 건조 최적화 API",
    description="LSTM 예측, 강화학습 제어, 이상탐지, 디지털 트윈",
    version="1.0.0",
    lifespan=lifespan,
    openapi_tags=TAGS_METADATA,
    docs_url=None,  # 커스텀 문서 사용
    redoc_url=None,
)

# OpenAPI 커스터마이징
setup_openapi(app)
get_custom_swagger_ui(app)
get_custom_redoc(app)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "https://sludge-ai.kaist.ac.kr"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request Timing Middleware
@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    """요청 처리 시간 측정"""
    start_time = time.time()
    response = await call_next(request)
    process_time = time.time() - start_time
    response.headers["X-Process-Time"] = f"{process_time:.4f}"
    return response


# Rate Limiting Middleware
@app.middleware("http")
async def rate_limit_check(request: Request, call_next):
    """Rate Limiting 체크"""
    # 헬스체크, 문서는 제외
    if request.url.path in ["/health", "/docs", "/redoc", "/openapi.json"]:
        return await call_next(request)

    client_ip = request.client.host if request.client else "unknown"
    is_allowed, info = await rate_limiter.is_allowed(client_ip)

    if not is_allowed:
        return JSONResponse(
            status_code=429,
            content={"detail": "Rate limit exceeded", "retry_after": info.get("retry_after", 60)},
            headers={"Retry-After": str(info.get("retry_after", 60))}
        )

    response = await call_next(request)
    response.headers["X-RateLimit-Remaining"] = str(info.get("remaining", 0))
    return response


# 의존성 주입
def get_orchestrator() -> AgentOrchestrator:
    if state.orchestrator is None:
        raise HTTPException(status_code=503, detail="Service not initialized")
    return state.orchestrator


# 라우터
@app.get("/health")
async def health_check():
    """헬스 체크"""
    return {
        "status": "healthy",
        "device": state.device,
        "agents": len(AgentRegistry.get_all()),
    }


@app.get("/agents")
async def list_agents():
    """등록된 에이전트 목록"""
    agents = AgentRegistry.get_all()
    return {
        "agents": [
            {
                "name": agent.name,
                "status": agent.status.value,
                "capabilities": agent.config.capabilities,
            }
            for agent in agents.values()
        ]
    }


@app.post("/api/v1/predictions/moisture", response_model=PredictionResponse)
async def predict_moisture(
    request: PredictionRequest,
    orchestrator: AgentOrchestrator = Depends(get_orchestrator),
):
    """수분함량 예측"""
    try:
        result = await orchestrator.run_agent("PredictorAgent", {
            "sensor_data": request.sensor_data,
            "prediction_horizon": request.prediction_horizon,
        })

        return PredictionResponse(
            current_moisture=result["current_moisture"],
            future_moisture=result["future_moisture"],
            confidence_interval=result["confidence_interval"],
            estimated_drying_time=result.get("estimated_drying_time"),
        )
    except Exception as e:
        logger.error(f"Prediction error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/control/optimize", response_model=ControlResponse)
async def optimize_control(
    request: ControlRequest,
    orchestrator: AgentOrchestrator = Depends(get_orchestrator),
):
    """최적 제어값 계산"""
    try:
        result = await orchestrator.run_agent("ControllerAgent", {
            "current_state": request.current_state,
            "target_moisture": request.target_moisture,
            "deterministic": request.deterministic,
        })

        return ControlResponse(
            recommended_controls=result["recommended_controls"],
            estimated_energy_kwh=result["estimated_energy_kwh"],
            safety_applied=result["safety_applied"],
        )
    except Exception as e:
        logger.error(f"Control error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/monitoring/detect", response_model=MonitorResponse)
async def detect_anomaly(
    request: MonitorRequest,
    orchestrator: AgentOrchestrator = Depends(get_orchestrator),
):
    """이상 탐지"""
    try:
        result = await orchestrator.run_agent("MonitorAgent", {
            "sensor_data": request.sensor_data,
        })

        return MonitorResponse(
            status=result["status"],
            is_anomaly=result["is_anomaly"],
            anomaly_score=result["anomaly_score"],
            severity=result["severity"],
            recommendations=result["recommendations"],
        )
    except Exception as e:
        logger.error(f"Monitor error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/monitoring/status")
async def get_status(
    orchestrator: AgentOrchestrator = Depends(get_orchestrator),
):
    """시스템 상태 조회"""
    return orchestrator.get_status()


@app.post("/api/v1/simulation/run")
async def run_simulation(
    request: SimulationRequest,
    orchestrator: AgentOrchestrator = Depends(get_orchestrator),
):
    """디지털 트윈 시뮬레이션"""
    try:
        result = await orchestrator.run_agent("SimulatorAgent", {
            "initial_conditions": request.initial_conditions,
            "controls": request.controls,
            "horizon": request.horizon,
            "run_scenarios": request.run_scenarios,
        })
        return result
    except Exception as e:
        logger.error(f"Simulation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/optimization/run")
async def run_optimization(
    request: OptimizationRequest,
    orchestrator: AgentOrchestrator = Depends(get_orchestrator),
):
    """최적화 실행"""
    try:
        result = await orchestrator.run_agent("OptimizerAgent", {
            "target_moisture": request.target_moisture,
            "max_energy": request.max_energy,
            "include_pareto": request.include_pareto,
        })
        return result
    except Exception as e:
        logger.error(f"Optimization error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/scheduling/plan")
async def plan_schedule(
    request: ScheduleRequest,
    orchestrator: AgentOrchestrator = Depends(get_orchestrator),
):
    """배치 스케줄링"""
    try:
        result = await orchestrator.run_agent("SchedulerAgent", {
            "jobs": request.jobs,
            "horizon": request.horizon_hours,
        })
        return result
    except Exception as e:
        logger.error(f"Scheduling error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/maintenance/analyze")
async def analyze_maintenance(
    orchestrator: AgentOrchestrator = Depends(get_orchestrator),
):
    """유지보수 분석"""
    try:
        result = await orchestrator.run_agent("MaintenanceAgent", {})
        return result
    except Exception as e:
        logger.error(f"Maintenance error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/reports/generate")
async def generate_report(
    request: ReportRequest,
    orchestrator: AgentOrchestrator = Depends(get_orchestrator),
):
    """보고서 생성"""
    try:
        result = await orchestrator.run_agent("ReportAgent", {
            "report_type": request.report_type,
            "format": request.format,
        })
        return result
    except Exception as e:
        logger.error(f"Report error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/workflow/run")
async def run_workflow(
    workflow: Dict[str, Any],
    orchestrator: AgentOrchestrator = Depends(get_orchestrator),
):
    """복합 워크플로우 실행"""
    try:
        result = await orchestrator.run_workflow(workflow)
        return result
    except Exception as e:
        logger.error(f"Workflow error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# WebSocket
@app.websocket("/ws/realtime")
async def websocket_realtime(websocket: WebSocket):
    """실시간 데이터 스트림"""
    await websocket.accept()
    state.websocket_connections.append(websocket)
    logger.info(f"WebSocket connected. Total: {len(state.websocket_connections)}")

    try:
        while True:
            data = await websocket.receive_json()

            # 요청 처리
            action = data.get("action")
            if action == "predict":
                agent = AgentRegistry.get("PredictorAgent")
                if agent:
                    result = await agent.run({"sensor_data": data.get("sensor_data", [])})
                    await websocket.send_json({"type": "prediction", "data": result})

            elif action == "monitor":
                agent = AgentRegistry.get("MonitorAgent")
                if agent:
                    result = await agent.run({"sensor_data": data.get("sensor_data", [])})
                    await websocket.send_json({"type": "monitor", "data": result})

            elif action == "ping":
                await websocket.send_json({"type": "pong"})

    except WebSocketDisconnect:
        state.websocket_connections.remove(websocket)
        logger.info(f"WebSocket disconnected. Remaining: {len(state.websocket_connections)}")


# 브로드캐스트
async def broadcast_update(update_type: str, data: Dict):
    """모든 연결에 업데이트 전송"""
    for connection in state.websocket_connections:
        try:
            await connection.send_json({"type": update_type, "data": data})
        except Exception:
            pass


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api.main:app", host="0.0.0.0", port=8000, reload=True)
