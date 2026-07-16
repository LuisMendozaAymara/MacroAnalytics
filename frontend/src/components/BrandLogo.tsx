'use client'

import Image from 'next/image'
import { useState } from 'react'

interface Props {
  onHome?: () => void
}

export default function BrandLogo({ onHome }: Props) {
  const [missing, setMissing] = useState(false)

  const image = missing ? (
    <span className="text-[10px] font-medium uppercase tracking-wider text-bcrp-dark-subtle">
      MacroAnalytics
    </span>
  ) : (
    <Image
      src="/logo.png"
      alt="MacroAnalytics"
      fill
      className="object-contain object-left"
      sizes="220px"
      priority
      onError={() => setMissing(true)}
    />
  )

  const className =
    'relative h-16 w-[180px] shrink-0 rounded-md transition-opacity hover:opacity-85 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-bcrp-blue'

  if (onHome) {
    return (
      <button
        type="button"
        onClick={onHome}
        className={`${className} ${missing ? 'flex items-center justify-center border border-bcrp-dark-border bg-bcrp-dark-elevated/50' : ''}`}
        aria-label="Volver al inicio"
        title="Inicio"
      >
        {image}
      </button>
    )
  }

  return (
    <div className={`${className} ${missing ? 'flex items-center justify-center border border-dashed border-bcrp-dark-border bg-bcrp-dark-elevated/50' : ''}`}>
      {image}
    </div>
  )
}
