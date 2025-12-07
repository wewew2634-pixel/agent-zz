"""
E2E Test Fixtures

테스트 공통 설정 및 픽스처를 정의합니다.
"""

from __future__ import annotations

import asyncio
import os
from datetime import datetime, timedelta
from typing import AsyncGenerator, Dict, Generator, Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from fastapi.testclient import TestClient

# 환경 변수 설정 (테스트 모드)
os.environ["TESTING"] = "1"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-for-testing-only-do-not-use-in-production"


# ============================================================
# Mock Agents
# ============================================================

class MockAgentRegistry:
    """테스트용 에이전트 레지스트리"""
    _agents: Dict[str, Any] = {}

    @classmethod
    def register(cls, agent):
        cls._agents[agent.name] = agent

    @classmethod
    def get(cls, name: str):
        return cls._agents.get(name)

    @classmethod
    def get_all(cls):
        return cls._agents

    @classmethod
    def clear(cls):
        cls._agents.clear()


class MockAgent:
    """테스트용 에이전트"""
    def __init__(self, name: str):
        self.name = name
        self.status = MagicMock(value="ready")
        self.config = MagicMock(capabilities=["test"])

    async def run(self, data: Dict) -> Dict:
        return {"success": True, "data": data}


class MockOrchestrator:
    """테스트용 오케스트레이터"""

    async def run_agent(self, agent_name: str, data: Dict) -> Dict:
        """에이전트 실행 Mock"""
        responses = {
            "PredictorAgent": {
                "current_moisture": 45.2,
                "future_moisture": [42.0, 38.5, 35.0, 32.0, 28.5, 25.0],
                "confidence_interval": {
                    "lower": [40.0, 36.0, 32.0, 28.0, 25.0, 22.0],
                    "upper": [44.0, 41.0, 38.0, 36.0, 32.0, 28.0],
                },
                "estimated_drying_time": 240,
            },
            "ControllerAgent": {
                "recommended_controls": {
                    "dryer_temperature": 145.0,
                    "air_flow": 3.8,
                    "paddle_speed": 25.0,
                },
                "estimated_energy_kwh": 285.5,
                "safety_applied": False,
            },
            "MonitorAgent": {
                "status": "normal",
                "is_anomaly": False,
                "anomaly_score": 0.15,
                "severity": 0,
                "recommendations": [],
            },
            "SimulatorAgent": {
                "timestamps": [0, 30, 60, 90, 120],
                "moisture_profile": [80.0, 65.0, 50.0, 35.0, 20.0],
                "temperature_profile": [20.0, 140.0, 145.0, 143.0, 140.0],
                "energy_consumption": 450.0,
                "final_moisture": 20.0,
            },
            "OptimizerAgent": {
                "optimal_controls": {
                    "dryer_temperature": 142.0,
                    "air_flow": 3.6,
                },
                "expected_energy": 420.0,
                "expected_time": 180,
            },
            "SchedulerAgent": {
                "schedule": [
                    {"job_id": 1, "start": 0, "end": 60},
                    {"job_id": 2, "start": 60, "end": 120},
                ],
                "total_energy": 850.0,
            },
            "MaintenanceAgent": {
                "equipment_health": {
                    "dryer": 0.92,
                    "air_blower": 0.88,
                    "paddle_mixer": 0.95,
                },
                "predicted_failures": [],
                "recommendations": ["Regular inspection recommended for air blower"],
            },
            "ReportAgent": {
                "report_type": "daily",
                "generated_at": datetime.now().isoformat(),
                "summary": {
                    "total_batches": 5,
                    "average_moisture": 18.5,
                    "total_energy": 2500.0,
                },
            },
        }
        return responses.get(agent_name, {"success": True})

    async def run_workflow(self, workflow: Dict) -> Dict:
        """워크플로우 실행 Mock"""
        return {
            "workflow_id": "wf-12345",
            "status": "completed",
            "steps_executed": len(workflow.get("steps", [])),
            "results": {},
        }

    def get_status(self) -> Dict:
        """시스템 상태"""
        return {
            "status": "healthy",
            "agents": 8,
            "uptime_seconds": 3600,
        }


# ============================================================
# Fixtures
# ============================================================

@pytest.fixture(scope="session")
def event_loop():
    """세션 범위 이벤트 루프"""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def mock_orchestrator():
    """Mock 오케스트레이터"""
    return MockOrchestrator()


@pytest.fixture
def mock_agents():
    """Mock 에이전트들"""
    agents = [
        MockAgent("PredictorAgent"),
        MockAgent("ControllerAgent"),
        MockAgent("MonitorAgent"),
        MockAgent("OptimizerAgent"),
        MockAgent("SimulatorAgent"),
        MockAgent("SchedulerAgent"),
        MockAgent("MaintenanceAgent"),
        MockAgent("ReportAgent"),
    ]
    return agents


