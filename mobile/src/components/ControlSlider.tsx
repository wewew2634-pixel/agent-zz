// =============================================================================
// ControlSlider Component
// =============================================================================

import React from 'react';
import { View, Text, StyleSheet } from 'react-native';
import Slider from '@react-native-community/slider';

interface ControlSliderProps {
  label: string;
  value: number;
  min: number;
  max: number;
  unit: string;
  icon: string;
  color: string;
  disabled?: boolean;
  onChange: (value: number) => void;
}

export function ControlSlider({
  label,
  value,
  min,
  max,
  unit,
  icon,
  color,
  disabled = false,
  onChange,
}: ControlSliderProps) {
  return (
    <View style={[styles.container, disabled && styles.disabled]}>
      <View style={styles.header}>
        <View style={styles.labelContainer}>
          <Text style={styles.icon}>{icon}</Text>
          <Text style={styles.label}>{label}</Text>
        </View>
        <Text style={[styles.value, { color }]}>
          {value}
          <Text style={styles.unit}>{unit}</Text>
        </Text>
      </View>
      <View style={styles.sliderContainer}>
        <Text style={styles.minMax}>{min}</Text>
        <View style={styles.sliderWrapper}>
          {/* Note: Using a simple View as placeholder since @react-native-community/slider
              needs to be installed. In production, use the actual Slider component */}
          <View style={styles.sliderTrack}>
            <View
              style={[
                styles.sliderFill,
                {
                  width: `${((value - min) / (max - min)) * 100}%`,
                  backgroundColor: color,
                },
              ]}
            />
            <View
              style={[
                styles.sliderThumb,
                {
                  left: `${((value - min) / (max - min)) * 100}%`,
                  backgroundColor: color,
                },
              ]}
            />
          </View>
        </View>
        <Text style={styles.minMax}>{max}</Text>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    marginBottom: 24,
  },
  disabled: {
    opacity: 0.5,
  },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 12,
  },
  labelContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  icon: {
    fontSize: 20,
  },
  label: {
    fontSize: 15,
    color: '#FFFFFF',
    fontWeight: '500',
  },
  value: {
    fontSize: 18,
    fontWeight: '700',
  },
  unit: {
    fontSize: 13,
    fontWeight: '400',
  },
  sliderContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  minMax: {
    fontSize: 12,
    color: '#6B7280',
    width: 30,
    textAlign: 'center',
  },
  sliderWrapper: {
    flex: 1,
    height: 24,
    justifyContent: 'center',
  },
  sliderTrack: {
    height: 6,
    backgroundColor: '#374151',
    borderRadius: 3,
    position: 'relative',
  },
  sliderFill: {
    height: '100%',
    borderRadius: 3,
  },
  sliderThumb: {
    position: 'absolute',
    top: -7,
    width: 20,
    height: 20,
    borderRadius: 10,
    marginLeft: -10,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.25,
    shadowRadius: 4,
    elevation: 5,
  },
});
