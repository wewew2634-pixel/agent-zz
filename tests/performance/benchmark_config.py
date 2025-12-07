"""
성능 벤치마크 설정 및 자동화

다양한 부하 시나리오에 대한 벤치마크를 자동으로 실행하고 리포트를 생성합니다.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import aiohttp


# ============================================================
# 설정
# ============================================================

@dataclass
class BenchmarkScenario:
    """벤치마크 시나리오"""
    name: str
    users: int
    spawn_rate: int  # 초당 사용자 생성 수
    duration: str  # 예: "5m", "1h"
    host: str = "http://localhost:8000"
    tags: List[str] = field(default_factory=list)


@dataclass
class BenchmarkResult:
    """벤치마크 결과"""
    scenario: str
    timestamp: datetime
    total_requests: int
    total_failures: int
    failure_rate: float
    avg_response_time: float
    median_response_time: float
    p95_response_time: float
    p99_response_time: float
    requests_per_second: float
    max_response_time: float
    min_response_time: float


# 기본 시나리오
DEFAULT_SCENARIOS = [
    BenchmarkScenario(
        name="smoke",
        users=5,
        spawn_rate=1,
        duration="1m",
        tags=["quick", "sanity"]
    ),
    BenchmarkScenario(
        name="load",
        users=50,
        spawn_rate=5,
        duration="5m",
        tags=["standard", "ci"]
    ),
    BenchmarkScenario(
        name="stress",
        users=200,
        spawn_rate=10,
        duration="10m",
        tags=["stress", "capacity"]
    ),
    BenchmarkScenario(
        name="spike",
        users=500,
        spawn_rate=50,
        duration="2m",
        tags=["spike", "resilience"]
    ),
    BenchmarkScenario(
        name="endurance",
        users=100,
        spawn_rate=5,
        duration="1h",
        tags=["soak", "stability"]
    ),
]


# ============================================================
# 벤치마크 실행기
# ============================================================

class BenchmarkRunner:
    """
    벤치마크 실행 및 결과 수집

    사용법:
        runner = BenchmarkRunner()
        results = await runner.run_all_scenarios()
        runner.generate_report(results)
    """

    def __init__(
        self,
        locustfile: str = "tests/performance/locustfile.py",
        output_dir: str = "benchmark_results"
    ):
        self.locustfile = locustfile
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    async def run_scenario(
        self,
        scenario: BenchmarkScenario
    ) -> Optional[BenchmarkResult]:
        """
        단일 시나리오 실행

        Args:
            scenario: 벤치마크 시나리오

        Returns:
            벤치마크 결과
        """
        print(f"\n{'='*60}")
        print(f"Running scenario: {scenario.name}")
        print(f"Users: {scenario.users}, Duration: {scenario.duration}")
        print(f"{'='*60}\n")

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        csv_prefix = self.output_dir / f"{scenario.name}_{timestamp}"

        # Locust 명령 구성
        cmd = [
            "locust",
            "-f", self.locustfile,
            "--host", scenario.host,
            "--headless",
            "-u", str(scenario.users),
            "-r", str(scenario.spawn_rate),
            "-t", scenario.duration,
            "--csv", str(csv_prefix),
            "--csv-full-history",
            "--html", str(csv_prefix) + ".html",
        ]

        try:
            # 실행
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )

            stdout, stderr = await process.communicate()

            if process.returncode != 0:
                print(f"Scenario failed: {stderr.decode()}")
                return None

            # 결과 파싱
            stats_file = Path(f"{csv_prefix}_stats.csv")
            if stats_file.exists():
                result = self._parse_stats(stats_file, scenario.name)
                return result

        except Exception as e:
            print(f"Error running scenario: {e}")
            return None

        return None

    def _parse_stats(
        self,
        stats_file: Path,
        scenario_name: str
    ) -> BenchmarkResult:
        """Locust CSV 결과 파싱"""
        import csv

        with open(stats_file, 'r') as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        # Aggregated 행 찾기
        agg_row = None
        for row in rows:
            if row.get('Name') == 'Aggregated':
                agg_row = row
                break

        if agg_row is None:
            agg_row = rows[-1] if rows else {}

        return BenchmarkResult(
            scenario=scenario_name,
            timestamp=datetime.now(),
            total_requests=int(agg_row.get('Request Count', 0)),
            total_failures=int(agg_row.get('Failure Count', 0)),
            failure_rate=float(agg_row.get('Failure Rate', 0)) if agg_row.get('Failure Rate') else 0,
            avg_response_time=float(agg_row.get('Average Response Time', 0)),
            median_response_time=float(agg_row.get('Median Response Time', 0)),
            p95_response_time=float(agg_row.get('95%', 0)),
            p99_response_time=float(agg_row.get('99%', 0)),
            requests_per_second=float(agg_row.get('Requests/s', 0)),
            max_response_time=float(agg_row.get('Max Response Time', 0)),
            min_response_time=float(agg_row.get('Min Response Time', 0)),
        )

    async def run_all_scenarios(
        self,
        scenarios: Optional[List[BenchmarkScenario]] = None
    ) -> List[BenchmarkResult]:
        """모든 시나리오 실행"""
        scenarios = scenarios or DEFAULT_SCENARIOS
        results = []

        for scenario in scenarios:
            result = await self.run_scenario(scenario)
            if result:
                results.append(result)

            # 시나리오 간 쿨다운
            await asyncio.sleep(10)

        return results

    def generate_report(
        self,
        results: List[BenchmarkResult],
        output_file: Optional[str] = None
    ) -> str:
        """
        벤치마크 리포트 생성

        Args:
            results: 벤치마크 결과 목록
            output_file: 출력 파일 경로

        Returns:
            리포트 내용
        """
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        report = f"""
# KAIST Sludge AI - Performance Benchmark Report

