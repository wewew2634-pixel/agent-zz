"""
에이전트 시스템 테스트

8개 전문 에이전트 유닛 테스트
"""

import pytest
import asyncio
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))

from agents import (
    BaseAgent,
    AgentConfig,
    AgentStatus,
    AgentRegistry,
    AgentOrchestrator,
    PredictorAgent,
    ControllerAgent,
    MonitorAgent,
    OptimizerAgent,
    SimulatorAgent,
    SchedulerAgent,
    MaintenanceAgent,
    ReportAgent,
)


class TestAgentConfig:
    """에이전트 설정 테스트"""

    def test_config_creation(self):
        """설정 생성 테스트"""
        config = AgentConfig(
            name="TestAgent",
            description="Test description",
            version="1.0.0",
            capabilities=["test"],
        )

        assert config.name == "TestAgent"
        assert config.version == "1.0.0"
        assert "test" in config.capabilities


class TestAgentRegistry:
    """에이전트 레지스트리 테스트"""

    @pytest.fixture(autouse=True)
    def cleanup(self):
        """테스트 후 정리"""
        yield
        AgentRegistry.clear()

    def test_register_agent(self):
        """에이전트 등록 테스트"""
        agent = OptimizerAgent()
        AgentRegistry.register(agent)

        assert AgentRegistry.get("OptimizerAgent") is not None

    def test_get_all_agents(self):
        """전체 에이전트 조회 테스트"""
        agent1 = OptimizerAgent()
        agent2 = SimulatorAgent()

        AgentRegistry.register(agent1)
        AgentRegistry.register(agent2)

        all_agents = AgentRegistry.get_all()

        assert len(all_agents) == 2


class TestPredictorAgent:
    """예측 에이전트 테스트"""

    @pytest.fixture
    def agent(self):
        return PredictorAgent(device="cpu")

    def test_agent_init(self, agent):
        """에이전트 초기화 테스트"""
        assert agent.name == "PredictorAgent"
        assert "moisture_prediction" in agent.config.capabilities

    def test_validate_input(self, agent):
        """입력 검증 테스트"""
        valid_context = {"sensor_data": [[1.0] * 12] * 24}
        invalid_context = {}

        assert agent.validate_input(valid_context) is True
        assert agent.validate_input(invalid_context) is False

    @pytest.mark.asyncio
    async def test_execute(self, agent):
        """실행 테스트"""
        context = {
            "sensor_data": [[80, 25, 200, 250, 1500, 500, 20, 60, 50, 80, 50, 100]] * 24,
            "prediction_horizon": 6,
        }

        result = await agent.run(context)

        assert "current_moisture" in result
        assert "future_moisture" in result
        assert len(result["future_moisture"]) == 6


class TestControllerAgent:
    """제어 에이전트 테스트"""

    @pytest.fixture
    def agent(self):
        return ControllerAgent(device="cpu")

    @pytest.mark.asyncio
    async def test_execute(self, agent):
        """실행 테스트"""
        context = {
            "current_state": [80, 25, 200, 250, 1500, 500, 20, 60, 50, 80, 50, 100, 200, 250, 1500, 500],
            "target_moisture": 10.0,
        }

        result = await agent.run(context)

        assert "recommended_controls" in result
        assert "dryer_temp" in result["recommended_controls"]
        assert "estimated_energy_kwh" in result


class TestMonitorAgent:
    """모니터링 에이전트 테스트"""

    @pytest.fixture
    def agent(self):
        return MonitorAgent(device="cpu")

    @pytest.mark.asyncio
    async def test_execute(self, agent):
        """실행 테스트"""
        context = {
            "sensor_data": [80, 25, 200, 250, 1500, 500, 20, 60, 50, 80, 50, 100],
        }

        result = await agent.run(context)

        assert "status" in result
        assert "is_anomaly" in result
        assert "recommendations" in result


