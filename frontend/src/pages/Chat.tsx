import { useState, useRef, useEffect, useCallback, type ReactNode } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Meteors } from '@/components/ui/meteors'
import { useApp } from '@/context/AppContext'
import { balanceApi } from '@/api/client'
import type { ChatMessage } from '@/types'
import {
  Send, Trash2, Loader2, Bot, User,
  Sparkles, BrainCircuit, ChevronDown, ChevronRight
} from 'lucide-react'

const API_URL = import.meta.env.VITE_API_URL || '/api'

// ─── Markdown renderer ──────────────────────────────────────────────
function renderMarkdown(text: string) {
  return text.split('\n').map((line, i) => {
    const parts: ReactNode[] = []
    let remaining = line
    let key = 0

    while (remaining.length > 0) {
      const boldMatch = remaining.match(/\*\*(.+?)\*\*/)
      const italicMatch = remaining.match(/(?<!\*)\*([^*]+?)\*(?!\*)/)
      const codeMatch = remaining.match(/`([^`]+?)`/)

      const matches = [
        boldMatch ? { m: boldMatch, type: 'bold' as const } : null,
        italicMatch ? { m: italicMatch, type: 'italic' as const } : null,
        codeMatch ? { m: codeMatch, type: 'code' as const } : null,
      ].filter(Boolean).sort((a, b) => a!.m.index! - b!.m.index!)

      if (matches.length === 0) {
        parts.push(remaining)
        break
      }

      const first = matches[0]!
      const idx = first.m.index!
      if (idx > 0) parts.push(remaining.slice(0, idx))

      if (first.type === 'bold') {
        parts.push(<strong key={key++} className="font-semibold text-[#67E8F9]">{first.m[1]}</strong>)
      } else if (first.type === 'italic') {
        parts.push(<em key={key++}>{first.m[1]}</em>)
      } else {
        parts.push(<code key={key++} className="bg-[#283569] px-1.5 py-0.5 rounded text-sm">{first.m[1]}</code>)
      }

      remaining = remaining.slice(idx + first.m[0].length)
    }

    return (
      <span key={i}>
        {i > 0 && <br />}
        {parts}
      </span>
    )
  })
}

// ─── Collapsible thinking block ──────────────────────────────────────
function ThinkingBlock({ text, streaming }: { text: string; streaming?: boolean }) {
  const [open, setOpen] = useState(streaming ?? false)

  // Auto-open while streaming
  useEffect(() => {
    if (streaming) setOpen(true)
  }, [streaming])

  if (!text) return null

  return (
    <div className="mb-2">
      <button
        onClick={() => setOpen(o => !o)}
        className="flex items-center gap-1.5 text-xs text-[#A8B8FF]/70 hover:text-[#A8B8FF] transition-colors group"
      >
        {open
          ? <ChevronDown className="w-3 h-3" />
          : <ChevronRight className="w-3 h-3" />
        }
        <BrainCircuit className="w-3 h-3" />
        <span>Reasoning</span>
        {streaming && <Loader2 className="w-3 h-3 animate-spin ml-1" />}
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2 }}
            className="overflow-hidden"
          >
            <div className="mt-1.5 pl-3 border-l-2 border-[#A8B8FF]/20 text-[13px] text-[#9AA8D9] leading-relaxed max-h-60 overflow-y-auto">
              {renderMarkdown(text)}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

// ─── Main Chat component ─────────────────────────────────────────────
export default function Chat() {
  const { userId, dataSource, chatMessages, setChatMessages } = useApp()
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [aiOnline, setAiOnline] = useState<boolean | null>(null)
  // Track whether we're currently streaming thinking vs text
  const [streamingThinking, setStreamingThinking] = useState(false)
  const scrollRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  // Check Gemini API status on mount
  useEffect(() => {
    balanceApi.getChatStatus()
      .then(res => setAiOnline(res.data.online))
      .catch(() => setAiOnline(false))
  }, [])

  // Auto-scroll to bottom when messages change
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight
    }
  }, [chatMessages, streamingThinking])

  // Load server-side history only if local state is empty and user has data
  useEffect(() => {
    if (chatMessages.length > 0 || !dataSource || !userId) return
    balanceApi.getChatHistory(userId)
      .then(res => {
        if (res.data.messages?.length) {
          setChatMessages(res.data.messages)
        }
      })
      .catch(() => {})
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [userId, dataSource])

  const handleSend = useCallback(async () => {
    const text = input.trim()
    if (!text || loading) return

    // Require an active data session — prevents leaking another session's data
    if (!dataSource || !userId) {
      setChatMessages(prev => [...prev,
        { role: 'user', content: text },
        { role: 'assistant', content: 'Please upload a bank statement first from the Dashboard so I have your financial data to work with.' },
      ])
      setInput('')
      return
    }

    const id = userId
    const source = dataSource

    setInput('')
    setChatMessages(prev => [...prev, { role: 'user', content: text }])
    setLoading(true)
    setStreamingThinking(false)

    // Add placeholder assistant message for streaming
    setChatMessages(prev => [...prev, { role: 'assistant', content: '', thinking: '' }])

    try {
      const resp = await fetch(`${API_URL}/chat/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_id: id, message: text, data_source: source }),
      })

      if (!resp.ok || !resp.body) {
        // Fallback to non-streaming
        const fallback = await balanceApi.sendChatMessage({ user_id: id, message: text, data_source: source })
        setChatMessages(prev => {
          const updated = [...prev]
          updated[updated.length - 1] = { role: 'assistant', content: fallback.data.reply }
          return updated
        })
        setLoading(false)
        return
      }

      const reader = resp.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop() || ''

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            const data = line.slice(6)
            if (data === '[DONE]') break
            try {
              const parsed = JSON.parse(data)
              const token = parsed.token
              const type = parsed.type || 'text'

              if (!token) continue

              if (type === 'thinking') {
                setStreamingThinking(true)
                setChatMessages(prev => {
                  const updated = [...prev]
                  const last = updated[updated.length - 1]
                  updated[updated.length - 1] = {
                    ...last,
                    thinking: (last.thinking || '') + token,
                  }
                  return updated
                })
              } else {
                // Once text starts, thinking is done
                if (streamingThinking) setStreamingThinking(false)
                setChatMessages(prev => {
                  const updated = [...prev]
                  const last = updated[updated.length - 1]
                  updated[updated.length - 1] = {
                    ...last,
                    content: last.content + token,
                  }
                  return updated
                })
              }
            } catch { /* ignore malformed SSE */ }
          }
        }
      }
    } catch {
      setChatMessages(prev => {
        const updated = [...prev]
        updated[updated.length - 1] = {
          role: 'assistant',
          content: 'Failed to connect to the AI service. Please check your connection and try again.',
        }
        return updated
      })
    }

    setStreamingThinking(false)
    setLoading(false)
    inputRef.current?.focus()
  }, [input, loading, userId, dataSource, setChatMessages, streamingThinking])

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  const handleClear = async () => {
    const id = userId || 1
    try {
      await balanceApi.clearChatHistory(id)
    } catch {}
    setChatMessages([])
  }

  return (
    <div className="max-w-3xl mx-auto flex flex-col h-[calc(100dvh-7rem)] md:h-[calc(100vh-7rem)]">
      {/* Header */}
      <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }} className="mb-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold">
              <span className="text-gradient">AI Financial Advisor</span>
            </h1>
            <p className="text-[#9AA8D9] text-[15px] mt-1">
              Ask about your finances, portfolio, brokers, fees, taxes &amp; more
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 self-start sm:self-auto">
            <Badge variant="secondary" className="bg-[#A8B8FF]/10 text-[#A8B8FF] border-[#A8B8FF]/20">
              <BrainCircuit className="w-3 h-3 mr-1" /> Gemini Pro
            </Badge>
            {aiOnline !== null && (
              <Badge variant="secondary" className={aiOnline ? 'bg-green-500/10 text-green-400 border-green-500/20' : 'bg-[#FF6B9A]/10 text-[#FF6B9A] border-[#FF6B9A]/20'}>
                <span className={`w-1.5 h-1.5 rounded-full mr-1.5 ${aiOnline ? 'bg-green-400' : 'bg-[#FF6B9A]'}`} />
                {aiOnline ? 'Online' : 'Offline'}
              </Badge>
            )}
          </div>
        </div>
      </motion.div>

      {/* Messages Area */}
      <div className="flex-1 min-h-0 rounded-xl border border-[#283569]/50 bg-[#050816]/50 overflow-hidden flex flex-col">
        <div ref={scrollRef} className="flex-1 overflow-y-auto p-4 space-y-3">
          {chatMessages.length === 0 ? (
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              className="flex flex-col items-center justify-center h-full text-center relative"
            >
              <Meteors count={6} />
              <div className="w-16 h-16 rounded-2xl bg-[#67E8F9]/10 flex items-center justify-center glow-sage mb-4 relative z-10">
                <Sparkles className="w-8 h-8 text-[#67E8F9]" />
              </div>
              <h3 className="text-lg font-semibold text-[#EAF0FF] mb-2 relative z-10">
                Your AI Financial Advisor
              </h3>
              <p className="text-[15px] text-[#9AA8D9] max-w-md relative z-10">
                I know your spending, portfolio, and investment strategy. Ask about brokers, fees,
                taxes, market conditions, or get clarification on your investment advice.
              </p>
              <div className="flex flex-wrap gap-2 mt-4 relative z-10">
                {[
                  'Why was VTI picked for my portfolio?',
                  'Which broker has the lowest fees?',
                  'Explain the tax implications of my portfolio',
                  'How much do I spend on food monthly?',
                  'Is my portfolio halal-compliant?',
                  'What happens if interest rates rise?',
                ].map(suggestion => (
                  <button
                    key={suggestion}
                    onClick={() => { setInput(suggestion); inputRef.current?.focus() }}
                    className="px-3.5 py-2 rounded-lg bg-[#131B45] border border-[#283569] text-sm text-[#A8B8FF] hover:border-[#67E8F9]/30 hover:text-[#EAF0FF] transition-all"
                  >
                    {suggestion}
                  </button>
                ))}
              </div>
            </motion.div>
          ) : (
            <AnimatePresence initial={false}>
              {chatMessages.map((msg, i) => {
                const isLast = i === chatMessages.length - 1
                const isStreamingThis = isLast && loading && msg.role === 'assistant'

                return (
                  <motion.div
                    key={i}
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.2 }}
                    className={`flex gap-3 ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
                  >
                    {msg.role === 'assistant' && (
                      <div className="w-8 h-8 rounded-lg bg-[#67E8F9]/15 flex items-center justify-center shrink-0 mt-1">
                        <Bot className="w-4 h-4 text-[#67E8F9]" />
                      </div>
                    )}
                    <div
                      className={`max-w-[92%] sm:max-w-[80%] rounded-xl px-4 py-3 text-[15px] leading-relaxed ${
                        msg.role === 'user'
                          ? 'bg-[#67E8F9]/15 text-[#EAF0FF] border border-[#67E8F9]/20'
                          : 'bg-[#0C1230] text-[#EAF0FF] border border-[#283569]/50'
                      }`}
                    >
                      {/* Thinking section for assistant messages */}
                      {msg.role === 'assistant' && msg.thinking && (
                        <ThinkingBlock
                          text={msg.thinking}
                          streaming={isStreamingThis && streamingThinking}
                        />
                      )}

                      {/* Main content */}
                      {msg.content ? (
                        renderMarkdown(msg.content)
                      ) : msg.role === 'assistant' ? (
                        <span className="flex items-center gap-2 text-[#9AA8D9]">
                          {msg.thinking ? (
                            <>
                              <BrainCircuit className="w-3 h-3 animate-pulse" /> Reasoning...
                            </>
                          ) : (
                            <>
                              <Loader2 className="w-3 h-3 animate-spin" /> Thinking...
                            </>
                          )}
                        </span>
                      ) : (
                        renderMarkdown(msg.content)
                      )}
                    </div>
                    {msg.role === 'user' && (
                      <div className="w-8 h-8 rounded-lg bg-[#131B45] border border-[#283569] flex items-center justify-center shrink-0 mt-1">
                        <User className="w-4 h-4 text-[#9AA8D9]" />
                      </div>
                    )}
                  </motion.div>
                )
              })}
            </AnimatePresence>
          )}
        </div>

        {/* Input Area */}
        <div className="border-t border-[#283569]/50 p-3 bg-[#050816]">
          <div className="flex gap-2">
            <textarea
              ref={inputRef}
              value={input}
              onChange={e => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={aiOnline === false ? 'AI service is offline — check your API key' : 'Ask about your portfolio, brokers, fees, taxes, spending...'}
              disabled={loading || aiOnline === false}
              rows={1}
              className="flex-1 bg-[#0C1230] border border-[#283569] rounded-lg px-4 py-3 text-[15px] text-[#EAF0FF] placeholder:text-[#9AA8D9] focus:outline-none focus:ring-1 focus:ring-[#67E8F9]/30 resize-none disabled:opacity-50"
            />
            <Button
              onClick={handleSend}
              disabled={!input.trim() || loading || aiOnline === false}
              className="bg-[#67E8F9] hover:bg-[#4F7CFF] text-[#050816] px-4 rounded-lg shrink-0"
            >
              {loading ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Send className="w-4 h-4" />
              )}
            </Button>
          </div>

          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mt-2">
            <span className="text-xs text-[#9AA8D9]">
              Powered by Gemini 3.1 Pro &middot; Expert financial knowledge
            </span>
            {chatMessages.length > 0 && (
              <button
                onClick={handleClear}
                className="flex items-center gap-1.5 text-xs text-[#9AA8D9] hover:text-[#FF6B9A] transition-colors"
              >
                <Trash2 className="w-3 h-3" /> Clear chat
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
