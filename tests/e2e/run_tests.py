#!/usr/bin/env python3
"""
E2E Test Runner

모든 E2E 테스트를 실행하고 결과를 리포트합니다.

사용법:
    # 모든 테스트 실행
    python tests/e2e/run_tests.py

    # 특정 테스트만 실행
    python tests/e2e/run_tests.py --test api

    # 상세 출력
    python tests/e2e/run_tests.py -v

    # 성능 테스트만 실행
    python tests/e2e/run_tests.py --marker performance

    # HTML 리포트 생성
    python tests/e2e/run_tests.py --html
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import datetime
from pathlib import Path


def run_tests(
    test_type: str = "all",
    verbose: bool = False,
    marker: str = None,
    html_report: bool = False,
    coverage: bool = False,
) -> int:
    """
    E2E 테스트 실행

    Args:
        test_type: 테스트 유형 (all, api, websocket, security, workflow)
        verbose: 상세 출력
        marker: pytest 마커 필터
        html_report: HTML 리포트 생성
        coverage: 커버리지 측정

    Returns:
        종료 코드
    """
    test_dir = Path(__file__).parent

    # pytest 명령 구성
    cmd = ["python", "-m", "pytest", str(test_dir)]

    # 테스트 유형 필터
    if test_type != "all":
        test_file = test_dir / f"test_{test_type}.py"
        if test_file.exists():
            cmd = ["python", "-m", "pytest", str(test_file)]
        else:
            print(f"Test file not found: {test_file}")
            return 1

    # 옵션 추가
    if verbose:
        cmd.append("-v")
    else:
        cmd.append("-q")

    if marker:
        cmd.extend(["-m", marker])

    # HTML 리포트
    if html_report:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_path = test_dir / f"reports/report_{timestamp}.html"
        report_path.parent.mkdir(exist_ok=True)
        cmd.extend(["--html", str(report_path), "--self-contained-html"])

    # 커버리지
    if coverage:
        cmd = ["python", "-m", "pytest", "--cov=api", "--cov-report=term-missing"] + cmd[3:]

    # 기본 옵션
    cmd.extend([
        "--tb=short",
        "--strict-markers",
        "-x",  # 첫 번째 실패에서 중단
    ])

    print("=" * 60)
    print("KAIST Sludge AI - E2E Test Runner")
    print("=" * 60)
    print(f"Command: {' '.join(cmd)}")
    print(f"Test Type: {test_type}")
    print(f"Timestamp: {datetime.now().isoformat()}")
    print("=" * 60 + "\n")

    # 실행
    result = subprocess.run(cmd, cwd=test_dir.parent.parent)

    print("\n" + "=" * 60)
    if result.returncode == 0:
        print("All tests passed!")
    else:
        print(f"Tests failed with exit code: {result.returncode}")
    print("=" * 60)

    return result.returncode


def main():
    """메인 함수"""
    parser = argparse.ArgumentParser(
        description="KAIST Sludge AI E2E Test Runner"
    )
    parser.add_argument(
        "--test", "-t",
        choices=["all", "api", "api_endpoints", "websocket", "security", "workflow"],
        default="all",
        help="Test type to run"
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Verbose output"
    )
    parser.add_argument(
        "--marker", "-m",
        help="Pytest marker filter"
    )
    parser.add_argument(
        "--html",
        action="store_true",
        help="Generate HTML report"
    )
    parser.add_argument(
        "--coverage",
        action="store_true",
        help="Measure code coverage"
    )

    args = parser.parse_args()

    exit_code = run_tests(
        test_type=args.test,
        verbose=args.verbose,
        marker=args.marker,
        html_report=args.html,
        coverage=args.coverage,
    )

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