class TestOptimizerAgent:
    """최적화 에이전트 테스트"""

    @pytest.fixture
    def agent(self):
        return OptimizerAgent()

    @pytest.mark.asyncio
    async def test_execute(self, agent):
        """실행 테스트"""
        context = {
            "target_moisture": 10.0,
            "max_energy": 500.0,
        }

        result = await agent.run(context)

        assert "optimal_controls" in result
        assert "objective_value" in result
        assert "performance" in result


class TestSimulatorAgent:
    """시뮬레이터 에이전트 테스트"""

    @pytest.fixture
    def agent(self):
        return SimulatorAgent()

    @pytest.mark.asyncio
    async def test_execute(self, agent):
        """실행 테스트"""
        context = {
            "initial_conditions": {"moisture": 80.0, "temperature": 20.0, "mass": 1000.0},
            "controls": {"dryer_temp": 200.0, "hot_air_temp": 250.0, "air_flow": 1500.0, "feed_rate": 500.0},
            "horizon": 60,
        }

        result = await agent.run(context)

        assert "trajectory" in result
        assert "kpis" in result
        assert len(result["trajectory"]) > 0


class TestSchedulerAgent:
    """스케줄러 에이전트 테스트"""

    @pytest.fixture
    def agent(self):
        return SchedulerAgent()

    @pytest.mark.asyncio
    async def test_execute(self, agent):
        """실행 테스트"""
        context = {
            "jobs": [
                {"id": "job1", "amount": 1000, "priority": 8},
                {"id": "job2", "amount": 1500, "priority": 5},
            ],
            "horizon": 24,
        }

        result = await agent.run(context)

        assert "schedule" in result
        assert "cost_analysis" in result
        assert "peak_analysis" in result


class TestMaintenanceAgent:
    """유지보수 에이전트 테스트"""

    @pytest.fixture
    def agent(self):
        return MaintenanceAgent()

    @pytest.mark.asyncio
    async def test_execute(self, agent):
        """실행 테스트"""
        context = {}

        result = await agent.run(context)

        assert "equipment_status" in result
        assert "health_scores" in result
        assert "rul_predictions" in result
        assert "maintenance_schedule" in result


class TestReportAgent:
    """리포팅 에이전트 테스트"""

    @pytest.fixture
    def agent(self):
        return ReportAgent()

    @pytest.mark.asyncio
    async def test_execute(self, agent):
        """실행 테스트"""
        context = {
            "report_type": "daily",
            "format": "json",
        }

        result = await agent.run(context)

        assert "summary" in result
        assert "kpis" in result
        assert "recommendations" in result

    @pytest.mark.asyncio
    async def test_markdown_format(self, agent):
        """Markdown 포맷 테스트"""
        context = {
            "report_type": "daily",
            "format": "markdown",
        }

        result = await agent.run(context)

        assert "formatted" in result
        assert "#" in result["formatted"]


class TestAgentOrchestrator:
    """에이전트 오케스트레이터 테스트"""

    @pytest.fixture
    def orchestrator(self):
        orch = AgentOrchestrator()

        # 에이전트 등록
        AgentRegistry.register(OptimizerAgent())
        AgentRegistry.register(SimulatorAgent())
        AgentRegistry.register(ReportAgent())

        return orch

    @pytest.fixture(autouse=True)
    def cleanup(self):
        yield
        AgentRegistry.clear()

    @pytest.mark.asyncio
    async def test_run_single_agent(self, orchestrator):
        """단일 에이전트 실행 테스트"""
        result = await orchestrator.run_agent("OptimizerAgent", {})

        assert result is not None

    @pytest.mark.asyncio
    async def test_run_parallel(self, orchestrator):
        """병렬 실행 테스트"""
        results = await orchestrator.run_parallel(
            ["OptimizerAgent", "SimulatorAgent"],
            {"initial_conditions": {"moisture": 80.0}}
        )

        assert "OptimizerAgent" in results
        assert "SimulatorAgent" in results

    def test_get_status(self, orchestrator):
        """상태 조회 테스트"""
        status = orchestrator.get_status()

        assert "total_agents" in status
        assert "agents" in status


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
