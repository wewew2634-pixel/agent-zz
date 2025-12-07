// =============================================================================
// Theme Store & Provider
// =============================================================================

import React, { createContext, useContext, ReactNode } from 'react';
import { useSettingsStore } from './settingsStore';

interface Theme {
  colors: {
    background: string;
    surface: string;
    primary: string;
    secondary: string;
    text: string;
    textSecondary: string;
    border: string;
    success: string;
    warning: string;
    error: string;
  };
}

const darkTheme: Theme = {
  colors: {
    background: '#111827',
    surface: '#1F2937',
    primary: '#3B82F6',
    secondary: '#8B5CF6',
    text: '#FFFFFF',
    textSecondary: '#9CA3AF',
    border: '#374151',
    success: '#10B981',
    warning: '#F59E0B',
    error: '#EF4444',
  },
};

const lightTheme: Theme = {
  colors: {
    background: '#F9FAFB',
    surface: '#FFFFFF',
    primary: '#3B82F6',
    secondary: '#8B5CF6',
    text: '#111827',
    textSecondary: '#6B7280',
    border: '#E5E7EB',
    success: '#10B981',
    warning: '#F59E0B',
    error: '#EF4444',
  },
};

const ThemeContext = createContext<Theme>(darkTheme);

export function ThemeProvider({ children }: { children: ReactNode }) {
  const { darkMode } = useSettingsStore();
  const theme = darkMode ? darkTheme : lightTheme;

  return (
    <ThemeContext.Provider value={theme}>
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() {
  return useContext(ThemeContext);
}
