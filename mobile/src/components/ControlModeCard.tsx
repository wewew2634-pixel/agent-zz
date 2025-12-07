// =============================================================================
// ControlModeCard Component
// =============================================================================

import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';

interface ControlModeCardProps {
  title: string;
  description: string;
  icon: string;
  isActive: boolean;
  onPress: () => void;
}

export function ControlModeCard({
  title,
  description,
  icon,
  isActive,
  onPress,
}: ControlModeCardProps) {
  return (
    <TouchableOpacity
      style={[styles.container, isActive && styles.active]}
      onPress={onPress}
    >
      <Text style={styles.icon}>{icon}</Text>
      <Text style={[styles.title, isActive && styles.titleActive]}>{title}</Text>
      <Text style={styles.description}>{description}</Text>
    </TouchableOpacity>
  );
}

const styles = StyleSheet.create({
  container: {
    width: '31%',
    backgroundColor: '#1F2937',
    borderRadius: 12,
    padding: 12,
    alignItems: 'center',
    borderWidth: 2,
    borderColor: 'transparent',
  },
  active: {
    borderColor: '#3B82F6',
    backgroundColor: 'rgba(59, 130, 246, 0.1)',
  },
  icon: {
    fontSize: 28,
    marginBottom: 8,
  },
  title: {
    fontSize: 13,
    fontWeight: '600',
    color: '#FFFFFF',
    marginBottom: 4,
  },
  titleActive: {
    color: '#3B82F6',
  },
  description: {
    fontSize: 10,
    color: '#9CA3AF',
    textAlign: 'center',
  },
});
