export type LearningLevel = 'ciudadano' | 'estudiante' | 'profesional'

/** KPIs disponibles en la cabecera del dashboard (ver `computeKpis`). */
export type KpiKey = 'last' | 'change' | 'yoy' | 'yoyOrChange' | 'vsAvg5' | 'trend' | 'updated'

/** Controles del gráfico principal (HeroChart). */
export type HeroControl = 'level' | 'mom' | 'yoy' | 'base100' | 'ma' | 'trend'

/** Texto de apoyo bajo cada KPI. */
export type KpiCaption = 'plain' | 'whatItMeasures' | 'technical'

/** Qué muestra el dashboard para cada perfil. */
export interface LevelLayout {
  /** KPIs en orden de aparición. */
  kpiKeys: KpiKey[]
  kpiCaption: KpiCaption
  /** Fila compacta de estadísticas (volatilidad, mín/máx, percentil). */
  showStatsRow: boolean
  /** Controles del gráfico principal; los botones de rango siempre se muestran. */
  heroControls: HeroControl[]
  /** El informe va antes que los KPIs. */
  reportFirst: boolean
  /** El informe largo se muestra recortado con botón «Ver informe completo». */
  reportCollapsed: boolean
  showChallenge: boolean
}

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
  layout: LevelLayout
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
    layout: {
      kpiKeys: ['last', 'yoyOrChange', 'trend'],
      kpiCaption: 'plain',
      showStatsRow: false,
      heroControls: ['level', 'yoy'],
      reportFirst: true,
      reportCollapsed: true,
      showChallenge: true,
    },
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
    layout: {
      kpiKeys: ['last', 'yoyOrChange', 'trend', 'vsAvg5'],
      kpiCaption: 'whatItMeasures',
      showStatsRow: false,
      heroControls: ['level', 'mom', 'yoy', 'ma'],
      reportFirst: false,
      reportCollapsed: true,
      showChallenge: true,
    },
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
    layout: {
      kpiKeys: ['last', 'change', 'yoy', 'vsAvg5', 'trend', 'updated'],
      kpiCaption: 'technical',
      showStatsRow: true,
      heroControls: ['level', 'mom', 'yoy', 'base100', 'ma', 'trend'],
      reportFirst: false,
      reportCollapsed: false,
      showChallenge: false,
    },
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
