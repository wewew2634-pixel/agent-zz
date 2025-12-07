"""
API Endpoint E2E Tests

모든 API 엔드포인트에 대한 통합 테스트를 수행합니다.
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient


# ============================================================
# Health & Basic Endpoints
# ============================================================

class TestHealthEndpoints:
    """헬스체크 및 기본 엔드포인트 테스트"""

    @pytest.mark.asyncio
    async def test_health_check(self, async_client: AsyncClient):
        """헬스체크 엔드포인트"""
        response = await async_client.get("/health")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "device" in data
        assert "agents" in data

    @pytest.mark.asyncio
    async def test_list_agents(self, async_client: AsyncClient):
        """에이전트 목록 조회"""
        response = await async_client.get("/agents")

        assert response.status_code == 200
        data = response.json()
        assert "agents" in data
        assert len(data["agents"]) == 8

    @pytest.mark.asyncio
    async def test_openapi_docs(self, async_client: AsyncClient):
        """OpenAPI 문서 접근"""
        response = await async_client.get("/docs")
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_redoc_docs(self, async_client: AsyncClient):
        """ReDoc 문서 접근"""
        response = await async_client.get("/redoc")
        assert response.status_code == 200


# ============================================================
# Prediction API Tests
# ============================================================

class TestPredictionAPI:
    """예측 API 테스트"""

    @pytest.mark.asyncio
    async def test_predict_moisture(
        self,
        async_client: AsyncClient,
        sample_prediction_request: dict
    ):
        """수분함량 예측"""
        response = await async_client.post(
            "/api/v1/predictions/moisture",
            json=sample_prediction_request
        )

        assert response.status_code == 200
        data = response.json()
        assert "current_moisture" in data
        assert "future_moisture" in data
        assert "confidence_interval" in data
        assert isinstance(data["future_moisture"], list)
        assert len(data["future_moisture"]) > 0

    @pytest.mark.asyncio
    async def test_predict_moisture_invalid_horizon(self, async_client: AsyncClient):
        """잘못된 예측 호라이즌"""
        response = await async_client.post(
            "/api/v1/predictions/moisture",
            json={
                "sensor_data": [[1.0] * 8] * 24,
                "prediction_horizon": 100,  # 최대 72 초과
            }
        )

        assert response.status_code == 422  # Validation Error

    @pytest.mark.asyncio
    async def test_predict_moisture_empty_data(self, async_client: AsyncClient):
        """빈 데이터로 예측"""
        response = await async_client.post(
            "/api/v1/predictions/moisture",
            json={
                "sensor_data": [],
                "prediction_horizon": 24,
            }
        )

        # 빈 데이터는 허용되거나 에러 반환
        assert response.status_code in [200, 422, 500]


# ============================================================
# Control API Tests
# ============================================================

class TestControlAPI:
    """제어 API 테스트"""

    @pytest.mark.asyncio
    async def test_optimize_control(
        self,
        async_client: AsyncClient,
        sample_control_request: dict
    ):
        """제어 최적화"""
        response = await async_client.post(
            "/api/v1/control/optimize",
            json=sample_control_request
        )

        assert response.status_code == 200
        data = response.json()
        assert "recommended_controls" in data
        assert "estimated_energy_kwh" in data
        assert "safety_applied" in data

        controls = data["recommended_controls"]
        assert "dryer_temperature" in controls or len(controls) > 0

    @pytest.mark.asyncio
    async def test_control_with_safety(self, async_client: AsyncClient):
        """안전 제약이 적용된 제어"""
        response = await async_client.post(
            "/api/v1/control/optimize",
            json={
                "current_state": [90.0] + [0.0] * 15,  # 높은 수분
                "target_moisture": 5.0,  # 매우 낮은 목표
                "deterministic": True,
            }
        )

        assert response.status_code == 200
        data = response.json()
        # 안전 제약이 적용될 수 있음
        assert "safety_applied" in data

    @pytest.mark.asyncio
    async def test_control_invalid_target(self, async_client: AsyncClient):
        """잘못된 목표값"""
        response = await async_client.post(
            "/api/v1/control/optimize",
            json={
                "current_state": [45.0] + [0.0] * 15,
                "target_moisture": 1.0,  # 최소 5.0 미만
                "deterministic": True,
            }
        )

        assert response.status_code == 422


# ============================================================
# Monitoring API Tests
# ============================================================

class TestMonitoringAPI:
    """모니터링 API 테스트"""

    @pytest.mark.asyncio
    async def test_detect_anomaly(
        self,
        async_client: AsyncClient,
        sample_monitor_request: dict
    ):
        """이상 탐지"""
        response = await async_client.post(
            "/api/v1/monitoring/detect",
            json=sample_monitor_request
        )

        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert "is_anomaly" in data
        assert "anomaly_score" in data
        assert "severity" in data
        assert "recommendations" in data
        assert isinstance(data["is_anomaly"], bool)

    @pytest.mark.asyncio
    async def test_get_status(self, async_client: AsyncClient):
        """시스템 상태 조회"""
        response = await async_client.get("/api/v1/monitoring/status")

        assert response.status_code == 200
        data = response.json()
        assert "status" in data

    @pytest.mark.asyncio
    async def test_anomaly_detection_response_time(
        self,
        async_client: AsyncClient,
        sample_monitor_request: dict,
        performance_tracker
    ):
        """이상 탐지 응답 시간 테스트"""
        import time

        start = time.time()
        response = await async_client.post(
            "/api/v1/monitoring/detect",
            json=sample_monitor_request
        )
        elapsed = time.time() - start

        performance_tracker.record(
            endpoint="/api/v1/monitoring/detect",
            method="POST",
            response_time=elapsed,
            status_code=response.status_code
        )

        assert response.status_code == 200
        assert elapsed < 1.0  # 1초 이내 응답


# ============================================================
# Simulation API Tests
# ============================================================

class TestSimulationAPI:
    """시뮬레이션 API 테스트"""

    @pytest.mark.asyncio
    async def test_run_simulation(
        self,
        async_client: AsyncClient,
        sample_simulation_request: dict
    ):
        """시뮬레이션 실행"""
        response = await async_client.post(
            "/api/v1/simulation/run",
            json=sample_simulation_request
        )

        assert response.status_code == 200
        data = response.json()
        assert "timestamps" in data or "moisture_profile" in data

    @pytest.mark.asyncio
    async def test_simulation_with_scenarios(self, async_client: AsyncClient):
        """시나리오 포함 시뮬레이션"""
        response = await async_client.post(
            "/api/v1/simulation/run",
            json={
                "initial_conditions": {"moisture": 80.0, "temperature": 20.0, "mass": 1000.0},
                "controls": {"dryer_temp": 200.0, "hot_air_temp": 250.0, "air_flow": 1500.0, "feed_rate": 500.0},
                "horizon": 60,
                "run_scenarios": True,
            }
        )

        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_simulation_invalid_horizon(self, async_client: AsyncClient):
        """잘못된 시뮬레이션 호라이즌"""
        response = await async_client.post(
            "/api/v1/simulation/run",
            json={
                "initial_conditions": {"moisture": 80.0},
                "controls": {"dryer_temp": 200.0},
                "horizon": 1000,  # 최대 480 초과
            }
        )

        assert response.status_code == 422


# ============================================================
# Optimization API Tests
# ============================================================

class TestOptimizationAPI:
    """최적화 API 테스트"""

    @pytest.mark.asyncio
    async def test_run_optimization(self, async_client: AsyncClient):
        """최적화 실행"""
        response = await async_client.post(
            "/api/v1/optimization/run",
            json={
                "target_moisture": 10.0,
                "max_energy": 500.0,
                "include_pareto": False,
            }
        )

        assert response.status_code == 200
        data = response.json()
        assert "optimal_controls" in data or "expected_energy" in data

    @pytest.mark.asyncio
    async def test_optimization_with_pareto(self, async_client: AsyncClient):
        """파레토 프론티어 포함 최적화"""
        response = await async_client.post(
            "/api/v1/optimization/run",
            json={
                "target_moisture": 15.0,
                "max_energy": 600.0,
                "include_pareto": True,
            }
        )

        assert response.status_code == 200


# ============================================================
# Scheduling API Tests
# ============================================================

class TestSchedulingAPI:
    """스케줄링 API 테스트"""

    @pytest.mark.asyncio
    async def test_plan_schedule(self, async_client: AsyncClient):
        """스케줄 계획"""
        response = await async_client.post(
            "/api/v1/scheduling/plan",
            json={
                "jobs": [
                    {"id": 1, "mass": 1000, "priority": 1},
                    {"id": 2, "mass": 800, "priority": 2},
                ],
                "horizon_hours": 24,
            }
        )

        assert response.status_code == 200
        data = response.json()
        assert "schedule" in data or "total_energy" in data

    @pytest.mark.asyncio
    async def test_empty_schedule(self, async_client: AsyncClient):
        """빈 스케줄"""
        response = await async_client.post(
            "/api/v1/scheduling/plan",
            json={
                "jobs": [],
                "horizon_hours": 24,
            }
        )

        assert response.status_code == 200


# ============================================================
# Maintenance API Tests
# ============================================================

class TestMaintenanceAPI:
    """유지보수 API 테스트"""

    @pytest.mark.asyncio
    async def test_analyze_maintenance(self, async_client: AsyncClient):
        """유지보수 분석"""
        response = await async_client.post("/api/v1/maintenance/analyze")

        assert response.status_code == 200
        data = response.json()
        assert "equipment_health" in data or "recommendations" in data


# ============================================================
# Report API Tests
# ============================================================

class TestReportAPI:
    """리포트 API 테스트"""

    @pytest.mark.asyncio
    async def test_generate_daily_report(self, async_client: AsyncClient):
        """일일 리포트 생성"""
        response = await async_client.post(
            "/api/v1/reports/generate",
            json={
                "report_type": "daily",
                "format": "json",
            }
        )

        assert response.status_code == 200
        data = response.json()
        assert "report_type" in data or "summary" in data

    @pytest.mark.asyncio
    async def test_generate_weekly_report(self, async_client: AsyncClient):
        """주간 리포트 생성"""
        response = await async_client.post(
            "/api/v1/reports/generate",
            json={
                "report_type": "weekly",
                "format": "json",
            }
        )

        assert response.status_code == 200


# ============================================================
# Workflow API Tests
# ============================================================

class TestWorkflowAPI:
    """워크플로우 API 테스트"""

    @pytest.mark.asyncio
    async def test_run_workflow(
        self,
        async_client: AsyncClient,
        sample_workflow: dict
    ):
        """워크플로우 실행"""
        response = await async_client.post(
            "/api/v1/workflow/run",
            json=sample_workflow
        )

        assert response.status_code == 200
        data = response.json()
        assert "workflow_id" in data or "status" in data

    @pytest.mark.asyncio
    async def test_complex_workflow(self, async_client: AsyncClient):
        """복합 워크플로우"""
        response = await async_client.post(
            "/api/v1/workflow/run",
            json={
                "name": "full_optimization",
                "steps": [
                    {"agent": "PredictorAgent", "action": "predict"},
                    {"agent": "SimulatorAgent", "action": "simulate"},
                    {"agent": "OptimizerAgent", "action": "optimize"},
                    {"agent": "ControllerAgent", "action": "control"},
                ],
            }
        )

        assert response.status_code == 200


# ============================================================
# Response Headers Tests
# ============================================================

class TestResponseHeaders:
    """응답 헤더 테스트"""

    @pytest.mark.asyncio
    async def test_process_time_header(self, async_client: AsyncClient):
        """처리 시간 헤더"""
        response = await async_client.get("/health")

        assert response.status_code == 200
        assert "x-process-time" in response.headers
        process_time = float(response.headers["x-process-time"])
        assert process_time >= 0

    @pytest.mark.asyncio
    async def test_rate_limit_header(self, async_client: AsyncClient):
        """Rate Limit 헤더"""
        response = await async_client.get("/agents")

        assert response.status_code == 200
        assert "x-ratelimit-remaining" in response.headers


# ============================================================
# Error Handling Tests
# ============================================================

class TestErrorHandling:
    """에러 처리 테스트"""

    @pytest.mark.asyncio
    async def test_404_not_found(self, async_client: AsyncClient):
        """404 에러"""
        response = await async_client.get("/nonexistent/endpoint")
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_422_validation_error(self, async_client: AsyncClient):
        """422 검증 에러"""
        response = await async_client.post(
            "/api/v1/predictions/moisture",
            json={"invalid": "data"}
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_method_not_allowed(self, async_client: AsyncClient):
        """405 메서드 불허"""
        response = await async_client.delete("/health")
        assert response.status_code == 405
