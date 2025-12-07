"""
Workflow E2E Tests

전체 워크플로우 시나리오 테스트를 수행합니다.
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient


# ============================================================
# Full Pipeline Tests
# ============================================================

class TestFullPipeline:
    """전체 파이프라인 테스트"""

    @pytest.mark.asyncio
    async def test_prediction_to_control_pipeline(
        self,
        async_client: AsyncClient,
        sample_prediction_request: dict
    ):
        """예측 → 제어 파이프라인"""
        # 1. 예측 수행
        pred_response = await async_client.post(
            "/api/v1/predictions/moisture",
            json=sample_prediction_request
        )
        assert pred_response.status_code == 200
        pred_data = pred_response.json()

        # 2. 예측 결과를 기반으로 제어 최적화
        current_moisture = pred_data["current_moisture"]
        control_response = await async_client.post(
            "/api/v1/control/optimize",
            json={
                "current_state": [current_moisture] + [0.0] * 15,
                "target_moisture": 10.0,
                "deterministic": True,
            }
        )
        assert control_response.status_code == 200
        control_data = control_response.json()

        # 3. 결과 검증
        assert "recommended_controls" in control_data
        assert control_data["estimated_energy_kwh"] > 0

    @pytest.mark.asyncio
    async def test_monitoring_to_alert_pipeline(
        self,
        async_client: AsyncClient,
        sample_monitor_request: dict
    ):
        """모니터링 → 알림 파이프라인"""
        # 1. 이상 탐지
        monitor_response = await async_client.post(
            "/api/v1/monitoring/detect",
            json=sample_monitor_request
        )
        assert monitor_response.status_code == 200
        monitor_data = monitor_response.json()

        # 2. 상태 확인
        status_response = await async_client.get("/api/v1/monitoring/status")
        assert status_response.status_code == 200

        # 3. 결과 검증
        assert "is_anomaly" in monitor_data
        assert "anomaly_score" in monitor_data

    @pytest.mark.asyncio
    async def test_simulation_to_optimization_pipeline(
        self,
        async_client: AsyncClient,
        sample_simulation_request: dict
    ):
        """시뮬레이션 → 최적화 파이프라인"""
        # 1. 시뮬레이션 실행
        sim_response = await async_client.post(
            "/api/v1/simulation/run",
            json=sample_simulation_request
        )
        assert sim_response.status_code == 200
        sim_data = sim_response.json()

        # 2. 시뮬레이션 결과를 기반으로 최적화
        opt_response = await async_client.post(
            "/api/v1/optimization/run",
            json={
                "target_moisture": 10.0,
                "max_energy": 600.0,
                "include_pareto": False,
            }
        )
        assert opt_response.status_code == 200

    @pytest.mark.asyncio
    async def test_full_daily_operation_pipeline(self, async_client: AsyncClient):
        """일일 운영 파이프라인"""
        results = {}

        # 1. 헬스 체크
        health = await async_client.get("/health")
        assert health.status_code == 200
        results["health"] = health.json()

        # 2. 에이전트 상태 확인
        agents = await async_client.get("/agents")
        assert agents.status_code == 200
        results["agents"] = agents.json()

        # 3. 현재 상태 모니터링
        monitor = await async_client.post(
            "/api/v1/monitoring/detect",
            json={"sensor_data": [45.0] * 12}
        )
        assert monitor.status_code == 200
        results["monitoring"] = monitor.json()

        # 4. 수분함량 예측
        predict = await async_client.post(
            "/api/v1/predictions/moisture",
            json={
                "sensor_data": [[1.0] * 8] * 24,
                "prediction_horizon": 24,
            }
        )
        assert predict.status_code == 200
        results["prediction"] = predict.json()

        # 5. 최적 제어값 계산
        control = await async_client.post(
            "/api/v1/control/optimize",
            json={
                "current_state": [45.0] + [0.0] * 15,
                "target_moisture": 10.0,
                "deterministic": True,
            }
        )
        assert control.status_code == 200
        results["control"] = control.json()

        # 6. 일일 리포트 생성
        report = await async_client.post(
            "/api/v1/reports/generate",
            json={"report_type": "daily", "format": "json"}
        )
        assert report.status_code == 200
        results["report"] = report.json()

        # 전체 결과 검증
        assert len(results) == 6
        assert results["health"]["status"] == "healthy"


# ============================================================
# Batch Processing Tests
# ============================================================

class TestBatchProcessing:
    """배치 처리 테스트"""

    @pytest.mark.asyncio
    async def test_batch_scheduling_workflow(self, async_client: AsyncClient):
        """배치 스케줄링 워크플로우"""
        # 1. 배치 작업 스케줄링
        schedule_response = await async_client.post(
            "/api/v1/scheduling/plan",
            json={
                "jobs": [
                    {"id": 1, "mass": 1000, "priority": 1},
                    {"id": 2, "mass": 800, "priority": 2},
                    {"id": 3, "mass": 1200, "priority": 1},
                ],
                "horizon_hours": 24,
            }
        )
        assert schedule_response.status_code == 200

        # 2. 각 배치에 대한 시뮬레이션
        sim_response = await async_client.post(
            "/api/v1/simulation/run",
            json={
                "initial_conditions": {"moisture": 80.0, "temperature": 20.0, "mass": 1000.0},
                "controls": {"dryer_temp": 200.0, "hot_air_temp": 250.0, "air_flow": 1500.0, "feed_rate": 500.0},
                "horizon": 120,
                "run_scenarios": False,
            }
        )
        assert sim_response.status_code == 200

    @pytest.mark.asyncio
    async def test_multi_batch_optimization(self, async_client: AsyncClient):
        """다중 배치 최적화"""
        import asyncio

        async def optimize_batch(batch_id: int, target: float):
            return await async_client.post(
                "/api/v1/optimization/run",
                json={
                    "target_moisture": target,
                    "max_energy": 500.0,
                    "include_pareto": False,
                }
            )

        # 동시에 여러 배치 최적화
        tasks = [
            optimize_batch(1, 10.0),
            optimize_batch(2, 15.0),
            optimize_batch(3, 12.0),
        ]
        responses = await asyncio.gather(*tasks)

        for response in responses:
            assert response.status_code == 200


# ============================================================
# Maintenance Workflow Tests
# ============================================================

class TestMaintenanceWorkflow:
    """유지보수 워크플로우 테스트"""

    @pytest.mark.asyncio
    async def test_predictive_maintenance_workflow(self, async_client: AsyncClient):
        """예지보전 워크플로우"""
        # 1. 모니터링으로 이상 감지
        monitor = await async_client.post(
            "/api/v1/monitoring/detect",
            json={"sensor_data": [45.0] * 12}
        )
        assert monitor.status_code == 200

        # 2. 유지보수 분석
        maintenance = await async_client.post("/api/v1/maintenance/analyze")
        assert maintenance.status_code == 200
        maint_data = maintenance.json()

        # 3. 결과 확인
        assert "equipment_health" in maint_data or "recommendations" in maint_data

    @pytest.mark.asyncio
    async def test_equipment_health_tracking(self, async_client: AsyncClient):
        """장비 상태 추적"""
        health_records = []

        for _ in range(3):
            response = await async_client.post("/api/v1/maintenance/analyze")
            assert response.status_code == 200
            health_records.append(response.json())

        # 모든 기록 확인
        assert len(health_records) == 3


# ============================================================
# Reporting Workflow Tests
# ============================================================

class TestReportingWorkflow:
    """리포팅 워크플로우 테스트"""

    @pytest.mark.asyncio
    async def test_multi_report_generation(self, async_client: AsyncClient):
        """다중 리포트 생성"""
        report_types = ["daily", "weekly"]
        reports = {}

        for rtype in report_types:
            response = await async_client.post(
                "/api/v1/reports/generate",
                json={"report_type": rtype, "format": "json"}
            )
            assert response.status_code == 200
            reports[rtype] = response.json()

        assert len(reports) == 2

    @pytest.mark.asyncio
    async def test_data_collection_to_report_pipeline(self, async_client: AsyncClient):
        """데이터 수집 → 리포트 파이프라인"""
        # 1. 여러 데이터 수집
        for _ in range(5):
            await async_client.post(
                "/api/v1/predictions/moisture",
                json={
                    "sensor_data": [[1.0] * 8] * 24,
                    "prediction_horizon": 24,
                }
            )

        # 2. 리포트 생성
        report = await async_client.post(
            "/api/v1/reports/generate",
            json={"report_type": "daily", "format": "json"}
        )
        assert report.status_code == 200


# ============================================================
# Complex Workflow Tests
# ============================================================

class TestComplexWorkflow:
    """복합 워크플로우 테스트"""

    @pytest.mark.asyncio
    async def test_workflow_api(self, async_client: AsyncClient, sample_workflow: dict):
        """워크플로우 API"""
        response = await async_client.post(
            "/api/v1/workflow/run",
            json=sample_workflow
        )
        assert response.status_code == 200
        data = response.json()
        assert "workflow_id" in data or "status" in data

    @pytest.mark.asyncio
    async def test_multi_agent_workflow(self, async_client: AsyncClient):
        """멀티 에이전트 워크플로우"""
        workflow = {
            "name": "multi_agent_optimization",
            "steps": [
                {"agent": "PredictorAgent", "action": "predict"},
                {"agent": "MonitorAgent", "action": "detect"},
                {"agent": "SimulatorAgent", "action": "simulate"},
                {"agent": "OptimizerAgent", "action": "optimize"},
                {"agent": "ControllerAgent", "action": "control"},
                {"agent": "ReportAgent", "action": "report"},
            ],
        }

        response = await async_client.post("/api/v1/workflow/run", json=workflow)
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_conditional_workflow(self, async_client: AsyncClient):
        """조건부 워크플로우"""
        # 1. 모니터링 결과에 따라 다른 워크플로우 실행
        monitor = await async_client.post(
            "/api/v1/monitoring/detect",
            json={"sensor_data": [45.0] * 12}
        )
        monitor_data = monitor.json()

        if monitor_data.get("is_anomaly"):
            # 이상 감지 시 유지보수 분석
            await async_client.post("/api/v1/maintenance/analyze")
        else:
            # 정상 시 최적화 실행
            await async_client.post(
                "/api/v1/optimization/run",
                json={
                    "target_moisture": 10.0,
                    "max_energy": 500.0,
                    "include_pareto": False,
                }
            )


# ============================================================
# Edge Case Workflow Tests
# ============================================================

class TestEdgeCaseWorkflows:
    """엣지 케이스 워크플로우 테스트"""

    @pytest.mark.asyncio
    async def test_empty_input_handling(self, async_client: AsyncClient):
        """빈 입력 처리"""
        # 빈 스케줄
        response = await async_client.post(
            "/api/v1/scheduling/plan",
            json={"jobs": [], "horizon_hours": 24}
        )
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_extreme_values_handling(self, async_client: AsyncClient):
        """극단값 처리"""
        # 매우 높은 수분함량
        response = await async_client.post(
            "/api/v1/control/optimize",
            json={
                "current_state": [95.0] + [0.0] * 15,
                "target_moisture": 5.0,
                "deterministic": True,
            }
        )
        # 검증 에러 또는 안전 제어 적용
        assert response.status_code in [200, 422]

    @pytest.mark.asyncio
    async def test_rapid_sequential_requests(self, async_client: AsyncClient):
        """빠른 연속 요청"""
        for i in range(20):
            response = await async_client.get("/health")
            assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_mixed_workload(self, async_client: AsyncClient):
        """혼합 부하"""
        import asyncio

        async def prediction_request():
            return await async_client.post(
                "/api/v1/predictions/moisture",
                json={"sensor_data": [[1.0] * 8] * 24, "prediction_horizon": 24}
            )

        async def control_request():
            return await async_client.post(
                "/api/v1/control/optimize",
                json={"current_state": [45.0] + [0.0] * 15, "target_moisture": 10.0, "deterministic": True}
            )

        async def monitor_request():
            return await async_client.post(
                "/api/v1/monitoring/detect",
                json={"sensor_data": [45.0] * 12}
            )

        # 혼합된 요청 동시 실행
        tasks = [
            prediction_request(),
            control_request(),
            monitor_request(),
            prediction_request(),
            control_request(),
        ]
        responses = await asyncio.gather(*tasks)

        for response in responses:
            assert response.status_code == 200


# ============================================================
# Performance Workflow Tests
# ============================================================

class TestPerformanceWorkflows:
    """성능 워크플로우 테스트"""

    @pytest.mark.asyncio
    async def test_response_time_consistency(self, async_client: AsyncClient):
        """응답 시간 일관성"""
        import time

        response_times = []

        for _ in range(10):
            start = time.time()
            response = await async_client.get("/health")
            elapsed = time.time() - start
            response_times.append(elapsed)
            assert response.status_code == 200

        avg_time = sum(response_times) / len(response_times)
        max_time = max(response_times)

        # 평균 100ms 이내, 최대 500ms 이내
        assert avg_time < 0.1
        assert max_time < 0.5

    @pytest.mark.asyncio
    async def test_concurrent_workflow_execution(self, async_client: AsyncClient):
        """동시 워크플로우 실행"""
        import asyncio

        async def run_workflow(workflow_id: int):
            return await async_client.post(
                "/api/v1/workflow/run",
                json={
                    "name": f"workflow_{workflow_id}",
                    "steps": [{"agent": "PredictorAgent", "action": "predict"}],
                }
            )

        # 동시에 5개 워크플로우 실행
        tasks = [run_workflow(i) for i in range(5)]
        responses = await asyncio.gather(*tasks)

        for response in responses:
            assert response.status_code == 200