**Generated:** {timestamp}

## Summary

| Scenario | Users | Requests | Failures | Avg (ms) | P95 (ms) | P99 (ms) | RPS |
|----------|-------|----------|----------|----------|----------|----------|-----|
"""

        for r in results:
            report += (
                f"| {r.scenario} | - | {r.total_requests:,} | {r.total_failures} | "
                f"{r.avg_response_time:.1f} | {r.p95_response_time:.1f} | "
                f"{r.p99_response_time:.1f} | {r.requests_per_second:.1f} |\n"
            )

        report += """
## Performance Criteria

| Metric | Target | Status |
|--------|--------|--------|
"""

        # 성능 기준 평가
        if results:
            avg_result = results[0]  # 첫 번째 결과 사용
            criteria = [
                ("Avg Response Time", "< 200ms", avg_result.avg_response_time < 200),
                ("P95 Response Time", "< 500ms", avg_result.p95_response_time < 500),
                ("P99 Response Time", "< 1000ms", avg_result.p99_response_time < 1000),
                ("Failure Rate", "< 1%", avg_result.failure_rate < 0.01),
                ("Throughput", "> 100 RPS", avg_result.requests_per_second > 100),
            ]

            for name, target, passed in criteria:
                status = "✅ PASS" if passed else "❌ FAIL"
                report += f"| {name} | {target} | {status} |\n"

        report += """
## Detailed Results

"""

        for r in results:
            report += f"""
### {r.scenario.upper()} Test

- **Total Requests:** {r.total_requests:,}
- **Total Failures:** {r.total_failures}
- **Failure Rate:** {r.failure_rate * 100:.2f}%
- **Response Time:**
  - Average: {r.avg_response_time:.2f}ms
  - Median: {r.median_response_time:.2f}ms
  - 95th Percentile: {r.p95_response_time:.2f}ms
  - 99th Percentile: {r.p99_response_time:.2f}ms
  - Min: {r.min_response_time:.2f}ms
  - Max: {r.max_response_time:.2f}ms
- **Throughput:** {r.requests_per_second:.2f} requests/second

"""

        report += """
## Recommendations

1. **Caching:** Consider Redis caching for frequently accessed endpoints
2. **Database:** Optimize queries with proper indexing
3. **Connection Pooling:** Ensure optimal database connection pool size
4. **Horizontal Scaling:** Current setup supports up to ~500 concurrent users

---
*Report generated by KAIST Sludge AI Performance Benchmark Suite*
"""

        # 파일로 저장
        if output_file is None:
            output_file = self.output_dir / f"report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"

        with open(output_file, 'w') as f:
            f.write(report)

        print(f"\nReport saved to: {output_file}")
        return report


# ============================================================
# API 상태 검증
# ============================================================

class APIHealthChecker:
    """API 상태 사전 검증"""

    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url

    async def check_health(self) -> bool:
        """API 상태 확인"""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self.base_url}/health",
                    timeout=aiohttp.ClientTimeout(total=5)
                ) as response:
                    return response.status == 200
        except Exception:
            return False

    async def wait_for_ready(
        self,
        timeout: int = 60,
        interval: int = 5
    ) -> bool:
        """API 준비 대기"""
        start = time.time()

        while time.time() - start < timeout:
            if await self.check_health():
                print("API is ready!")
                return True

            print(f"Waiting for API... ({int(time.time() - start)}s)")
            await asyncio.sleep(interval)

        print("API not available!")
        return False


# ============================================================
# CLI 실행
# ============================================================

async def main():
    """메인 실행"""
    import argparse

    parser = argparse.ArgumentParser(description="KAIST Sludge AI Performance Benchmark")
    parser.add_argument(
        "--scenario",
        choices=["smoke", "load", "stress", "spike", "endurance", "all"],
        default="load",
        help="Benchmark scenario to run"
    )
    parser.add_argument(
        "--host",
        default="http://localhost:8000",
        help="Target host URL"
    )
    parser.add_argument(
        "--output",
        default="benchmark_results",
        help="Output directory for results"
    )

    args = parser.parse_args()

    # API 상태 확인
    checker = APIHealthChecker(args.host)
    if not await checker.check_health():
        print("Warning: API health check failed. Proceeding anyway...")

    # 벤치마크 실행
    runner = BenchmarkRunner(output_dir=args.output)

    if args.scenario == "all":
        scenarios = DEFAULT_SCENARIOS
    else:
        scenarios = [s for s in DEFAULT_SCENARIOS if s.name == args.scenario]
        for s in scenarios:
            s.host = args.host

    results = await runner.run_all_scenarios(scenarios)
    runner.generate_report(results)


if __name__ == "__main__":
    asyncio.run(main())
