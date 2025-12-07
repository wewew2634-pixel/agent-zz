'use client';

import { useState, useEffect, useCallback } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Droplets,
  Thermometer,
  Wind,
  Zap,
  AlertTriangle,
  Activity,
  Clock,
  Target,
} from 'lucide-react';
import { KPICard, GaugeKPI } from '@/components/dashboard/KPICard';
import { MoistureChart } from '@/components/charts/MoistureChart';
import { useWebSocket } from '@/services/websocket';
import { sensorApi, monitoringApi, predictionApi } from '@/services/api';
import type { SensorData, ProcessState, KPI, SystemHealth } from '@/types';

// 더미 차트 데이터 (실제로는 API에서 가져옴)
const generateChartData = () => {
  const now = new Date();
  return Array.from({ length: 24 }, (_, i) => {
    const timestamp = new Date(now.getTime() - (23 - i) * 60 * 60 * 1000);
    const baseValue = 80 - i * 2.5 + Math.random() * 5;
    return {
      timestamp: timestamp.toISOString(),
      actual: Math.max(15, Math.min(90, baseValue)),
      predicted: Math.max(15, Math.min(90, baseValue - 2 + Math.random() * 4)),
      target: 20,
    };
  });
};

export default function DashboardPage() {
  // 실시간 센서 데이터
  const [sensorData, setSensorData] = useState<SensorData | null>(null);
  const [isConnected, setIsConnected] = useState(false);

  // 차트 데이터
  const [chartData, setChartData] = useState(generateChartData());

  // API 데이터 조회
  const { data: processState } = useQuery({
    queryKey: ['processState'],
    queryFn: sensorApi.getProcessState,
    refetchInterval: 5000,
  });

  const { data: kpi } = useQuery({
    queryKey: ['kpi'],
    queryFn: monitoringApi.getKPI,
    refetchInterval: 30000,
  });

  const { data: systemHealth } = useQuery({
    queryKey: ['systemHealth'],
    queryFn: monitoringApi.getSystemHealth,
    refetchInterval: 10000,
  });

  // WebSocket 연결
  const handleSensorData = useCallback((data: SensorData) => {
    setSensorData(data);
    // 차트 데이터 업데이트
    setChartData((prev) => {
      const newData = [...prev.slice(1), {
        timestamp: data.timestamp,
        actual: data.moisture,
        predicted: data.moisture - 1 + Math.random() * 2,
        target: 20,
      }];
      return newData;
    });
  }, []);

  useWebSocket({
    onSensorData: handleSensorData,
    onConnect: () => setIsConnected(true),
    onDisconnect: () => setIsConnected(false),
  });

  // 현재 값 (실시간 또는 API)
  const currentMoisture = sensorData?.moisture ?? processState?.currentMoisture ?? 45.2;
  const currentTemp = sensorData?.temperature ?? processState?.dryerTemperature ?? 142;
  const currentAirFlow = sensorData?.airFlow ?? processState?.airFlowRate ?? 3.5;
  const currentEnergy = sensorData?.energyConsumption ?? 285;

  return (
    <div className="space-y-6">
      {/* 페이지 헤더 */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">실시간 대시보드</h1>
          <p className="text-muted-foreground">
            슬러지 건조 공정 실시간 모니터링
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span
            className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-full text-sm ${
              isConnected
                ? 'bg-success-50 text-success-600'
                : 'bg-danger-50 text-danger-600'
            }`}
          >
            <span
              className={`w-2 h-2 rounded-full ${
                isConnected ? 'bg-success-500 animate-pulse' : 'bg-danger-500'
              }`}
            />
            {isConnected ? '실시간 연결됨' : '연결 끊김'}
          </span>
        </div>
      </div>

      {/* KPI 카드 그리드 */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <KPICard
          title="현재 수분함량"
          value={currentMoisture.toFixed(1)}
          unit="%"
          icon={<Droplets className="w-5 h-5" />}
          status={currentMoisture > 30 ? 'warning' : 'normal'}
          trend={{ value: 5.2, direction: 'down', isGood: true }}
          description="목표: 20% 이하"
        />

        <KPICard
          title="건조기 온도"
          value={currentTemp.toFixed(0)}
          unit="°C"
          icon={<Thermometer className="w-5 h-5" />}
          status={currentTemp > 160 ? 'warning' : 'normal'}
          trend={{ value: 2.1, direction: 'up', isGood: false }}
        />

        <KPICard
          title="풍량"
          value={currentAirFlow.toFixed(1)}
          unit="m³/s"
          icon={<Wind className="w-5 h-5" />}
          status="normal"
          trend={{ value: 0.5, direction: 'stable', isGood: true }}
        />

        <KPICard
          title="에너지 소비"
          value={currentEnergy.toFixed(0)}
          unit="kWh"
          icon={<Zap className="w-5 h-5" />}
          status="normal"
          trend={{ value: 12.3, direction: 'down', isGood: true }}
          description="기준 대비 -30%"
        />
      </div>

      {/* 메인 차트 영역 */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* 수분함량 차트 */}
        <div className="lg:col-span-2 dashboard-card">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-semibold">수분함량 추이</h2>
            <div className="flex items-center gap-4 text-sm">
              <span className="flex items-center gap-2">
                <span className="w-3 h-3 rounded-full bg-primary-500" />
                실측값
              </span>
              <span className="flex items-center gap-2">
                <span className="w-3 h-3 rounded-full bg-warning-500" />
                예측값
              </span>
            </div>
          </div>
          <MoistureChart
            data={chartData}
            showPrediction={true}
            targetMoisture={20}
          />
        </div>

        {/* 사이드 게이지 */}
        <div className="space-y-4">
          <GaugeKPI
            title="배치 진행률"
            value={processState?.batchProgress ?? 67.5}
            max={100}
            unit="%"
            thresholds={{ warning: 80, critical: 95 }}
          />

          <GaugeKPI
            title="에너지 효율"
            value={kpi?.controlEfficiency ?? 82.3}
            max={100}
            unit="%"
            thresholds={{ warning: 60, critical: 40 }}
          />
        </div>
      </div>

      {/* 하단 상태 카드 */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="dashboard-card">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-lg bg-success-50">
              <Activity className="w-5 h-5 text-success-600" />
            </div>
            <div>
              <p className="text-sm text-muted-foreground">시스템 상태</p>
              <p className="font-semibold text-success-600">정상 운전 중</p>
            </div>
          </div>
        </div>

        <div className="dashboard-card">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-lg bg-primary-50">
              <Clock className="w-5 h-5 text-primary-600" />
            </div>
            <div>
              <p className="text-sm text-muted-foreground">운전 시간</p>
              <p className="font-semibold font-numeric">
                {Math.floor((processState?.runningTime ?? 185) / 60)}시간{' '}
                {(processState?.runningTime ?? 185) % 60}분
              </p>
            </div>
          </div>
        </div>

        <div className="dashboard-card">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-lg bg-warning-50">
              <AlertTriangle className="w-5 h-5 text-warning-600" />
            </div>
            <div>
              <p className="text-sm text-muted-foreground">활성 알림</p>
              <p className="font-semibold">3건</p>
            </div>
          </div>
        </div>

        <div className="dashboard-card">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-lg bg-primary-50">
              <Target className="w-5 h-5 text-primary-600" />
            </div>
            <div>
              <p className="text-sm text-muted-foreground">예상 완료</p>
              <p className="font-semibold font-numeric">약 2시간 30분 후</p>
            </div>
          </div>
        </div>
      </div>

      {/* AI 예측 요약 */}
      <div className="dashboard-card">
        <h2 className="font-semibold mb-4">AI 예측 요약</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <div className="text-center p-4 bg-muted/50 rounded-lg">
            <p className="text-3xl font-bold text-primary-500 font-numeric">18.5%</p>
            <p className="text-sm text-muted-foreground mt-1">1시간 후 예측 수분함량</p>
            <p className="text-xs text-success-600 mt-2">신뢰도: 94%</p>
          </div>
          <div className="text-center p-4 bg-muted/50 rounded-lg">
            <p className="text-3xl font-bold text-success-500 font-numeric">-32%</p>
            <p className="text-sm text-muted-foreground mt-1">예상 에너지 절감률</p>
            <p className="text-xs text-muted-foreground mt-2">기준 대비</p>
          </div>
          <div className="text-center p-4 bg-muted/50 rounded-lg">
            <p className="text-3xl font-bold text-warning-500 font-numeric">0.12</p>
            <p className="text-sm text-muted-foreground mt-1">이상 점수</p>
            <p className="text-xs text-success-600 mt-2">정상 범위</p>
          </div>
        </div>
      </div>
    </div>
  );
}
