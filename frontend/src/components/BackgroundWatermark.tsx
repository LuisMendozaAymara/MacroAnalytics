'use client'

import { useState } from 'react'

/**
 * Marca de agua a pantalla completa, fija al hacer scroll (position: fixed).
 * Archivo: frontend/public/logo.png
 */
export default function BackgroundWatermark() {
  const [missing, setMissing] = useState(false)

  if (missing) return null

  return (
    <div
      className="fixed inset-0 z-0 pointer-events-none flex items-center justify-center p-[2vmin]"
      aria-hidden
    >
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src="/logo.png"
        alt=""
        className="w-[96vw] h-[90dvh] max-w-full object-contain object-center select-none opacity-[0.08]"
        onError={() => setMissing(true)}
      />
    </div>
  )
}
