#!/usr/bin/env python3
"""
KAIST AI 슬러지 건조 최적화 플랫폼
메인 실행 파일 + CLI
"""

import argparse
import sys
from pathlib import Path

# 프로젝트 루트를 path에 추가
sys.path.insert(0, str(Path(__file__).parent))

from agents import get_agent, run_all_agents
from simulations import MonteCarloSimulator, ScenarioAnalyzer


def run_agent(agent_type: str, scenario: str = "base", save: bool = False) -> None:
    """개별 에이전트 실행"""
    try:
        agent = get_agent(agent_type)
        result = agent.run(scenario)
        agent.print_result(result)

        if save:
            filepath = agent.save_result(result)
            print(f"\n💾 결과 저장됨: {filepath}")

    except ValueError as e:
        print(f"❌ 오류: {e}")


def run_all(scenario: str = "base", save: bool = False) -> None:
    """모든 에이전트 실행"""
    print(f"\n🚀 전체 시뮬레이션 시작 (시나리오: {scenario})")
    print("=" * 60)

    results = run_all_agents(scenario)

    print("\n" + "=" * 60)
    print("📊 전체 시뮬레이션 완료!")
    print("=" * 60)

    # 요약 출력
    for agent_type, result in results.items():
        status_emoji = "✅" if result.status == "success" else "⚠️"
        print(f"{status_emoji} {agent_type.upper()}: {result.status}")

    if save:
        for agent_type, result in results.items():
            agent = get_agent(agent_type)
            agent.save_result(result)
        print(f"\n💾 모든 결과가 outputs/ 폴더에 저장되었습니다.")


def run_monte_carlo(scenario: str = "base", iterations: int = 1000, save: bool = False) -> None:
    """몬테카를로 시뮬레이션 실행"""
    print(f"\n🎲 몬테카를로 시뮬레이션 시작")
    print(f"   시나리오: {scenario}, 반복: {iterations}회")

    simulator = MonteCarloSimulator()
    simulator.iterations = iterations
    results, summary = simulator.run(scenario)

    simulator.print_summary(summary)

    if save:
        filepath = simulator.save_results(results, summary)
        print(f"\n💾 결과 저장됨: {filepath}")


def run_scenario_analysis(save: bool = False) -> None:
    """시나리오 분석 실행"""
    print("\n📊 시나리오 분석 시작")

    analyzer = ScenarioAnalyzer()
    results = analyzer.analyze_all_scenarios()

    analyzer.print_comparison(results)

    # 상세 출력 (base 시나리오)
    for result in results:
        if result.name == "base":
            analyzer.print_scenario_detail(result)
            break

    if save:
        filepath = analyzer.save_results(results)
        print(f"\n💾 결과 저장됨: {filepath}")


def interactive_mode() -> None:
    """대화형 모드"""
    print("\n🤖 KAIST AI 슬러지 건조 최적화 플랫폼")
    print("=" * 50)
    print("사용 가능한 명령어:")
    print("  market, tech, finance, funding, hr, risk, policy, execution")
    print("  all      - 전체 에이전트 실행")
    print("  monte    - 몬테카를로 시뮬레이션")
    print("  scenario - 시나리오 비교 분석")
    print("  help     - 도움말")
    print("  quit     - 종료")
    print("=" * 50)

    current_scenario = "base"

    while True:
        try:
            user_input = input(f"\n[{current_scenario}] > ").strip().lower()

            if not user_input:
                continue

            if user_input in ["quit", "exit", "q"]:
                print("👋 종료합니다.")
                break

            if user_input == "help":
                print_help()
                continue

            if user_input.startswith("scenario "):
                scenario = user_input.split()[1]
                if scenario in ["base", "optimistic", "pessimistic", "stress", "best_case"]:
                    current_scenario = scenario
                    print(f"✅ 시나리오 변경: {scenario}")
                else:
                    print(f"❌ 알 수 없는 시나리오: {scenario}")
                continue

            if user_input == "all":
                run_all(current_scenario)
                continue

            if user_input == "monte":
                run_monte_carlo(current_scenario)
                continue

            if user_input == "scenario":
                run_scenario_analysis()
                continue

            # 에이전트 명령어
            agent_types = ["market", "tech", "finance", "funding", "hr", "risk", "policy", "execution"]
            if user_input in agent_types:
                run_agent(user_input, current_scenario)
                continue

            # 한글 명령어 지원
            korean_map = {
                "시장": "market",
                "기술": "tech",
                "재무": "finance",
                "펀딩": "funding",
                "팀": "hr",
                "리스크": "risk",
                "정책": "policy",
                "실행": "execution",
                "전체": "all",
            }

            if user_input in korean_map:
                mapped = korean_map[user_input]
                if mapped == "all":
                    run_all(current_scenario)
                else:
                    run_agent(mapped, current_scenario)
                continue

            print(f"❓ 알 수 없는 명령어: {user_input}")
            print("   'help'를 입력하면 도움말을 볼 수 있습니다.")

        except KeyboardInterrupt:
            print("\n👋 종료합니다.")
            break
        except Exception as e:
            print(f"❌ 오류 발생: {e}")


