"""
에이전트 베이스 클래스

모든 전문 에이전트의 공통 인터페이스와 기능을 정의합니다.

References:
- Multi-Agent System Design Patterns
- KAIST AI Lab Agent Framework
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Type, TypeVar
from loguru import logger
import asyncio
import json


class AgentStatus(Enum):
    """에이전트 상태"""
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    ERROR = "error"
    COMPLETED = "completed"


class MessageType(Enum):
    """메시지 타입"""
    COMMAND = "command"
    QUERY = "query"
    RESPONSE = "response"
    EVENT = "event"
    ERROR = "error"


@dataclass
class AgentMessage:
    """에이전트 간 통신 메시지"""
    id: str
    sender: str
    receiver: str
    type: MessageType
    content: Dict[str, Any]
    timestamp: datetime = field(default_factory=datetime.now)
    correlation_id: Optional[str] = None

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "sender": self.sender,
            "receiver": self.receiver,
            "type": self.type.value,
            "content": self.content,
            "timestamp": self.timestamp.isoformat(),
            "correlation_id": self.correlation_id,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "AgentMessage":
        return cls(
            id=data["id"],
            sender=data["sender"],
            receiver=data["receiver"],
            type=MessageType(data["type"]),
            content=data["content"],
            timestamp=datetime.fromisoformat(data["timestamp"]),
            correlation_id=data.get("correlation_id"),
        )


@dataclass
class AgentConfig:
    """에이전트 설정"""
    name: str
    description: str
    version: str = "1.0.0"
    enabled: bool = True
    priority: int = 5  # 1-10, 높을수록 우선순위 높음
    max_retries: int = 3
    timeout_seconds: float = 30.0
    dependencies: List[str] = field(default_factory=list)
    capabilities: List[str] = field(default_factory=list)
    parameters: Dict[str, Any] = field(default_factory=dict)


class BaseAgent(ABC):
    """
    에이전트 베이스 클래스

    모든 전문 에이전트가 상속받아야 하는 추상 클래스
    """

    def __init__(self, config: AgentConfig):
        self.config = config
        self.status = AgentStatus.IDLE
        self._message_queue: asyncio.Queue[AgentMessage] = asyncio.Queue()
        self._results: List[Dict] = []
        self._start_time: Optional[datetime] = None
        self._error: Optional[Exception] = None

        logger.info(f"Agent '{config.name}' initialized (v{config.version})")

    @property
    def name(self) -> str:
        return self.config.name

    @property
    def is_running(self) -> bool:
        return self.status == AgentStatus.RUNNING

    @abstractmethod
    async def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        에이전트 핵심 로직 실행

        Args:
            context: 실행 컨텍스트 (입력 데이터, 설정 등)

        Returns:
            실행 결과
        """
        pass

    @abstractmethod
    def validate_input(self, context: Dict[str, Any]) -> bool:
        """입력 데이터 검증"""
        pass

    async def run(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        에이전트 실행 (래퍼)

        입력 검증, 실행, 오류 처리를 포함
        """
        self._start_time = datetime.now()
        self.status = AgentStatus.RUNNING
        self._error = None

        try:
            # 입력 검증
            if not self.validate_input(context):
                raise ValueError(f"Invalid input for agent '{self.name}'")

            # 실행
            result = await self._execute_with_retry(context)

            self.status = AgentStatus.COMPLETED
            self._results.append(result)

            logger.info(
                f"Agent '{self.name}' completed in "
                f"{(datetime.now() - self._start_time).total_seconds():.2f}s"
            )

            return result

        except Exception as e:
            self.status = AgentStatus.ERROR
            self._error = e
            logger.error(f"Agent '{self.name}' failed: {e}")
            raise

    async def _execute_with_retry(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """재시도 로직 포함 실행"""
        last_error = None

        for attempt in range(self.config.max_retries):
            try:
                result = await asyncio.wait_for(
                    self.execute(context),
                    timeout=self.config.timeout_seconds
                )
                return result

            except asyncio.TimeoutError:
                last_error = TimeoutError(
                    f"Agent '{self.name}' timed out after "
                    f"{self.config.timeout_seconds}s"
                )
                logger.warning(f"Attempt {attempt + 1} timed out")

            except Exception as e:
                last_error = e
                logger.warning(f"Attempt {attempt + 1} failed: {e}")

            if attempt < self.config.max_retries - 1:
                await asyncio.sleep(2 ** attempt)  # Exponential backoff

        raise last_error

    async def send_message(self, message: AgentMessage):
        """다른 에이전트에게 메시지 전송"""
        # 실제 구현에서는 메시지 브로커 사용
        await self._message_queue.put(message)

    async def receive_message(self) -> AgentMessage:
        """메시지 수신"""
        return await self._message_queue.get()

    def get_status_report(self) -> Dict:
        """상태 보고서 생성"""
        return {
            "name": self.name,
            "status": self.status.value,
            "version": self.config.version,
            "start_time": self._start_time.isoformat() if self._start_time else None,
            "results_count": len(self._results),
            "error": str(self._error) if self._error else None,
        }

    def pause(self):
        """에이전트 일시정지"""
        if self.status == AgentStatus.RUNNING:
            self.status = AgentStatus.PAUSED
            logger.info(f"Agent '{self.name}' paused")

    def resume(self):
        """에이전트 재개"""
        if self.status == AgentStatus.PAUSED:
            self.status = AgentStatus.RUNNING
            logger.info(f"Agent '{self.name}' resumed")

    def reset(self):
        """에이전트 초기화"""
        self.status = AgentStatus.IDLE
        self._results.clear()
        self._start_time = None
        self._error = None
        logger.info(f"Agent '{self.name}' reset")


T = TypeVar('T', bound=BaseAgent)


class AgentRegistry:
    """
    에이전트 레지스트리

    에이전트 등록, 조회, 관리
    """

    _instance: Optional["AgentRegistry"] = None
    _agents: Dict[str, BaseAgent] = {}

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._agents = {}
        return cls._instance

    @classmethod
    def register(cls, agent: BaseAgent):
        """에이전트 등록"""
        if agent.name in cls._agents:
            logger.warning(f"Agent '{agent.name}' already registered, overwriting")
        cls._agents[agent.name] = agent
        logger.info(f"Agent '{agent.name}' registered")

    @classmethod
    def get(cls, name: str) -> Optional[BaseAgent]:
        """에이전트 조회"""
        return cls._agents.get(name)

    @classmethod
    def get_all(cls) -> Dict[str, BaseAgent]:
        """모든 에이전트 조회"""
        return cls._agents.copy()

    @classmethod
    def unregister(cls, name: str):
        """에이전트 등록 해제"""
        if name in cls._agents:
            del cls._agents[name]
            logger.info(f"Agent '{name}' unregistered")

    @classmethod
    def clear(cls):
        """모든 에이전트 제거"""
        cls._agents.clear()
        logger.info("All agents cleared")


class AgentOrchestrator:
    """
    에이전트 오케스트레이터

    다중 에이전트 협업 및 워크플로우 관리
    """

    def __init__(self):
        self.registry = AgentRegistry()
        self._running_tasks: Dict[str, asyncio.Task] = {}

    async def run_agent(
        self,
        agent_name: str,
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """단일 에이전트 실행"""
        agent = self.registry.get(agent_name)
        if not agent:
            raise ValueError(f"Agent '{agent_name}' not found")

        return await agent.run(context)

    async def run_pipeline(
        self,
        agent_names: List[str],
        initial_context: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        순차적 파이프라인 실행

        이전 에이전트의 결과가 다음 에이전트의 입력이 됨
        """
        results = []
        context = initial_context.copy()

        for name in agent_names:
            result = await self.run_agent(name, context)
            results.append(result)
            context = {**context, **result}

        return results

    async def run_parallel(
        self,
        agent_names: List[str],
        context: Dict[str, Any]
    ) -> Dict[str, Dict[str, Any]]:
        """
        병렬 실행

        모든 에이전트가 동시에 실행
        """
        tasks = {
            name: asyncio.create_task(self.run_agent(name, context))
            for name in agent_names
        }

        results = {}
        for name, task in tasks.items():
            try:
                results[name] = await task
            except Exception as e:
                results[name] = {"error": str(e)}

        return results

    async def run_workflow(
        self,
        workflow: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        복합 워크플로우 실행

        workflow 예시:
        {
            "stages": [
                {"type": "parallel", "agents": ["agent1", "agent2"]},
                {"type": "sequential", "agents": ["agent3"]},
            ],
            "context": {...}
        }
        """
        context = workflow.get("context", {})
        all_results = {}

        for stage in workflow.get("stages", []):
            stage_type = stage.get("type", "sequential")
            agents = stage.get("agents", [])

            if stage_type == "parallel":
                results = await self.run_parallel(agents, context)
            else:
                results = await self.run_pipeline(agents, context)

            all_results[f"stage_{len(all_results)}"] = results
            # 결과를 다음 스테이지 컨텍스트에 추가
            if isinstance(results, dict):
                context.update(results)

        return all_results

    def get_status(self) -> Dict:
        """전체 상태 조회"""
        agents = self.registry.get_all()
        return {
            "total_agents": len(agents),
            "agents": {
                name: agent.get_status_report()
                for name, agent in agents.items()
            },
            "running_tasks": list(self._running_tasks.keys()),
        }


# 타입 힌트용
AgentType = Type[BaseAgent]
