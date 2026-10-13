import type { ReactNode } from 'react'

export interface LegendItem {
  label: string
  color: string
  /** line = trazo continuo, dash = punteado, box = cuadrado (barras, porciones). */
  kind: 'line' | 'dash' | 'box'
}

/** Leyenda HTML compartida por todos los gráficos; `trailing` va al final (p. ej. ayuda de zoom). */
export default function ChartLegend({
  items,
  align = 'start',
  trailing,
}: {
  items: readonly LegendItem[]
  align?: 'start' | 'center'
  trailing?: ReactNode
}) {
  if (items.length === 0 && !trailing) return null
  return (
    <div
      className={`flex flex-wrap items-center gap-x-4 gap-y-1 px-2 py-1 text-[10px] text-bcrp-dark-muted ${
        align === 'center' ? 'justify-center' : ''
      }`}
    >
      {items.map((item, i) => (
        // Clave por posición: dos series pueden compartir etiqueta visible.
        <span key={`${i}-${item.label}`} className="flex items-center gap-1.5">
          {item.kind === 'box' ? (
            <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: item.color }} />
          ) : (
            <span
              className="inline-block w-4 border-t-2"
              style={{ borderColor: item.color, borderTopStyle: item.kind === 'dash' ? 'dashed' : 'solid' }}
            />
          )}
          {item.label}
        </span>
      ))}
      {trailing && <span className="ml-auto flex items-center gap-2">{trailing}</span>}
    </div>
  )
}
