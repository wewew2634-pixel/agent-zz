'use client';

import { clsx } from 'clsx';
import { TrendingUp, TrendingDown, Minus } from 'lucide-react';

interface KPICardProps {
  title: string;
  value: string | number;
  unit?: string;
  trend?: {
    value: number;
    direction: 'up' | 'down' | 'stable';
    isGood?: boolean;
  };
  icon?: React.ReactNode;
  status?: 'normal' | 'warning' | 'critical';
  description?: string;
  className?: string;
}

export function KPICard({
  title,
  value,
  unit,
  trend,
  icon,
  status = 'normal',
  description,
  className,
}: KPICardProps) {
  const statusColors = {
    normal: 'border-l-success-500',
    warning: 'border-l-warning-500',
    critical: 'border-l-danger-500',
  };

  const trendColors = {
    up: trend?.isGood ? 'text-success-600' : 'text-danger-600',
    down: trend?.isGood ? 'text-danger-600' : 'text-success-600',
    stable: 'text-muted-foreground',
  };

  const TrendIcon = {
    up: TrendingUp,
    down: TrendingDown,
    stable: Minus,
  };

  return (
    <div
      className={clsx(
        'kpi-card border-l-4',
        statusColors[status],
        className
      )}
    >
      {/* 헤더 */}
      <div className="flex items-center justify-between">
        <span className="kpi-label">{title}</span>
        {icon && <span className="text-muted-foreground">{icon}</span>}
      </div>

      {/* 값 */}
      <div className="flex items-baseline gap-1">
        <span className="kpi-value font-numeric">{value}</span>
        {unit && <span className="text-lg text-muted-foreground">{unit}</span>}
      </div>

      {/* 트렌드 */}
      {trend && (
        <div className={clsx('kpi-trend', trendColors[trend.direction])}>
          {TrendIcon[trend.direction] && (
            <span className="flex items-center">
              {(() => {
                const Icon = TrendIcon[trend.direction];
                return <Icon className="w-3 h-3" />;
              })()}
            </span>
          )}
          <span>
            {trend.direction === 'up' ? '+' : trend.direction === 'down' ? '-' : ''}
            {Math.abs(trend.value)}%
          </span>
          <span className="text-muted-foreground">vs 이전</span>
        </div>
      )}

      {/* 설명 */}
      {description && (
        <p className="text-xs text-muted-foreground mt-1">{description}</p>
      )}
    </div>
  );
}

// 게이지 스타일 KPI
interface GaugeKPIProps {
  title: string;
  value: number;
  max: number;
  unit?: string;
  thresholds?: { warning: number; critical: number };
  className?: string;
}

export function GaugeKPI({
  title,
  value,
  max,
  unit = '%',
  thresholds = { warning: 70, critical: 90 },
  className,
}: GaugeKPIProps) {
  const percentage = (value / max) * 100;

  const getColor = () => {
    if (percentage >= thresholds.critical) return 'text-danger-500';
    if (percentage >= thresholds.warning) return 'text-warning-500';
    return 'text-success-500';
  };

  const getStrokeColor = () => {
    if (percentage >= thresholds.critical) return '#ef4444';
    if (percentage >= thresholds.warning) return '#f59e0b';
    return '#22c55e';
  };

  const radius = 80;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference - (percentage / 100) * circumference;

  return (
    <div className={clsx('dashboard-card flex flex-col items-center', className)}>
      <span className="kpi-label mb-4">{title}</span>

      <div className="gauge-wrapper">
        <svg viewBox="0 0 200 200" className="w-full h-full -rotate-90">
          {/* 배경 원 */}
          <circle
            cx="100"
            cy="100"
            r={radius}
            fill="none"
            stroke="currentColor"
            strokeWidth="12"
            className="text-muted"
          />
          {/* 값 원 */}
          <circle
            cx="100"
            cy="100"
            r={radius}
            fill="none"
            stroke={getStrokeColor()}
            strokeWidth="12"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={strokeDashoffset}
            className="transition-all duration-500"
          />
        </svg>

        {/* 중앙 값 */}
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className={clsx('text-3xl font-bold font-numeric', getColor())}>
            {value.toFixed(1)}
          </span>
          <span className="text-sm text-muted-foreground">{unit}</span>
        </div>
      </div>
    </div>
  );
}
