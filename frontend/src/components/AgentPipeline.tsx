import { useEffect, useMemo, useRef, type ComponentType } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { cn } from '@/lib/utils'
import type { AgentStep, AgentStreamEvent } from '@/types'
import {
  BarChart3, Shield, TrendingUp, Moon, Briefcase, CheckCircle2, Loader2,
  Zap, ArrowRight,
} from 'lucide-react'

const AGENT_CONFIGS: Omit<AgentStep, 'status' | 'output' | 'streamedText'>[] = [
  {
    id: 'spending',
    name: 'Data Intake',
    role: 'Loading and analyzing your transaction history...',
    icon: 'BarChart3',
    color: '#67E8F9',
  },
  {
    id: 'profiler',
    name: 'Client Profiler',
    role: 'Building your investment profile, constraints, and risk band...',
    icon: 'Shield',
    color: '#4F7CFF',
  },
  {
    id: 'researcher',
    name: 'Market Researcher',
    role: 'Fetching market data, prices, and news for evidence-based analysis...',
    icon: 'TrendingUp',
    color: '#7AA2FF',
  },
  {
    id: 'screener',
    name: 'Halal Screener',
    role: 'Running Shariah compliance screening on the instrument universe...',
    icon: 'Moon',
    color: '#A8B8FF',
  },
  {
    id: 'builder',
    name: 'Portfolio Builder',
    role: 'Constructing and validating your optimal portfolio allocation...',
    icon: 'Briefcase',
    color: '#67E8F9',
  },
]

const IconMap: Record<string, ComponentType<any>> = {
  BarChart3, Shield, TrendingUp, Moon, Briefcase,
}

const STAGE_INDEX = AGENT_CONFIGS.reduce<Record<string, number>>((acc, stage, index) => {
  acc[stage.id] = index
  return acc
}, {})

interface AgentPipelineProps {
  isRunning: boolean
  events: AgentStreamEvent[]
}

export default function AgentPipeline({ isRunning, events }: AgentPipelineProps) {
  const scrollRef = useRef<HTMLDivElement>(null)

  const agents = useMemo<AgentStep[]>(() => {
    const base: AgentStep[] = AGENT_CONFIGS.map((a) => ({
      ...a,
      status: 'waiting',
      output: '',
      streamedText: '',
    }))

    for (const event of events) {
      const idx = STAGE_INDEX[event.stage]
      if (idx === undefined) continue
      const agent = base[idx]
      const message = event.message || ''

      if (event.type === 'stage_start') {
        if (agent.status === 'waiting') agent.status = 'active'
        // Show start message as current status (replace, don't accumulate)
        agent.streamedText = message
        continue
      }

      if (event.type === 'stage_update') {
        agent.status = 'streaming'
        // Always replace with latest — avoids duplicates and stale lines
        agent.streamedText = message
        continue
      }

      if (event.type === 'stage_done') {
        agent.status = 'done'
        agent.output = message
        agent.streamedText = message
        continue
      }

      if (event.type === 'stage_error') {
        agent.status = 'done'
        agent.output = `⚠ ${message}`
        agent.streamedText = message
      }
    }

    return base
  }, [events])

  const currentAgent = useMemo(() => {
    for (let i = events.length - 1; i >= 0; i--) {
      const idx = STAGE_INDEX[events[i].stage]
      if (idx !== undefined) return idx
    }
    return -1
  }, [events])

  useEffect(() => {
    if (scrollRef.current && currentAgent >= 0) {
      const el = scrollRef.current.children[currentAgent] as HTMLElement
      el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    }
  }, [currentAgent])

  return (
    <div className="space-y-3" ref={scrollRef}>
      <div className="relative">
        {agents.map((agent, idx) => {
          const Icon = IconMap[agent.icon] || Briefcase
          const isActive = agent.status === 'active' || agent.status === 'streaming'
          const isDone = agent.status === 'done'
          const isWaiting = agent.status === 'waiting'

          return (
            <motion.div
              key={agent.id}
              initial={{ opacity: 0, x: -30 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: idx * 0.08, duration: 0.35 }}
              className="mb-3"
            >
              {idx < agents.length - 1 && (
                <div
                  className="absolute left-6 ml-[1px] h-3 w-px"
                  style={{
                    top: `calc(${idx * 100}% + 3rem)`,
                    background: isDone ? agent.color : '#283569',
                    transition: 'background 0.5s',
                  }}
                />
              )}

              <div
                className={cn(
                  'rounded-xl border p-4 transition-all duration-500',
                  isActive && 'border-[#67E8F9]/30 glow-sage bg-[#0C1230]',
                  isDone && 'border-[#67E8F9]/20 bg-[#67E8F9]/5',
                  isWaiting && 'border-[#283569] bg-[#0C1230]/50 opacity-50',
                  !isActive && !isDone && !isWaiting && 'border-[#283569] bg-card',
                )}
              >
                <div className="flex items-center gap-3 mb-2">
                  <div
                    className={cn(
                      'w-10 h-10 rounded-lg flex items-center justify-center transition-all duration-500',
                      isActive && 'animate-pulse',
                    )}
                    style={{
                      background: `${agent.color}20`,
                      boxShadow: isActive ? `0 0 20px ${agent.color}40` : 'none',
                    }}
                  >
                    {isDone ? (
                      <CheckCircle2 className="w-5 h-5 text-[#67E8F9]" />
                    ) : isActive ? (
                      <Loader2 className="w-5 h-5 animate-spin" style={{ color: agent.color }} />
                    ) : (
                      <Icon className="w-5 h-5" style={{ color: agent.color }} />
                    )}
                  </div>

                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <h3 className="font-semibold text-sm text-[#EAF0FF]">{agent.name}</h3>
                      {isActive && isRunning && (
                        <motion.div
                          initial={{ scale: 0 }}
                          animate={{ scale: 1 }}
                          className="flex items-center gap-1 text-xs text-[#67E8F9]"
                        >
                          <Zap className="w-3 h-3" />
                          <span>LIVE</span>
                        </motion.div>
                      )}
                      {isDone && <span className="text-xs text-[#67E8F9]/70">Complete</span>}
                    </div>
                    {isWaiting && (
                      <p className="text-xs text-[#9AA8D9] truncate">{agent.role}</p>
                    )}
                  </div>

                  {idx < agents.length - 1 && isDone && (
                    <ArrowRight className="w-4 h-4 text-[#67E8F9]/50" />
                  )}
                </div>

                <AnimatePresence>
                  {(isActive || isDone) && (
                    <motion.div
                      initial={{ height: 0, opacity: 0 }}
                      animate={{ height: 'auto', opacity: 1 }}
                      exit={{ height: 0, opacity: 0 }}
                      transition={{ duration: 0.25 }}
                      className="overflow-hidden"
                    >
                      <div className="mt-2 rounded-lg bg-[#050816]/80 border border-[#283569]/50 p-3 font-mono text-xs leading-relaxed">
                        {isDone ? (
                          <motion.div
                            initial={{ opacity: 0 }}
                            animate={{ opacity: 1 }}
                            className="text-[#9AA8D9]"
                          >
                            <span className="text-[#67E8F9]/40 mr-2">{'>'}</span>
                            {agent.output || agent.streamedText}
                          </motion.div>
                        ) : (
                          <div className="text-[#EAF0FF]/80">
                            <span className="text-[#67E8F9]/40 mr-2">{'>'}</span>
                            {agent.streamedText}
                            <span className="animate-cursor" />
                          </div>
                        )}
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>
            </motion.div>
          )
        })}
      </div>
    </div>
  )
}
