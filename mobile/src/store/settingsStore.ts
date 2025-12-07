// =============================================================================
// Settings Store - Zustand
// =============================================================================

import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';
import AsyncStorage from '@react-native-async-storage/async-storage';

interface NotificationSettings {
  push: boolean;
  anomaly: boolean;
  dailyReport: boolean;
}

interface SettingsState {
  notifications: NotificationSettings;
  darkMode: boolean;
  autoRefresh: boolean;
  refreshInterval: number;
  hapticFeedback: boolean;

  // Actions
  setNotifications: (settings: NotificationSettings) => void;
  setDarkMode: (enabled: boolean) => void;
  setAutoRefresh: (enabled: boolean) => void;
  setRefreshInterval: (seconds: number) => void;
  setHapticFeedback: (enabled: boolean) => void;
  resetSettings: () => void;
}

const defaultSettings = {
  notifications: {
    push: true,
    anomaly: true,
    dailyReport: true,
  },
  darkMode: true,
  autoRefresh: true,
  refreshInterval: 5,
  hapticFeedback: true,
};

export const useSettingsStore = create<SettingsState>()(
  persist(
    (set) => ({
      ...defaultSettings,

      setNotifications: (settings) =>
        set({ notifications: settings }),

      setDarkMode: (enabled) =>
        set({ darkMode: enabled }),

      setAutoRefresh: (enabled) =>
        set({ autoRefresh: enabled }),

      setRefreshInterval: (seconds) =>
        set({ refreshInterval: seconds }),

      setHapticFeedback: (enabled) =>
        set({ hapticFeedback: enabled }),

      resetSettings: () =>
        set(defaultSettings),
    }),
    {
      name: 'sludge-ai-settings',
      storage: createJSONStorage(() => AsyncStorage),
    }
  )
);
