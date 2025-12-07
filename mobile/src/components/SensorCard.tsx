// =============================================================================
// SensorCard Component
// =============================================================================

import React from 'react';
import { View, Text, StyleSheet, Dimensions } from 'react-native';

interface SensorCardProps {
  name: string;
  value: number;
  unit: string;
  status: 'normal' | 'warning' | 'error';
  trend: 'increasing' | 'decreasing' | 'stable';
  icon: string;
}

const { width: SCREEN_WIDTH } = Dimensions.get('window');
const CARD_WIDTH = (SCREEN_WIDTH - 48) / 2;

export function SensorCard({ name, value, unit, status, trend, icon }: SensorCardProps) {
  const getStatusColor = () => {
    switch (status) {
      case 'normal': return '#10B981';
      case 'warning': return '#F59E0B';
      case 'error': return '#EF4444';
    }
  };

  const getTrendIcon = () => {
    switch (trend) {
      case 'increasing': return '↑';
      case 'decreasing': return '↓';
      case 'stable': return '→';
    }
  };

  return (
    <View style={[styles.container, { borderLeftColor: getStatusColor() }]}>
      <View style={styles.header}>
        <Text style={styles.icon}>{icon}</Text>
        <Text style={[styles.trend, { color: getStatusColor() }]}>{getTrendIcon()}</Text>
      </View>
      <Text style={styles.value}>
        {value}<Text style={styles.unit}>{unit}</Text>
      </Text>
      <Text style={styles.name}>{name}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    width: CARD_WIDTH,
    backgroundColor: '#1F2937',
    borderRadius: 12,
    padding: 14,
    marginBottom: 12,
    borderLeftWidth: 3,
  },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    marginBottom: 8,
  },
  icon: {
    fontSize: 18,
  },
  trend: {
    fontSize: 14,
    fontWeight: '600',
  },
  value: {
    fontSize: 20,
    fontWeight: '700',
    color: '#FFFFFF',
    marginBottom: 4,
  },
  unit: {
    fontSize: 12,
    fontWeight: '400',
    color: '#9CA3AF',
  },
  name: {
    fontSize: 11,
    color: '#9CA3AF',
  },
});
