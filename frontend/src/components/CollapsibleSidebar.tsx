'use client'

import { useEffect, useState } from 'react'

const STORAGE_KEY = 'bcrp_sidebar_open'

interface Props {
  children: React.ReactNode
  main: React.ReactNode
}

export default function CollapsibleSidebar({ children, main }: Props) {
  const [open, setOpen] = useState(true)

  useEffect(() => {
    const stored = localStorage.getItem(STORAGE_KEY)
    if (stored !== null) {
      setOpen(stored === 'true')
    }
  }, [])

  function toggle() {
    setOpen(prev => {
      const next = !prev
      localStorage.setItem(STORAGE_KEY, String(next))
      return next
    })
  }

  return (
    <div className="relative flex gap-0 min-h-0">
      <aside
        className={`shrink-0 overflow-hidden transition-all duration-300 ease-in-out ${
          open ? 'w-[320px] opacity-100 mr-5' : 'w-0 opacity-0 mr-0'
        }`}
        aria-hidden={!open}
      >
        <div className="w-[320px] space-y-5">{children}</div>
      </aside>

      <button
        type="button"
        onClick={toggle}
        title={open ? 'Ocultar panel' : 'Mostrar panel'}
        aria-expanded={open}
        className={`absolute z-20 top-2 flex items-center justify-center w-7 h-7 rounded-card border border-bcrp-dark-border bg-bcrp-dark-surface text-bcrp-dark-muted hover:text-bcrp-blue hover:border-bcrp-blue/50 transition-all duration-300 ${
          open ? 'lg:left-[268px] left-0' : 'left-0'
        }`}
      >
        <span className="text-xs leading-none">{open ? '‹' : '›'}</span>
      </button>

      <section className="flex-1 min-w-0">{main}</section>
    </div>
  )
}
