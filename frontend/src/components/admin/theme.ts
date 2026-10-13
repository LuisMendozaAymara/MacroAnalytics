import { CHART_COLORS } from '@/lib/chartTheme'

/**
 * Colores del panel de administración: superficies propias del panel y acentos
 * tomados del kit de gráficos, para que KPIs, insignias y gráficos compartan tono.
 */
export const ADMIN_PALETTE = {
  // Superficies
  bg: '#0d1117',
  sidebar: '#010409',
  panel: '#161b22',
  border: '#30363d',
  text: '#e6edf3',
  muted: '#8b949e',
  // Acentos
  blue: CHART_COLORS.blue,
  green: CHART_COLORS.green,
  amber: CHART_COLORS.amber,
  purple: CHART_COLORS.violet,
  teal: CHART_COLORS.teal,
  pink: CHART_COLORS.pink,
  red: CHART_COLORS.red,
} as const
