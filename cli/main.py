"""
CLI 진입점

KAIST AI 슬러지 건조 최적화 시스템 CLI
"""

from __future__ import annotations

import asyncio
from typing import Optional
import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich import print as rprint
from loguru import logger

app = typer.Typer(
    name="sludge",
    help="KAIST AI 슬러지 건조 최적화 시스템 CLI",
    add_completion=False,
)

console = Console()


@app.command()
def serve(
    host: str = typer.Option("0.0.0.0", help="호스트 주소"),
    port: int = typer.Option(8000, help="포트 번호"),
    reload: bool = typer.Option(False, help="자동 리로드"),
):
    """API 서버 실행"""
    import uvicorn

    console.print(Panel.fit(
        "[bold green]KAIST AI 슬러지 건조 최적화 시스템[/bold green]\n"
        f"Server starting at http://{host}:{port}",
        title="🚀 Starting Server",
    ))

    uvicorn.run(
        "api.main:app",
        host=host,
        port=port,
        reload=reload,
    )


@app.command()
def predict(
    data_file: str = typer.Argument(..., help="센서 데이터 JSON 파일"),
    horizon: int = typer.Option(24, help="예측 시간 (시간)"),
    output: Optional[str] = typer.Option(None, help="결과 저장 경로"),
):
    """수분함량 예측"""
    import json
    import torch
    from ai.models import create_predictor

    console.print("[yellow]Loading predictor model...[/yellow]")

    predictor = create_predictor()

    with open(data_file) as f:
        data = json.load(f)

    sensor_data = torch.tensor(data["sensor_data"], dtype=torch.float32)
    if sensor_data.dim() == 2:
        sensor_data = sensor_data.unsqueeze(0)

    predictor.eval()
    with torch.no_grad():
        prediction = predictor(sensor_data)

    result = {
        "current_moisture": float(prediction.squeeze()),
        "prediction_horizon": horizon,
    }

    if output:
        with open(output, 'w') as f:
            json.dump(result, f, indent=2)
        console.print(f"[green]Results saved to {output}[/green]")
    else:
        console.print(Panel.fit(
            f"[bold]Current Moisture: {result['current_moisture']:.2f}%[/bold]",
            title="Prediction Result",
        ))


@app.command()
def simulate(
    duration: int = typer.Option(120, help="시뮬레이션 기간 (분)"),
    moisture: float = typer.Option(80.0, help="초기 수분함량 (%)"),
    temp: float = typer.Option(200.0, help="건조기 온도 (°C)"),
    scenarios: bool = typer.Option(False, help="What-if 시나리오 실행"),
):
    """디지털 트윈 시뮬레이션"""
    from simulation import DigitalTwin, SludgeState, DryerState

    console.print("[yellow]Starting simulation...[/yellow]")

    twin = DigitalTwin()
    twin.reset(
        sludge=SludgeState(moisture=moisture),
        dryer=DryerState(dryer_temp=temp),
    )

    if scenarios:
        results = twin.what_if([
            {"name": "baseline", "controls": {}},
            {"name": "high_temp", "controls": {"dryer_temp": temp * 1.2}},
            {"name": "low_temp", "controls": {"dryer_temp": temp * 0.8}},
        ], duration)

        table = Table(title="What-if Analysis Results")
        table.add_column("Scenario")
        table.add_column("Final Moisture (%)")
        table.add_column("Energy (kWh)")
        table.add_column("Efficiency")

        for name, data in results.items():
            kpis = data['kpis']
            table.add_row(
                name,
                f"{kpis['final_moisture']:.1f}",
                f"{kpis['total_energy_kwh']:.1f}",
                f"{kpis['drying_efficiency']:.3f}",
            )

        console.print(table)
    else:
        history = twin.simulate(duration)
        kpis = twin._calculate_kpis(history)

        console.print(Panel.fit(
            f"[bold]Initial Moisture:[/bold] {history[0]['sludge']['moisture']:.1f}%\n"
            f"[bold]Final Moisture:[/bold] {kpis['final_moisture']:.1f}%\n"
            f"[bold]Total Energy:[/bold] {kpis['total_energy_kwh']:.1f} kWh\n"
            f"[bold]Duration:[/bold] {duration} minutes",
            title="Simulation Results",
        ))


