"""
API 엔드포인트 테스트

FastAPI 통합 테스트
"""

import pytest
from fastapi.testclient import TestClient
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))

from api.main import app


@pytest.fixture
def client():
    """테스트 클라이언트"""
    with TestClient(app) as c:
        yield c


class TestHealthEndpoint:
    """헬스 체크 테스트"""

    def test_health_check(self, client):
        """헬스 체크 엔드포인트"""
        response = client.get("/health")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"


class TestAgentsEndpoint:
    """에이전트 목록 테스트"""

    def test_list_agents(self, client):
        """에이전트 목록 조회"""
        response = client.get("/agents")

        assert response.status_code == 200
        data = response.json()
        assert "agents" in data
        assert len(data["agents"]) == 8


class TestPredictionEndpoint:
    """예측 엔드포인트 테스트"""

    def test_predict_moisture(self, client):
        """수분함량 예측"""
        payload = {
            "sensor_data": [[80, 25, 200, 250, 1500, 500, 20, 60, 50, 80, 50, 100]] * 24,
            "prediction_horizon": 6,
        }

        response = client.post("/api/v1/predictions/moisture", json=payload)

        assert response.status_code == 200
        data = response.json()
        assert "current_moisture" in data
        assert "future_moisture" in data
        assert len(data["future_moisture"]) == 6

    def test_predict_invalid_input(self, client):
        """잘못된 입력 테스트"""
        payload = {
            "sensor_data": [],
            "prediction_horizon": 6,
        }

        response = client.post("/api/v1/predictions/moisture", json=payload)

        # 에러 응답 확인
        assert response.status_code in [400, 422, 500]


class TestControlEndpoint:
    """제어 엔드포인트 테스트"""

    def test_optimize_control(self, client):
        """최적 제어값 계산"""
        payload = {
            "current_state": [80, 25, 200, 250, 1500, 500, 20, 60, 50, 80, 50, 100, 200, 250, 1500, 500],
            "target_moisture": 10.0,
            "deterministic": True,
        }

        response = client.post("/api/v1/control/optimize", json=payload)

        assert response.status_code == 200
        data = response.json()
        assert "recommended_controls" in data
        assert "dryer_temp" in data["recommended_controls"]


class TestMonitoringEndpoint:
    """모니터링 엔드포인트 테스트"""

    def test_detect_anomaly(self, client):
        """이상 탐지"""
        payload = {
            "sensor_data": [80, 25, 200, 250, 1500, 500, 20, 60, 50, 80, 50, 100],
        }

        response = client.post("/api/v1/monitoring/detect", json=payload)

        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert "is_anomaly" in data

    def test_get_status(self, client):
        """시스템 상태 조회"""
        response = client.get("/api/v1/monitoring/status")

        assert response.status_code == 200
        data = response.json()
        assert "total_agents" in data


class TestSimulationEndpoint:
    """시뮬레이션 엔드포인트 테스트"""

    def test_run_simulation(self, client):
        """시뮬레이션 실행"""
        payload = {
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
            "horizon": 60,
            "run_scenarios": False,
        }

        response = client.post("/api/v1/simulation/run", json=payload)

        assert response.status_code == 200
        data = response.json()
        assert "trajectory" in data
        assert "kpis" in data


class TestOptimizationEndpoint:
    """최적화 엔드포인트 테스트"""

    def test_run_optimization(self, client):
        """최적화 실행"""
        payload = {
            "target_moisture": 10.0,
            "max_energy": 500.0,
            "include_pareto": False,
        }

        response = client.post("/api/v1/optimization/run", json=payload)

        assert response.status_code == 200
        data = response.json()
        assert "optimal_controls" in data
        assert "performance" in data


class TestSchedulingEndpoint:
    """스케줄링 엔드포인트 테스트"""

    def test_plan_schedule(self, client):
        """스케줄링 계획"""
        payload = {
            "jobs": [
                {"id": "job1", "amount": 1000, "priority": 8},
                {"id": "job2", "amount": 1500, "priority": 5},
            ],
            "horizon_hours": 24,
        }

        response = client.post("/api/v1/scheduling/plan", json=payload)

        assert response.status_code == 200
        data = response.json()
        assert "schedule" in data


class TestMaintenanceEndpoint:
    """유지보수 엔드포인트 테스트"""

    def test_analyze_maintenance(self, client):
        """유지보수 분석"""
        response = client.post("/api/v1/maintenance/analyze")

        assert response.status_code == 200
        data = response.json()
        assert "equipment_status" in data
        assert "health_scores" in data


class TestReportEndpoint:
    """보고서 엔드포인트 테스트"""

    def test_generate_report(self, client):
        """보고서 생성"""
        payload = {
            "report_type": "daily",
            "format": "json",
        }

        response = client.post("/api/v1/reports/generate", json=payload)

        assert response.status_code == 200
        data = response.json()
        assert "summary" in data
        assert "kpis" in data


class TestWorkflowEndpoint:
    """워크플로우 엔드포인트 테스트"""

    def test_run_workflow(self, client):
        """워크플로우 실행"""
        payload = {
            "stages": [
                {"type": "parallel", "agents": ["OptimizerAgent", "SimulatorAgent"]},
            ],
            "context": {},
        }

        response = client.post("/api/v1/workflow/run", json=payload)

        assert response.status_code == 200


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
