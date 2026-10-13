import type { ReactNode } from 'react'

/** Color del botón activo. Clases literales para que Tailwind las detecte. */
const TONES = {
  cyan: 'bg-bcrp-cyan text-bcrp-dark-bg',
  blue: 'bg-bcrp-blue text-white',
  amber: 'bg-bcrp-amber text-bcrp-dark-bg',
  teal: 'bg-bcrp-teal text-bcrp-dark-bg',
  violet: 'bg-bcrp-violet text-white border-bcrp-violet',
} as const

export type SegmentedTone = keyof typeof TONES

/**
 * Botón de selector segmentado (rango, transformación, modo…) compartido por
 * los gráficos. `outlined` añade borde (interruptores sueltos como "Tendencia").
 */
export default function SegmentedButton({
  active,
  onClick,
  tone = 'blue',
  activeClass,
  outlined = false,
  title,
  className = '',
  children,
}: {
  active: boolean
  onClick: () => void
  tone?: SegmentedTone
  /** Reemplaza las clases del tono cuando está activo. */
  activeClass?: string
  outlined?: boolean
  title?: string
  className?: string
  children: ReactNode
}) {
  const state = active
    ? `${activeClass ?? TONES[tone]} font-semibold`
    : `text-bcrp-dark-muted hover:text-bcrp-dark-text ${
        outlined ? 'border-bcrp-dark-border' : 'hover:bg-bcrp-dark-elevated'
      }`
  return (
    <button
      type="button"
      onClick={onClick}
      title={title}
      aria-pressed={active}
      className={`px-2 py-1 text-[11px] rounded transition-colors ${outlined ? 'border' : ''} ${state} ${className}`}
    >
      {children}
    </button>
  )
}