@pytest.fixture
def app_with_mocks(mock_orchestrator, mock_agents):
    """Mock된 앱 인스턴스"""
    with patch("api.main.state") as mock_state:
        mock_state.orchestrator = mock_orchestrator
        mock_state.device = "cpu"
        mock_state.websocket_connections = []

        with patch("api.main.AgentRegistry", MockAgentRegistry):
            for agent in mock_agents:
                MockAgentRegistry.register(agent)

            from api.main import app
            yield app

            MockAgentRegistry.clear()


@pytest_asyncio.fixture
async def async_client(app_with_mocks) -> AsyncGenerator[AsyncClient, None]:
    """비동기 테스트 클라이언트"""
    async with AsyncClient(
        transport=ASGITransport(app=app_with_mocks),
        base_url="http://test"
    ) as client:
        yield client


@pytest.fixture
def sync_client(app_with_mocks) -> Generator[TestClient, None, None]:
    """동기 테스트 클라이언트"""
    with TestClient(app_with_mocks) as client:
        yield client


# ============================================================
# Test Data Generators
# ============================================================

@pytest.fixture
def sample_sensor_data():
    """샘플 센서 데이터"""
    return {
        "timestamp": datetime.now().isoformat(),
        "moisture": 45.2,
        "temperature": 142.5,
        "air_flow": 3.5,
        "paddle_speed": 22.0,
        "energy_consumption": 285.3,
        "humidity": 55.0,
        "pressure": 101.3,
    }


@pytest.fixture
def sample_prediction_request():
    """샘플 예측 요청"""
    import numpy as np
    seq_len = 24
    features = 8
    return {
        "sensor_data": np.random.randn(seq_len, features).tolist(),
        "prediction_horizon": 24,
    }


@pytest.fixture
def sample_control_request():
    """샘플 제어 요청"""
    return {
        "current_state": [45.0] + [0.0] * 15,  # 16차원 상태
        "target_moisture": 10.0,
        "deterministic": True,
    }


@pytest.fixture
def sample_monitor_request():
    """샘플 모니터링 요청"""
    return {
        "sensor_data": [45.2, 142.5, 3.5, 22.0, 285.3, 55.0, 101.3, 0.0, 0.0, 0.0, 0.0, 0.0],
    }


@pytest.fixture
def sample_simulation_request():
    """샘플 시뮬레이션 요청"""
    return {
        "initial_conditions": {
            "moisture": 80.0,
            "temperature": 20.0,
            "mass": 1000.0,
        },
        "controls": {
            "dryer_temp": 200.0,
            "hot_air_temp": 250.0,
            "air_flow": 1500.0,
            "feed_rate": 500.0,
        },
        "horizon": 120,
        "run_scenarios": False,
    }


@pytest.fixture
def sample_workflow():
    """샘플 워크플로우"""
    return {
        "name": "test_workflow",
        "steps": [
            {"agent": "PredictorAgent", "action": "predict"},
            {"agent": "ControllerAgent", "action": "optimize"},
        ],
    }


# ============================================================
# Auth Fixtures
# ============================================================

@pytest.fixture
def auth_headers():
    """인증 헤더"""
    from api.security.auth import create_access_token

    token = create_access_token(
        data={"sub": "test@kaist.ac.kr", "role": "admin"}
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def api_key_headers():
    """API 키 헤더"""
    return {"X-API-Key": "test_api_key_123456789012345678901234"}


@pytest.fixture
def expired_token_headers():
    """만료된 토큰 헤더"""
    from api.security.auth import create_access_token

    token = create_access_token(
        data={"sub": "test@kaist.ac.kr"},
        expires_delta=timedelta(seconds=-1)  # 이미 만료
    )
    return {"Authorization": f"Bearer {token}"}


# ============================================================
# Performance Metrics
# ============================================================

@pytest.fixture
def performance_tracker():
    """성능 추적기"""
    class PerformanceTracker:
        def __init__(self):
            self.requests = []

        def record(self, endpoint: str, method: str, response_time: float, status_code: int):
            self.requests.append({
                "endpoint": endpoint,
                "method": method,
                "response_time": response_time,
                "status_code": status_code,
                "timestamp": datetime.now(),
            })

        def get_average_response_time(self, endpoint: str = None) -> float:
            filtered = self.requests
            if endpoint:
                filtered = [r for r in self.requests if r["endpoint"] == endpoint]
            if not filtered:
                return 0.0
            return sum(r["response_time"] for r in filtered) / len(filtered)

        def get_success_rate(self) -> float:
            if not self.requests:
                return 0.0
            success = len([r for r in self.requests if 200 <= r["status_code"] < 400])
            return success / len(self.requests)

    return PerformanceTracker()
