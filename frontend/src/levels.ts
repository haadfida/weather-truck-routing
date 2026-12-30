import type { LevelName } from './api'

/** Risk levels in the order the server numbers them, then Unknown. */
export const LEVELS: { name: LevelName; label: string; color: string; textColor: string }[] = [
  { name: 'low', label: 'Low', color: '#3f9d63', textColor: '#ffffff' },
  { name: 'moderate', label: 'Moderate', color: '#f2b82e', textColor: '#16272d' },
  { name: 'high', label: 'High', color: '#ee7623', textColor: '#16272d' },
  { name: 'severe', label: 'Severe', color: '#cc2936', textColor: '#ffffff' },
  { name: 'no_travel', label: 'No Travel', color: '#5b1a68', textColor: '#ffffff' },
  { name: 'unknown', label: 'Unknown', color: '#8b959a', textColor: '#16272d' },
]

export const UNKNOWN_NUMBER = LEVELS.length - 1

export function levelInfo(name: LevelName) {
  return LEVELS.find((level) => level.name === name)!
}
