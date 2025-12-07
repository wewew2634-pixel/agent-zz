'use client';

import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
  ReferenceLine,
  Area,
  ComposedChart,
} from 'recharts';
import { format } from 'date-fns';
import { ko } from 'date-fns/locale';

interface DataPoint {
  timestamp: string;
  actual?: number;
  predicted?: number;
  target?: number;
  lower95?: number;
  upper95?: number;
}

interface MoistureChartProps {
  data: DataPoint[];
  showPrediction?: boolean;
  showConfidenceInterval?: boolean;
  targetMoisture?: number;
}

export function MoistureChart({
  data,
  showPrediction = true,
  showConfidenceInterval = true,
  targetMoisture = 20,
}: MoistureChartProps) {
  const formatXAxis = (timestamp: string) => {
    return format(new Date(timestamp), 'HH:mm', { locale: ko });
  };

  const CustomTooltip = ({ active, payload, label }: any) => {
    if (active && payload && payload.length) {
      return (
        <div className="bg-card border rounded-lg shadow-lg p-3">
          <p className="font-medium mb-2">
            {format(new Date(label), 'MM/dd HH:mm', { locale: ko })}
          </p>
          {payload.map((entry: any, index: number) => (
            <div key={index} className="flex items-center gap-2 text-sm">
              <span
                className="w-3 h-3 rounded-full"
                style={{ backgroundColor: entry.color }}
              />
              <span className="text-muted-foreground">{entry.name}:</span>
              <span className="font-medium">{entry.value?.toFixed(1)}%</span>
            </div>
          ))}
        </div>
      );
    }
    return null;
  };

  return (
    <div className="chart-container large">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 20, right: 30, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" className="stroke-muted" />
          <XAxis
            dataKey="timestamp"
            tickFormatter={formatXAxis}
            tick={{ fontSize: 12 }}
            className="text-muted-foreground"
          />
          <YAxis
            domain={[0, 100]}
            tick={{ fontSize: 12 }}
            className="text-muted-foreground"
            label={{
              value: '수분함량 (%)',
              angle: -90,
              position: 'insideLeft',
              style: { fontSize: 12 },
            }}
          />
          <Tooltip content={<CustomTooltip />} />
          <Legend />

          {/* 목표 수분함량 기준선 */}
          <ReferenceLine
            y={targetMoisture}
            stroke="#22c55e"
            strokeDasharray="5 5"
            label={{
              value: `목표: ${targetMoisture}%`,
              position: 'right',
              fill: '#22c55e',
              fontSize: 12,
            }}
          />

          {/* 신뢰 구간 */}
          {showConfidenceInterval && (
            <Area
              type="monotone"
              dataKey="upper95"
              stackId="confidence"
              stroke="none"
              fill="#0066cc"
              fillOpacity={0.1}
            />
          )}

          {/* 실제 수분함량 */}
          <Line
            type="monotone"
            dataKey="actual"
            name="실측값"
            stroke="#0066cc"
            strokeWidth={2}
            dot={{ r: 3 }}
            activeDot={{ r: 6 }}
          />

          {/* 예측 수분함량 */}
          {showPrediction && (
            <Line
              type="monotone"
              dataKey="predicted"
              name="예측값"
              stroke="#f59e0b"
              strokeWidth={2}
              strokeDasharray="5 5"
              dot={{ r: 3 }}
            />
          )}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
