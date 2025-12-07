# =============================================================================
# GraphQL DataLoaders - N+1 문제 해결
# =============================================================================

from dataclasses import dataclass
from typing import Any
from strawberry.dataloader import DataLoader


async def load_sensor_history(keys: list[tuple]) -> list:
    """센서 히스토리 배치 로딩"""
    from ..resolvers.sensor_resolver import get_sensor_history

    results = []
    for sensor_id, hours, interval in keys:
        history = await get_sensor_history(sensor_id, hours, interval)
        results.append(history)
    return results


async def load_batch_details(keys: list[str]) -> list:
    """배치 상세 배치 로딩"""
    # 실제로는 DB에서 배치 조회
    from datetime import datetime, timedelta
    import random

    results = []
    for batch_id in keys:
        results.append({
            "id": batch_id,
            "status": "completed",
            "energy": random.uniform(80, 120)
        })
    return results


@dataclass
class DataLoaderContext:
    """GraphQL 컨텍스트에 포함될 DataLoader들"""

    def __post_init__(self):
        self.sensor_history_loader = DataLoader(load_fn=load_sensor_history)
        self.batch_details_loader = DataLoader(load_fn=load_batch_details)
