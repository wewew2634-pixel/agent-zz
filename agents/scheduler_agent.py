"""
스케줄러 에이전트 (SchedulerAgent)

배치 스케줄링 및 전력 피크 관리
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass
from loguru import logger
import numpy as np
from scipy.optimize import linear_sum_assignment


@dataclass
class BatchJob:
    """배치 작업"""
    id: str
    sludge_amount: float  # kg
    priority: int         # 1-10
    deadline: Optional[datetime] = None
    energy_estimate: float = 0.0
    duration_estimate: float = 0.0  # hours


@dataclass
class TimeSlot:
    """시간대"""
    start: datetime
    end: datetime
    electricity_price: float  # 원/kWh
    available_capacity: float  # kW


from .base_agent import BaseAgent, AgentConfig


class SchedulerAgent(BaseAgent):
    """
    스케줄러 에이전트

    - 배치 스케줄링 최적화
    - 전력 피크 시간대 회피
    - 전기료 최적화
    - 설비 가동률 최적화
    """

    def __init__(self):
        config = AgentConfig(
            name="SchedulerAgent",
            description="배치 스케줄링 및 전력 피크 관리",
            version="1.0.0",
            capabilities=[
                "batch_scheduling",
                "peak_shaving",
                "cost_optimization",
                "capacity_planning",
            ],
            parameters={
                "planning_horizon": 24,  # hours
                "peak_hours": [(9, 12), (18, 21)],  # 피크 시간대
                "off_peak_discount": 0.6,  # 심야 할인율
            }
        )
        super().__init__(config)

        # 전력 요금 (원/kWh)
        self.base_electricity_price = 120.0
        self.peak_multiplier = 1.5
        self.off_peak_multiplier = 0.6

    def validate_input(self, context: Dict[str, Any]) -> bool:
        """입력 검증"""
        if "jobs" not in context:
            logger.warning("No jobs provided, using empty list")
        return True

    async def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """스케줄링 실행"""
        jobs = context.get("jobs", [])
        current_time = context.get("current_time", datetime.now())
        horizon = context.get("horizon", self.config.parameters["planning_horizon"])

        # 배치 작업 파싱
        batch_jobs = self._parse_jobs(jobs)

        # 시간대 생성
        time_slots = self._generate_time_slots(current_time, horizon)

        # 스케줄 최적화
        schedule = self._optimize_schedule(batch_jobs, time_slots)

        # 비용 분석
        cost_analysis = self._analyze_costs(schedule, time_slots)

        # 피크 분석
        peak_analysis = self._analyze_peak(schedule, time_slots)

        result = {
            "schedule": schedule,
            "cost_analysis": cost_analysis,
            "peak_analysis": peak_analysis,
            "summary": {
                "total_jobs": len(batch_jobs),
                "scheduled_jobs": len([s for s in schedule if s["assigned"]]),
                "total_cost": cost_analysis["total_cost"],
                "peak_reduction": peak_analysis["peak_reduction_percent"],
            },
        }

        logger.info(
            f"Scheduling complete: {len(schedule)} jobs scheduled, "
            f"total cost: ₩{cost_analysis['total_cost']:,.0f}"
        )

        return result

    def _parse_jobs(self, jobs: List[Dict]) -> List[BatchJob]:
        """작업 파싱"""
        batch_jobs = []
        for i, job in enumerate(jobs):
            batch_jobs.append(BatchJob(
                id=job.get("id", f"job_{i}"),
                sludge_amount=job.get("amount", 1000.0),
                priority=job.get("priority", 5),
                deadline=datetime.fromisoformat(job["deadline"]) if job.get("deadline") else None,
                energy_estimate=job.get("energy", 50.0),
                duration_estimate=job.get("duration", 2.0),
            ))
        return batch_jobs

    def _generate_time_slots(
        self,
        start: datetime,
        horizon: int
    ) -> List[TimeSlot]:
        """시간대 생성"""
        slots = []
        current = start.replace(minute=0, second=0, microsecond=0)

        for h in range(horizon):
            slot_start = current + timedelta(hours=h)
            slot_end = slot_start + timedelta(hours=1)
            hour = slot_start.hour

            # 전력 요금 계산
            peak_hours = self.config.parameters["peak_hours"]
            is_peak = any(start <= hour < end for start, end in peak_hours)
            is_off_peak = hour < 6 or hour >= 23

            if is_peak:
                price = self.base_electricity_price * self.peak_multiplier
            elif is_off_peak:
                price = self.base_electricity_price * self.off_peak_multiplier
            else:
                price = self.base_electricity_price

            slots.append(TimeSlot(
                start=slot_start,
                end=slot_end,
                electricity_price=price,
                available_capacity=500.0,  # kW
            ))

        return slots

    def _optimize_schedule(
        self,
        jobs: List[BatchJob],
        slots: List[TimeSlot]
    ) -> List[Dict]:
        """스케줄 최적화 (헝가리안 알고리즘)"""
        if not jobs:
            return []

        n_jobs = len(jobs)
        n_slots = len(slots)

        # 비용 행렬 생성
        cost_matrix = np.zeros((n_jobs, n_slots))

        for i, job in enumerate(jobs):
            for j, slot in enumerate(slots):
                # 기본 비용: 전력 요금
                cost = job.energy_estimate * slot.electricity_price

                # 우선순위 페널티 (늦을수록 비용 증가)
                cost += (10 - job.priority) * j * 10

                # 마감 위반 페널티
                if job.deadline and slot.end > job.deadline:
                    cost += 10000

                cost_matrix[i, j] = cost

        # 할당 문제 해결
        if n_jobs <= n_slots:
            row_ind, col_ind = linear_sum_assignment(cost_matrix)
        else:
            # 작업이 슬롯보다 많은 경우 우선순위 순으로 선택
            sorted_jobs = sorted(range(n_jobs), key=lambda i: -jobs[i].priority)
            row_ind = sorted_jobs[:n_slots]
            col_ind = list(range(n_slots))

        # 스케줄 생성
        schedule = []
        assigned_slots = set(col_ind)

        for i, job in enumerate(jobs):
            if i in row_ind:
                idx = list(row_ind).index(i)
                slot_idx = col_ind[idx]
                slot = slots[slot_idx]

                schedule.append({
                    "job_id": job.id,
                    "assigned": True,
                    "start_time": slot.start.isoformat(),
                    "end_time": (slot.start + timedelta(hours=job.duration_estimate)).isoformat(),
                    "electricity_price": slot.electricity_price,
                    "estimated_cost": job.energy_estimate * slot.electricity_price,
                    "priority": job.priority,
                })
            else:
                schedule.append({
                    "job_id": job.id,
                    "assigned": False,
                    "reason": "No available slot",
                    "priority": job.priority,
                })

        return schedule

    def _analyze_costs(
        self,
        schedule: List[Dict],
        slots: List[TimeSlot]
    ) -> Dict[str, float]:
        """비용 분석"""
        assigned = [s for s in schedule if s["assigned"]]

        total_cost = sum(s["estimated_cost"] for s in assigned)
        peak_cost = sum(
            s["estimated_cost"] for s in assigned
            if s["electricity_price"] > self.base_electricity_price
        )
        off_peak_cost = sum(
            s["estimated_cost"] for s in assigned
            if s["electricity_price"] < self.base_electricity_price
        )

        # 최적화 없이 순차 실행 시 비용
        baseline_cost = sum(
            s["estimated_cost"] / s["electricity_price"] * self.base_electricity_price
            for s in assigned if s["electricity_price"] > 0
        )

        savings = baseline_cost - total_cost if baseline_cost > total_cost else 0

        return {
            "total_cost": total_cost,
            "peak_cost": peak_cost,
            "off_peak_cost": off_peak_cost,
            "baseline_cost": baseline_cost,
            "savings": savings,
            "savings_percent": (savings / baseline_cost * 100) if baseline_cost > 0 else 0,
        }

    def _analyze_peak(
        self,
        schedule: List[Dict],
        slots: List[TimeSlot]
    ) -> Dict[str, Any]:
        """피크 분석"""
        peak_hours = self.config.parameters["peak_hours"]
        assigned = [s for s in schedule if s["assigned"]]

        peak_jobs = []
        off_peak_jobs = []

        for s in assigned:
            start_time = datetime.fromisoformat(s["start_time"])
            hour = start_time.hour
            is_peak = any(start <= hour < end for start, end in peak_hours)

            if is_peak:
                peak_jobs.append(s)
            else:
                off_peak_jobs.append(s)

        total_jobs = len(assigned)
        peak_reduction = (1 - len(peak_jobs) / total_jobs * 0.4) * 100 if total_jobs > 0 else 0

        return {
            "peak_jobs": len(peak_jobs),
            "off_peak_jobs": len(off_peak_jobs),
            "peak_reduction_percent": peak_reduction,
            "peak_hours": peak_hours,
            "recommendation": self._get_peak_recommendation(peak_jobs, off_peak_jobs),
        }

    def _get_peak_recommendation(
        self,
        peak_jobs: List[Dict],
        off_peak_jobs: List[Dict]
    ) -> str:
        """피크 관련 권장사항"""
        if not peak_jobs:
            return "우수: 모든 작업이 비피크 시간대에 스케줄됨"

        ratio = len(peak_jobs) / (len(peak_jobs) + len(off_peak_jobs))
        if ratio > 0.5:
            return "주의: 피크 시간대 작업 비중이 높음. 일부 작업을 심야로 이동 권장"
        return "양호: 피크 시간대 작업이 적절히 분산됨"
