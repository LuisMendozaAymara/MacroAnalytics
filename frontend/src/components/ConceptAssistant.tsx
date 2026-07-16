'use client'

import { useEffect, useRef, useState } from 'react'
import { askAssistant, getOrCreateSessionId } from '@/lib/api'
import { sanitizeUserText } from '@/lib/userText'
import { useLearningProfile } from '@/context/LearningProfileContext'
import type { AssistantAnswer, AssistantSource } from '@/types'

interface Message {
  role: 'user' | 'assistant'
  text: string
  sources?: AssistantSource[]
  usedLlm?: boolean
}

const SUGGESTIONS = [
  '¿Qué es la inflación y por qué me afecta?',
  '¿Por qué no hay datos del mes actual?',
  '¿Se puede ver la inflación por departamento?',
  '¿Qué mide la tasa de referencia del BCRP?',
]

const SOURCE_LABEL: Record<AssistantSource['doc_type'], string> = {
  glossary: 'Glosario',
  methodology: 'Metodología',
  series: 'Indicador',
}

const SOURCE_COLOR: Record<AssistantSource['doc_type'], string> = {
  glossary: '#2dd4bf',
  methodology: '#a78bfa',
  series: '#3d8fd4',
}

export default function ConceptAssistant() {
  const { info } = useLearningProfile()
  const [open, setOpen] = useState(false)
  const [input, setInput] = useState('')
  const [messages, setMessages] = useState<Message[]>([])
  const [loading, setLoading] = useState(false)
  const scrollRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight
    }
  }, [messages, loading, open])

  async function send(question: string) {
    const q = question.trim()
    if (!q || loading) return
    setInput('')
    setMessages(prev => [...prev, { role: 'user', text: q }])
    setLoading(true)
    try {
      const res: AssistantAnswer = await askAssistant(q, info.id, getOrCreateSessionId())
      setMessages(prev => [
        ...prev,
        { role: 'assistant', text: res.answer, sources: res.sources, usedLlm: res.used_llm },
      ])
    } catch (e: unknown) {
      setMessages(prev => [
        ...prev,
        {
          role: 'assistant',
          text: e instanceof Error ? e.message : 'Ocurrió un error al consultar el asistente.',
        },
      ])
    } finally {
      setLoading(false)
    }
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    send(input)
  }

  return (
    <>
      {/* Botón flotante */}
      <button
        type="button"
        onClick={() => setOpen(o => !o)}
        aria-label="Asistente económico"
        className="fixed bottom-5 right-5 z-40 flex items-center gap-2 rounded-full px-4 py-3 shadow-lg transition-transform hover:scale-105 active:scale-95"
        style={{ backgroundColor: info.accent, color: '#0b1220' }}
      >
        <span className="text-lg leading-none">{open ? '✕' : '💬'}</span>
        {!open && <span className="text-sm font-semibold hidden sm:inline">Asistente</span>}
      </button>

      {/* Panel */}
      {open && (
        <div className="fixed bottom-20 right-5 z-40 w-[92vw] max-w-[400px] h-[70vh] max-h-[560px] flex flex-col rounded-2xl border border-bcrp-dark-border bg-bcrp-dark-surface shadow-2xl overflow-hidden">
          <header
            className="px-4 py-3 border-b border-bcrp-dark-border flex items-center gap-2"
            style={{ backgroundColor: `${info.accent}14` }}
          >
            <span className="text-lg">{info.emoji}</span>
            <div className="flex-1 min-w-0">
              <p className="text-sm font-semibold text-bcrp-dark-text leading-tight">
                Asistente económico
              </p>
              <p className="text-[11px] text-bcrp-dark-muted truncate">
                Conceptos económicos · perfil {info.label}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="text-bcrp-dark-muted hover:text-bcrp-dark-text text-sm px-2"
              aria-label="Cerrar"
            >
              ✕
            </button>
          </header>

          <div ref={scrollRef} className="flex-1 overflow-y-auto px-4 py-4 space-y-3">
            {messages.length === 0 && (
              <div className="space-y-3">
                <p className="text-xs text-bcrp-dark-muted leading-relaxed">
                  Pregúntame sobre conceptos económicos, cómo interpretar los indicadores o qué
                  datos publica el BCRP. Respondo según tu nivel de aprendizaje.
                </p>
                <div className="flex flex-col gap-2">
                  {SUGGESTIONS.map(s => (
                    <button
                      key={s}
                      type="button"
                      onClick={() => send(s)}
                      className="text-left text-xs text-bcrp-dark-text bg-bcrp-dark-elevated/60 hover:bg-bcrp-dark-elevated border border-bcrp-dark-border rounded-card px-3 py-2 transition-colors"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((m, i) => (
              <div
                key={i}
                className={m.role === 'user' ? 'flex justify-end' : 'flex justify-start'}
              >
                <div
                  className={
                    m.role === 'user'
                      ? 'max-w-[85%] rounded-2xl rounded-br-sm px-3 py-2 text-sm text-bcrp-dark-bg'
                      : 'max-w-[90%] rounded-2xl rounded-bl-sm px-3 py-2 text-sm text-bcrp-dark-text bg-bcrp-dark-elevated/70 border border-bcrp-dark-border'
                  }
                  style={m.role === 'user' ? { backgroundColor: info.accent } : undefined}
                >
                  <p className="leading-relaxed whitespace-pre-line">
                    {m.role === 'assistant' ? sanitizeUserText(m.text) : m.text}
                  </p>
                  {m.sources && m.sources.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {m.sources.slice(0, 5).map((s, j) => (
                        <span
                          key={`${s.ref_id}-${j}`}
                          className="text-[10px] rounded-full px-2 py-0.5 border"
                          style={{
                            color: SOURCE_COLOR[s.doc_type],
                            borderColor: `${SOURCE_COLOR[s.doc_type]}55`,
                            backgroundColor: `${SOURCE_COLOR[s.doc_type]}14`,
                          }}
                          title={SOURCE_LABEL[s.doc_type]}
                        >
                          {s.title}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}

            {loading && (
              <div className="flex justify-start">
                <div className="rounded-2xl rounded-bl-sm px-3 py-2 bg-bcrp-dark-elevated/70 border border-bcrp-dark-border">
                  <div className="flex gap-1">
                    <span className="w-1.5 h-1.5 rounded-full bg-bcrp-dark-muted animate-bounce [animation-delay:-0.3s]" />
                    <span className="w-1.5 h-1.5 rounded-full bg-bcrp-dark-muted animate-bounce [animation-delay:-0.15s]" />
                    <span className="w-1.5 h-1.5 rounded-full bg-bcrp-dark-muted animate-bounce" />
                  </div>
                </div>
              </div>
            )}
          </div>

          <form
            onSubmit={handleSubmit}
            className="border-t border-bcrp-dark-border p-3 flex items-end gap-2"
          >
            <textarea
              value={input}
              onChange={e => setInput(e.target.value)}
              onKeyDown={e => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  send(input)
                }
              }}
              placeholder="Escribe tu pregunta…"
              rows={1}
              className="flex-1 resize-none bg-bcrp-dark-elevated/60 border border-bcrp-dark-border rounded-card px-3 py-2 text-sm text-bcrp-dark-text placeholder:text-bcrp-dark-muted focus:outline-none focus:border-bcrp-blue max-h-24"
            />
            <button
              type="submit"
              disabled={loading || !input.trim()}
              className="rounded-card px-3 py-2 text-sm font-semibold text-bcrp-dark-bg disabled:opacity-40 transition-opacity"
              style={{ backgroundColor: info.accent }}
            >
              Enviar
            </button>
          </form>
        </div>
      )}
    </>
  )
}