def print_help() -> None:
    """도움말 출력"""
    help_text = """
📚 KAIST AI 슬러지 건조 최적화 플랫폼 도움말

■ 에이전트 명령어
  market    (시장)   - 시장 분석, TAM/SAM/SOM, 경쟁사
  tech      (기술)   - 기술 로드맵, TRL, 특허 전략
  finance   (재무)   - 5년 재무 시뮬레이션, 손익계산
  funding   (펀딩)   - 정부지원사업, VC 투자 전략
  hr        (팀)     - 팀 구성, 채용 계획
  risk      (리스크) - 리스크 식별, 완화 전략
  policy    (정책)   - 정책 분석, 인센티브
  execution (실행)   - 마일스톤, 액션 아이템

■ 시뮬레이션 명령어
  all       (전체)   - 모든 에이전트 순차 실행
  monte             - 몬테카를로 시뮬레이션 (1000회)
  scenario          - 5개 시나리오 비교 분석

■ 설정 명령어
  scenario <name>   - 시나리오 변경
    (base, optimistic, pessimistic, stress, best_case)

■ 기타
  help              - 이 도움말
  quit              - 종료
"""
    print(help_text)


def main():
    """메인 함수"""
    parser = argparse.ArgumentParser(
        description="KAIST AI 슬러지 건조 최적화 플랫폼",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
예시:
  python main.py agent market              # 시장 분석 실행
  python main.py agent finance -s optimistic  # 낙관적 시나리오로 재무 분석
  python main.py simulate --all            # 전체 시뮬레이션
  python main.py simulate --monte -n 500   # 몬테카를로 500회
  python main.py interactive               # 대화형 모드
"""
    )

    subparsers = parser.add_subparsers(dest="command", help="명령어")

    # agent 서브커맨드
    agent_parser = subparsers.add_parser("agent", help="개별 에이전트 실행")
    agent_parser.add_argument(
        "type",
        choices=["market", "tech", "finance", "funding", "hr", "risk", "policy", "execution"],
        help="에이전트 타입"
    )
    agent_parser.add_argument(
        "-s", "--scenario",
        default="base",
        choices=["base", "optimistic", "pessimistic", "stress", "best_case"],
        help="시나리오 (기본: base)"
    )
    agent_parser.add_argument("--save", action="store_true", help="결과 저장")

    # simulate 서브커맨드
    sim_parser = subparsers.add_parser("simulate", help="시뮬레이션 실행")
    sim_parser.add_argument("--all", action="store_true", help="전체 에이전트 실행")
    sim_parser.add_argument("--monte", action="store_true", help="몬테카를로 시뮬레이션")
    sim_parser.add_argument("--scenario-analysis", action="store_true", help="시나리오 분석")
    sim_parser.add_argument(
        "-s", "--scenario",
        default="base",
        choices=["base", "optimistic", "pessimistic", "stress", "best_case"],
        help="시나리오 (기본: base)"
    )
    sim_parser.add_argument("-n", "--iterations", type=int, default=1000, help="몬테카를로 반복 횟수")
    sim_parser.add_argument("--save", action="store_true", help="결과 저장")

    # interactive 서브커맨드
    subparsers.add_parser("interactive", help="대화형 모드")

    args = parser.parse_args()

    if args.command == "agent":
        run_agent(args.type, args.scenario, args.save)

    elif args.command == "simulate":
        if args.all:
            run_all(args.scenario, args.save)
        if args.monte:
            run_monte_carlo(args.scenario, args.iterations, args.save)
        if args.scenario_analysis:
            run_scenario_analysis(args.save)
        if not (args.all or args.monte or args.scenario_analysis):
            print("❌ --all, --monte, 또는 --scenario-analysis 옵션을 지정하세요.")

    elif args.command == "interactive":
        interactive_mode()

    else:
        # 인자 없이 실행 시 대화형 모드
        interactive_mode()


if __name__ == "__main__":
    main()
