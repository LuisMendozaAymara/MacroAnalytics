export type LearningLevel = 'ciudadano' | 'estudiante' | 'profesional'

export interface LevelInfo {
  id: LearningLevel
  label: string
  tagline: string
  description: string
  emoji: string
  accent: string
  /** Muestra explicación en lenguaje muy simple */
  simplify: boolean
  /** Glosario visible por defecto */
  glossaryOpen: boolean
}

export const LEVELS: LevelInfo[] = [
  {
    id: 'ciudadano',
    label: 'Ciudadano curioso',
    tagline: 'Quiero entender la economía sin tecnicismos',
    description:
      'Explicaciones en lenguaje cotidiano, con analogías y el glosario siempre a la vista.',
    emoji: '🧭',
    accent: '#2dd4bf',
    simplify: true,
    glossaryOpen: true,
  },
  {
    id: 'estudiante',
    label: 'Estudiante',
    tagline: 'Estoy aprendiendo conceptos económicos',
    description:
      'Explicaciones claras con los términos correctos y definiciones a un clic para reforzar lo aprendido.',
    emoji: '🎓',
    accent: '#3d8fd4',
    simplify: false,
    glossaryOpen: true,
  },
  {
    id: 'profesional',
    label: 'Analista / Profesional',
    tagline: 'Manejo el lenguaje técnico',
    description:
      'Informe técnico completo, sin simplificaciones. El glosario queda disponible pero contraído.',
    emoji: '📈',
    accent: '#a78bfa',
    simplify: false,
    glossaryOpen: false,
  },
]

const STORAGE_KEY = 'macroanalytics:learning_level'

export function getLevelInfo(level: LearningLevel): LevelInfo {
  return LEVELS.find(l => l.id === level) ?? LEVELS[0]
}

export function getStoredLevel(): LearningLevel | null {
  if (typeof window === 'undefined') return null
  const raw = window.localStorage.getItem(STORAGE_KEY)
  if (raw && LEVELS.some(l => l.id === raw)) return raw as LearningLevel
  return null
}

export function storeLevel(level: LearningLevel): void {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(STORAGE_KEY, level)
  } catch {
    /* ignore */
  }
}
