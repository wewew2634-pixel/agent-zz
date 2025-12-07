// =============================================================================
// MetricCard Component
// =============================================================================

import React from 'react';
import { View, Text, StyleSheet, Dimensions } from 'react-native';

interface MetricCardProps {
  title: string;
  value: number;
  unit: string;
  trend?: 'increasing' | 'decreasing' | 'stable';
  icon: string;
  color: string;
}

const { width: SCREEN_WIDTH } = Dimensions.get('window');
const CARD_WIDTH = (SCREEN_WIDTH - 48) / 2;

export function MetricCard({ title, value, unit, trend, icon, color }: MetricCardProps) {
  const getTrendIcon = () => {
    switch (trend) {
      case 'increasing':
        return '↑';
      case 'decreasing':
        return '↓';
      default:
        return '→';
    }
  };

  const getTrendColor = () => {
    switch (trend) {
      case 'increasing':
        return '#EF4444';
      case 'decreasing':
        return '#10B981';
      default:
        return '#9CA3AF';
    }
  };

  return (
    <View style={[styles.container, { borderLeftColor: color }]}>
      <View style={styles.header}>
        <Text style={styles.icon}>{icon}</Text>
        {trend && (
          <Text style={[styles.trend, { color: getTrendColor() }]}>
            {getTrendIcon()}
          </Text>
        )}
      </View>
      <Text style={[styles.value, { color }]}>
        {value}
        <Text style={styles.unit}>{unit}</Text>
      </Text>
      <Text style={styles.title}>{title}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    width: CARD_WIDTH,
    backgroundColor: '#1F2937',
    borderRadius: 12,
    padding: 16,
    marginBottom: 12,
    borderLeftWidth: 4,
  },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 8,
  },
  icon: {
    fontSize: 20,
  },
  trend: {
    fontSize: 16,
    fontWeight: '600',
  },
  value: {
    fontSize: 24,
    fontWeight: '700',
    marginBottom: 4,
  },
  unit: {
    fontSize: 14,
    fontWeight: '400',
  },
  title: {
    fontSize: 12,
    color: '#9CA3AF',
  },
});