@app.command()
def agents():
    """에이전트 목록 조회"""
    from agents import AgentRegistry, PredictorAgent, ControllerAgent

    table = Table(title="Available Agents")
    table.add_column("Name")
    table.add_column("Description")
    table.add_column("Capabilities")

    agent_info = [
        ("PredictorAgent", "LSTM 기반 수분함량 예측", "moisture_prediction, energy_prediction"),
        ("ControllerAgent", "PPO 기반 최적 제어", "optimal_control, energy_optimization"),
        ("MonitorAgent", "VAE 기반 이상탐지", "anomaly_detection, sensor_monitoring"),
        ("OptimizerAgent", "DE/PSO 최적화", "energy_optimization, pareto_analysis"),
        ("SimulatorAgent", "디지털 트윈", "digital_twin, what_if_analysis"),
        ("SchedulerAgent", "배치 스케줄링", "batch_scheduling, peak_shaving"),
        ("MaintenanceAgent", "예지보전", "predictive_maintenance, rul_prediction"),
        ("ReportAgent", "보고서 생성", "daily_report, kpi_tracking"),
    ]

    for name, desc, caps in agent_info:
        table.add_row(name, desc, caps)

    console.print(table)


@app.command()
def train(
    model: str = typer.Argument(..., help="모델 유형 (lstm, rl, vae)"),
    epochs: int = typer.Option(100, help="에포크 수"),
    lr: float = typer.Option(0.001, help="학습률"),
    data_path: Optional[str] = typer.Option(None, help="학습 데이터 경로"),
):
    """모델 학습"""
    console.print(f"[yellow]Training {model} model...[/yellow]")

    if model == "lstm":
        console.print("[red]LSTM training not implemented in CLI. Use training scripts.[/red]")
    elif model == "rl":
        console.print("[red]RL training not implemented in CLI. Use training scripts.[/red]")
    elif model == "vae":
        console.print("[red]VAE training not implemented in CLI. Use training scripts.[/red]")
    else:
        console.print(f"[red]Unknown model type: {model}[/red]")


@app.command()
def export(
    model: str = typer.Argument(..., help="모델 경로"),
    output: str = typer.Argument(..., help="ONNX 출력 경로"),
    model_type: str = typer.Option("lstm", help="모델 유형"),
):
    """모델을 ONNX로 내보내기"""
    import torch
    from edge import export_to_onnx

    console.print(f"[yellow]Exporting {model} to ONNX...[/yellow]")

    if model_type == "lstm":
        from ai.models import create_predictor
        pytorch_model = create_predictor(model)
        input_shape = (1, 24, 12)  # batch, seq_len, features
    else:
        console.print(f"[red]Unknown model type: {model_type}[/red]")
        return

    export_to_onnx(
        pytorch_model,
        input_shape,
        output,
        input_names=["sensor_data"],
        output_names=["moisture"],
    )

    console.print(f"[green]Model exported to {output}[/green]")


@app.command()
def benchmark(
    model_path: str = typer.Argument(..., help="ONNX 모델 경로"),
    iterations: int = typer.Option(100, help="반복 횟수"),
):
    """ONNX 모델 벤치마크"""
    from edge import ONNXInferenceEngine, InferenceConfig

    console.print(f"[yellow]Benchmarking {model_path}...[/yellow]")

    config = InferenceConfig(model_path=model_path)
    engine = ONNXInferenceEngine(config)

    results = engine.benchmark(warmup=10, iterations=iterations)

    table = Table(title="Benchmark Results")
    table.add_column("Metric")
    table.add_column("Value (ms)")

    for key, value in results.items():
        if key != "iterations":
            table.add_row(key, f"{value:.3f}")

    console.print(table)

    if results["mean_ms"] < 10:
        console.print("[green]✓ Meets 10ms real-time requirement[/green]")
    else:
        console.print("[red]✗ Does not meet 10ms real-time requirement[/red]")


@app.command()
def status():
    """시스템 상태 확인"""
    import torch

    table = Table(title="System Status")
    table.add_column("Component")
    table.add_column("Status")

    # CUDA
    cuda_available = torch.cuda.is_available()
    table.add_row("CUDA", "✓ Available" if cuda_available else "✗ Not available")

    if cuda_available:
        table.add_row("GPU", torch.cuda.get_device_name(0))
        table.add_row("GPU Memory", f"{torch.cuda.get_device_properties(0).total_memory / 1e9:.1f} GB")

    # ONNX
    try:
        import onnxruntime
        providers = onnxruntime.get_available_providers()
        table.add_row("ONNX Runtime", "✓ Available")
        table.add_row("ONNX Providers", ", ".join(providers))
    except ImportError:
        table.add_row("ONNX Runtime", "✗ Not installed")

    console.print(table)


@app.command()
def version():
    """버전 정보"""
    console.print(Panel.fit(
        "[bold]KAIST AI Sludge Drying Optimization System[/bold]\n"
        "Version: 1.0.0 (MVP)\n"
        "Python: 3.11+\n"
        "PyTorch: 2.x\n"
        "FastAPI: 0.109+",
        title="Version Info",
    ))


def main():
    app()


if __name__ == "__main__":
    main()
