// =============================================================================
// StatusIndicator Component
// =============================================================================

import React from 'react';
import { View, Text, StyleSheet } from 'react-native';

interface StatusIndicatorProps {
  status: 'healthy' | 'warning' | 'error';
}

export function StatusIndicator({ status }: StatusIndicatorProps) {
  const getStatusConfig = () => {
    switch (status) {
      case 'healthy':
        return { color: '#10B981', label: '정상', icon: '●' };
      case 'warning':
        return { color: '#F59E0B', label: '주의', icon: '●' };
      case 'error':
        return { color: '#EF4444', label: '오류', icon: '●' };
    }
  };

  const config = getStatusConfig();

  return (
    <View style={[styles.container, { backgroundColor: `${config.color}20` }]}>
      <Text style={[styles.dot, { color: config.color }]}>{config.icon}</Text>
      <Text style={[styles.label, { color: config.color }]}>{config.label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 20,
    gap: 6,
  },
  dot: {
    fontSize: 10,
  },
  label: {
    fontSize: 13,
    fontWeight: '600',
  },
});
