'use client'

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import {
  getLevelInfo,
  getStoredLevel,
  storeLevel,
  type LearningLevel,
  type LevelInfo,
} from '@/lib/learningProfile'

interface LearningProfileValue {
  ready: boolean
  level: LearningLevel | null
  info: LevelInfo
  hasChosen: boolean
  setLevel: (level: LearningLevel) => void
}

const LearningProfileContext = createContext<LearningProfileValue | null>(null)

export function LearningProfileProvider({ children }: { children: React.ReactNode }) {
  const [ready, setReady] = useState(false)
  const [level, setLevelState] = useState<LearningLevel | null>(null)

  useEffect(() => {
    setLevelState(getStoredLevel())
    setReady(true)
  }, [])

  const setLevel = useCallback((next: LearningLevel) => {
    setLevelState(next)
    storeLevel(next)
  }, [])

  const value = useMemo<LearningProfileValue>(
    () => ({
      ready,
      level,
      info: getLevelInfo(level ?? 'ciudadano'),
      hasChosen: level !== null,
      setLevel,
    }),
    [ready, level, setLevel],
  )

  return (
    <LearningProfileContext.Provider value={value}>{children}</LearningProfileContext.Provider>
  )
}

export function useLearningProfile(): LearningProfileValue {
  const ctx = useContext(LearningProfileContext)
  if (!ctx) throw new Error('useLearningProfile debe usarse dentro de LearningProfileProvider')
  return ctx
}
