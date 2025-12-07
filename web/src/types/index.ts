/**
 * KAIST Sludge AI Dashboard - Type Definitions
 */

// ============================================================
// Sensor & Process Data
// ============================================================

export interface SensorData {
  timestamp: string;
  moisture: number;          // 수분함량 (%)
  temperature: number;       // 온도 (°C)
  airFlow: number;          // 풍량 (m³/s)
  paddleSpeed: number;      // 패들 속도 (rpm)
  energyConsumption: number; // 에너지 소비 (kWh)
  humidity: number;         // 습도 (%)
  pressure: number;         // 압력 (kPa)
}

export interface ProcessState {
  currentMoisture: number;
  targetMoisture: number;
  dryerTemperature: number;
  inletTemperature: number;
  outletTemperature: number;
  airFlowRate: number;
  energyEfficiency: number;
  runningTime: number;      // 분
  batchProgress: number;    // 0-100%
}

// ============================================================
// AI Predictions
// ============================================================

export interface MoisturePrediction {
  timestamp: string;
  current: number;
  predicted1h: number;
  predicted4h: number;
  predicted24h: number;
  confidence: number;       // 0-1
  trend: 'decreasing' | 'stable' | 'increasing';
}

export interface EnergyPrediction {
  timestamp: string;
  currentConsumption: number;
  predictedConsumption: number;
  optimalConsumption: number;
  potentialSavings: number;  // %
}

export interface PredictionHistory {
  timestamps: string[];
  actual: number[];
  predicted: number[];
  lower95: number[];
  upper95: number[];
}

// ============================================================
// RL Control
// ============================================================

export interface ControlAction {
  timestamp: string;
  targetTemperature: number;
  airFlowDelta: number;
  paddleSpeedMultiplier: number;
  confidence: number;
  expectedReward: number;
}

export interface RLMetrics {
  episodeReward: number;
  actorLoss: number;
  criticLoss: number;
  entropy: number;
  kl: number;
  valueEstimate: number;
}

export interface ControlHistory {
  timestamps: string[];
  temperatures: number[];
  airFlows: number[];
  rewards: number[];
}

// ============================================================
// Anomaly Detection
// ============================================================

export type AnomalyLevel = 'normal' | 'warning' | 'critical';

export interface AnomalyResult {
  timestamp: string;
  anomalyScore: number;     // 0-1
  level: AnomalyLevel;
  isAnomaly: boolean;
  reconstructionError: number;
  klDivergence: number;
  affectedSensors: string[];
  description?: string;
}

export interface Alert {
  id: string;
  timestamp: string;
  level: AnomalyLevel;
  title: string;
  message: string;
  component: string;
  acknowledged: boolean;
  resolvedAt?: string;
}

// ============================================================
// Agent System
// ============================================================

export type AgentType =
  | 'predictor'
  | 'controller'
  | 'monitor'
  | 'optimizer'
  | 'simulator'
  | 'scheduler'
  | 'maintenance'
  | 'reporter';

export interface AgentStatus {
  id: AgentType;
  name: string;
  status: 'idle' | 'running' | 'error';
  lastExecution?: string;
  executionCount: number;
  avgExecutionTime: number;  // ms
  errorCount: number;
}

export interface AgentResult {
  agentId: AgentType;
  timestamp: string;
  success: boolean;
  result: Record<string, unknown>;
  executionTime: number;
}

// ============================================================
// Digital Twin Simulation
// ============================================================

export interface SimulationParams {
  initialMoisture: number;
  targetMoisture: number;
  temperature: number;
  airFlow: number;
  duration: number;         // 시간
  stepSize: number;         // 분
}

export interface SimulationResult {
  timestamps: number[];
  moistureProfile: number[];
  temperatureProfile: number[];
  energyProfile: number[];
  totalEnergy: number;
  completionTime: number;
  finalMoisture: number;
}

export interface WhatIfScenario {
  id: string;
  name: string;
  params: SimulationParams;
  result?: SimulationResult;
  createdAt: string;
}

// ============================================================
// System Metrics
// ============================================================

export interface SystemHealth {
  status: 'healthy' | 'degraded' | 'unhealthy';
  uptime: number;           // 초
  cpuUsage: number;         // %
  memoryUsage: number;      // %
  diskUsage: number;        // %
  apiLatency: number;       // ms
  inferenceLatency: number; // ms
  activeConnections: number;
}

export interface KPI {
  energySavings: number;    // %
  predictionAccuracy: number; // %
  controlEfficiency: number;  // %
  anomalyPrecision: number;   // %
  systemAvailability: number; // %
  avgBatchTime: number;       // 분
}

// ============================================================
// Dashboard State
// ============================================================

export interface TimeRange {
  start: Date;
  end: Date;
  preset?: '1h' | '6h' | '24h' | '7d' | '30d' | 'custom';
}

export interface DashboardFilter {
  timeRange: TimeRange;
  selectedSensors: string[];
  showPredictions: boolean;
  showAnomalies: boolean;
  refreshInterval: number;  // 초
}

// ============================================================
// API Response Types
// ============================================================

export interface ApiResponse<T> {
  success: boolean;
  data: T;
  message?: string;
  timestamp: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  pageSize: number;
  hasNext: boolean;
  hasPrev: boolean;
}

export interface WebSocketMessage<T = unknown> {
  type: 'sensor_data' | 'prediction' | 'control' | 'anomaly' | 'alert' | 'system';
  payload: T;
  timestamp: string;
}

// ============================================================
// User & Auth
// ============================================================

export type UserRole = 'admin' | 'operator' | 'viewer';

export interface User {
  id: string;
  email: string;
  name: string;
  role: UserRole;
  department?: string;
  lastLogin?: string;
}

export interface AuthState {
  user: User | null;
  isAuthenticated: boolean;
  accessToken: string | null;
  refreshToken: string | null;
}
