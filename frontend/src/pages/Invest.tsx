import { useCallback, useEffect, useMemo, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import AgentPipeline from '@/components/AgentPipeline'
import { formatMoney } from '@/lib/utils'
import { useApp } from '@/context/AppContext'
import { SpotlightCard } from '@/components/ui/spotlight-card'
import { GlowingBorder } from '@/components/ui/glowing-border'
import { MovingBorderButton } from '@/components/ui/moving-border'
import { Meteors } from '@/components/ui/meteors'
import { AnimatedCounter } from '@/components/ui/animated-counter'
import type { AgentStreamEvent, PortfolioAllocation } from '@/types'
import {
  Sparkles, Loader2, CheckCircle2, TrendingUp,
  AlertCircle, ShieldCheck, Target, Clock,
  DollarSign, MessageSquare, ChevronDown, ChevronUp,
} from 'lucide-react'

const API_URL = import.meta.env.VITE_API_URL || '/api'

const GOALS = [
  { value: 'growth', label: 'Growth', desc: 'Maximize long-term capital appreciation', icon: TrendingUp, color: '#67E8F9' },
  { value: 'income', label: 'Income', desc: 'Generate steady passive income', icon: DollarSign, color: '#7AA2FF' },
  { value: 'preservation', label: 'Preservation', desc: 'Protect capital, minimize risk', icon: ShieldCheck, color: '#A8B8FF' },
] as const

const HORIZONS = [
  { value: 1, label: '1 year' },
  { value: 3, label: '3 years' },
  { value: 5, label: '5 years' },
  { value: 10, label: '10 years' },
  { value: 20, label: '20+ years' },
]

export default function Invest() {
  const {
    userId, user, dataSource, analysis,
    investPhase: phase, setInvestPhase: setPhase,
    investResult: result, setInvestResult: setResult,
    investError: error, setInvestError: setError,
    agentEvents, setAgentEvents,
  } = useApp()
  const [halalOnly, setHalalOnly] = useState<boolean>(user?.halal_preference ?? true)

  // ── Preferences state ──
  const [goal, setGoal] = useState<string>('growth')
  const [horizon, setHorizon] = useState<number>(5)
  const [monthlyAmount, setMonthlyAmount] = useState<string>('')
  const [userPrompt, setUserPrompt] = useState<string>('')
  const [showAdvanced, setShowAdvanced] = useState(false)

  const cur = analysis?.currency
  const fmt = (v: number) => formatMoney(v, cur)

  const latestAgentMessage = useMemo(() => {
    const filtered = agentEvents.filter((event) =>
      ['stage_start', 'stage_update', 'stage_done'].includes(event.type)
    )
    return filtered.length ? filtered[filtered.length - 1].message : ''
  }, [agentEvents])

  useEffect(() => {
    if (typeof user?.halal_preference === 'boolean') {
      setHalalOnly(user.halal_preference)
    }
  }, [user?.halal_preference])

  const handleGenerate = useCallback(async () => {
    const id = userId || 1
    if (!dataSource) return

    setPhase('agents')
    setResult(null)
    setError('')
    setAgentEvents([])

    const preferences: Record<string, any> = {
      goal,
      horizon_years: horizon,
    }
    if (userPrompt.trim()) preferences.user_prompt = userPrompt.trim()
    const parsed = parseFloat(monthlyAmount)
    if (!isNaN(parsed) && parsed > 0) preferences.monthly_contribution = parsed

    try {
      const resp = await fetch(`${API_URL}/recommendations/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_id: id,
          source: dataSource,
          halal_preference: halalOnly,
          ...preferences,
        }),
      })

      if (!resp.ok || !resp.body) {
        let detail = `Recommendation request failed (${resp.status})`
        try { const payload = await resp.json(); detail = payload?.detail || detail } catch {}
        setError(detail)
        setPhase('error')
        return
      }

      const reader = resp.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      let gotTerminal = false

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop() || ''

        for (const line of lines) {
          if (!line.startsWith('data: ')) continue
          const payload = line.slice(6)
          if (payload === '[DONE]') continue

          try {
            const parsed = JSON.parse(payload) as AgentStreamEvent
            if (parsed.type === 'result' && parsed.data) {
              setResult(parsed.data as any)
              setPhase('result')
              gotTerminal = true
            } else if (parsed.type === 'error') {
              setError(parsed.message || 'Recommendation failed. Please try again.')
              setPhase('error')
              gotTerminal = true
            } else if (parsed.type !== 'heartbeat') {
              setAgentEvents((prev) => [...prev, parsed])
            }
          } catch { /* ignore malformed */ }
        }
      }
      if (!gotTerminal) { setError('Stream ended unexpectedly. Please retry.'); setPhase('error') }
    } catch { setError('Recommendation failed. Please try again.'); setPhase('error') }
  }, [dataSource, halalOnly, goal, horizon, monthlyAmount, userPrompt, setError, setPhase, setResult, userId])

  const portfolio = result?.recommendation?.portfolio || []
  const summary = result?.recommendation?.summary || ''
  const strategy = (result?.recommendation?.strategy || {}) as Record<string, any>

  // Extract structured reasoning from the strategy block
  const investmentThesis: string = strategy?.investment_thesis || ''
  const diversificationRationale: string = strategy?.diversification_rationale || ''
  const marketContext: string = strategy?.market_context || ''
  const keyRisks: string[] = Array.isArray(strategy?.key_risks) ? strategy.key_risks : []
  const whatWouldChange: string = strategy?.what_would_change || ''
  const riskMetrics = strategy?.risk_metrics || {}
  const executiveSummary: string = strategy?.executive_summary || ''
  const marketSentiment: string[] = Array.isArray(strategy?.market_sentiment) ? strategy.market_sentiment : []
  const furtherResearch: string[] = Array.isArray(strategy?.further_research) ? strategy.further_research : []

  // Fallback report sections for any extra data from the report block
  const reportSource = (result?.recommendation?.report || {}) as Record<string, any>
  const extraReportSections = useMemo(() => {
    const sections: Array<{ title: string; content: string }> = []
    const skipKeys = new Set(['regime_assessment']) // already shown in market context
    for (const [key, value] of Object.entries(reportSource)) {
      if (value === null || value === undefined || skipKeys.has(key)) continue
      let content = ''
      if (typeof value === 'string') content = value.trim()
      else if (Array.isArray(value)) {
        const lines = value.map((item) => (typeof item === 'string' ? item : JSON.stringify(item))).filter(Boolean)
        content = lines.join('\n')
      } else content = String(value)
      if (!content || content === 'N/A') continue
      const title = key.replace(/_/g, ' ').replace(/\b\w/g, (m) => m.toUpperCase())
      sections.push({ title, content })
    }
    return sections
  }, [reportSource])

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      {/* Header */}
      <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }}>
        <h1 className="text-2xl font-bold">
          <span className="text-gradient">AI Investment Engine</span>
        </h1>
        <p className="text-[#9AA8D9] text-[15px] mt-1.5">
          Tell us your preferences, and our 4 specialized agents will build your portfolio
        </p>
      </motion.div>

      {/* Idle — Preferences Form + CTA */}
      {phase === 'idle' && (
        <motion.div
          initial={{ opacity: 0, scale: 0.95 }}
          animate={{ opacity: 1, scale: 1 }}
          className="space-y-4 relative"
        >
          <Meteors count={8} />

          {!dataSource ? (
            <div className="text-center py-12 relative z-10">
              <h2 className="text-xl font-bold mb-2 text-[#EAF0FF]">No Data Source Selected</h2>
              <p className="text-[#9AA8D9] mb-4">Go to Dashboard and choose a data source first</p>
            </div>
          ) : (
            <div className="relative z-10 space-y-4">
              {/* Goal Selection */}
              <SpotlightCard>
                <h3 className="text-[15px] font-semibold text-[#EAF0FF] mb-3 flex items-center gap-2">
                  <Target className="w-5 h-5 text-[#67E8F9]" />
                  Investment Goal
                </h3>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  {GOALS.map((g) => {
                    const Icon = g.icon
                    const active = goal === g.value
                    return (
                      <button
                        key={g.value}
                        onClick={() => setGoal(g.value)}
                        className={`rounded-xl border p-4 text-left transition-all ${
                          active
                            ? 'border-[#67E8F9]/50 bg-[#67E8F9]/10'
                            : 'border-[#283569] bg-[#0E1538]/50 hover:border-[#4F7CFF]/30'
                        }`}
                      >
                        <Icon className="w-6 h-6 mb-2" style={{ color: g.color }} />
                        <p className={`text-[15px] font-semibold ${active ? 'text-[#67E8F9]' : 'text-[#EAF0FF]'}`}>{g.label}</p>
                        <p className="text-sm text-[#9AA8D9] mt-0.5">{g.desc}</p>
                      </button>
                    )
                  })}
                </div>
              </SpotlightCard>

              {/* Horizon + Amount Row */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <SpotlightCard>
                  <h3 className="text-[15px] font-semibold text-[#EAF0FF] mb-3 flex items-center gap-2">
                    <Clock className="w-5 h-5 text-[#7AA2FF]" />
                    Time Horizon
                  </h3>
                  <div className="flex flex-wrap gap-2">
                    {HORIZONS.map((h) => (
                      <button
                        key={h.value}
                        onClick={() => setHorizon(h.value)}
                        className={`px-3.5 py-2 rounded-lg text-sm font-medium transition-all ${
                          horizon === h.value
                            ? 'bg-[#4F7CFF]/20 text-[#7AA2FF] border border-[#4F7CFF]/40'
                            : 'bg-[#0E1538] text-[#9AA8D9] border border-[#283569] hover:border-[#4F7CFF]/30'
                        }`}
                      >
                        {h.label}
                      </button>
                    ))}
                  </div>
                </SpotlightCard>

                <SpotlightCard>
                  <h3 className="text-[15px] font-semibold text-[#EAF0FF] mb-3 flex items-center gap-2">
                    <DollarSign className="w-5 h-5 text-[#67E8F9]" />
                    Monthly Investment
                  </h3>
                  <input
                    type="number"
                    placeholder={analysis ? `Suggested: ${fmt(analysis.surplus_amount / (analysis.monthly_breakdown?.length || 1))}` : 'Amount...'}
                    value={monthlyAmount}
                    onChange={(e) => setMonthlyAmount(e.target.value)}
                    className="w-full bg-[#0E1538] border border-[#283569] rounded-lg px-3.5 py-2.5 text-[15px] text-[#EAF0FF] placeholder-[#9AA8D9]/50 focus:outline-none focus:border-[#67E8F9]/50"
                  />
                  <p className="text-xs text-[#9AA8D9] mt-1.5">Leave blank to use your calculated surplus</p>
                </SpotlightCard>
              </div>

              {/* Halal Toggle */}
              <SpotlightCard>
                <button
                  type="button"
                  onClick={() => setHalalOnly((v) => !v)}
                  className="w-full flex items-center justify-between text-left"
                >
                  <div className="flex items-center gap-2.5">
                    <ShieldCheck className={`w-5 h-5 ${halalOnly ? 'text-[#67E8F9]' : 'text-[#9AA8D9]'}`} />
                    <span className="text-[15px] font-medium text-[#EAF0FF]">Halal-Only Instruments</span>
                  </div>
                  <span className={`text-sm px-2.5 py-1 rounded-full ${halalOnly ? 'bg-[#67E8F9]/20 text-[#67E8F9]' : 'bg-[#283569] text-[#9AA8D9]'}`}>
                    {halalOnly ? 'ON' : 'OFF'}
                  </span>
                </button>
                <p className="text-xs text-[#9AA8D9] mt-2">
                  {halalOnly ? 'Only Shariah-compliant ETFs, sukuk, and screened equities.' : 'Full market universe including conventional bonds and all ETFs.'}
                </p>
              </SpotlightCard>

              {/* Advanced: User Prompt */}
              <div>
                <button
                  onClick={() => setShowAdvanced(!showAdvanced)}
                  className="flex items-center gap-1.5 text-sm text-[#9AA8D9] hover:text-[#67E8F9] transition-colors mb-2"
                >
                  {showAdvanced ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                  Additional instructions (optional)
                </button>
                <AnimatePresence>
                  {showAdvanced && (
                    <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }}>
                      <SpotlightCard>
                        <div className="flex items-start gap-2.5 mb-2">
                          <MessageSquare className="w-5 h-5 text-[#A8B8FF] mt-0.5" />
                          <div>
                            <p className="text-[15px] font-medium text-[#EAF0FF]">Tell the AI what you want</p>
                            <p className="text-xs text-[#9AA8D9]">E.g., "Focus on tech sector", "Avoid emerging markets", "I need liquidity in 6 months"</p>
                          </div>
                        </div>
                        <textarea
                          value={userPrompt}
                          onChange={(e) => setUserPrompt(e.target.value)}
                          placeholder="Any special instructions for your portfolio..."
                          rows={3}
                          className="w-full bg-[#0E1538] border border-[#283569] rounded-lg px-3.5 py-2.5 text-[15px] text-[#EAF0FF] placeholder-[#9AA8D9]/50 focus:outline-none focus:border-[#67E8F9]/50 resize-none"
                        />
                      </SpotlightCard>
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>

              {/* Generate CTA */}
              <div className="text-center pt-2">
                <MovingBorderButton onClick={handleGenerate} className="text-[#EAF0FF] font-semibold px-8 py-4 text-lg">
                  <Sparkles className="w-5 h-5 mr-2 inline" />
                  Build My Portfolio
                </MovingBorderButton>
                <div className="flex items-center justify-center gap-4 mt-4 text-sm text-[#9AA8D9]">
                  <span>4 Specialized Agents</span>
                  <span className="text-[#283569]">|</span>
                  <span>15-45 seconds</span>
                  <span className="text-[#283569]">|</span>
                  <span>Constraint-Validated</span>
                </div>
              </div>
            </div>
          )}
        </motion.div>
      )}

      {/* Agent Pipeline Visualization */}
      {phase === 'agents' && (
        <div>
          <div className="flex flex-wrap items-center gap-2 mb-4">
            <div className="w-2 h-2 rounded-full bg-[#67E8F9] animate-pulse-dot" />
            <span className="text-[15px] font-medium text-[#67E8F9]">Agent Pipeline Active</span>
            <span className="text-sm text-[#9AA8D9] sm:ml-auto">
              {goal.charAt(0).toUpperCase() + goal.slice(1)} · {horizon}y horizon{halalOnly ? ' · Halal' : ''}
            </span>
          </div>

          <AgentPipeline isRunning={phase === 'agents'} events={agentEvents} />

          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="mt-4 text-center">
            <Loader2 className="w-7 h-7 animate-spin text-[#67E8F9] mx-auto mb-2" />
            <p className="text-sm text-[#9AA8D9]">{latestAgentMessage}</p>
          </motion.div>
        </div>
      )}

      {/* Error */}
      {phase === 'error' && (
        <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
          <SpotlightCard className="border-[#FF6B9A]/30 text-center" spotlightColor="rgba(255, 107, 154, 0.08)">
            <AlertCircle className="w-10 h-10 text-[#FF6B9A] mx-auto mb-3" />
            <h3 className="font-bold mb-1 text-[#EAF0FF]">Recommendation Failed</h3>
            <p className="text-[15px] text-[#9AA8D9] mb-4">{error}</p>
            <Button onClick={() => setPhase('idle')} variant="outline" className="border-[#283569] text-[#EAF0FF] hover:bg-[#131B45]">Try Again</Button>
          </SpotlightCard>
        </motion.div>
      )}

      {/* Result — Portfolio Cards */}
      {phase === 'result' && result && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          className="space-y-4"
        >
          {/* Summary */}
          <GlowingBorder>
            <div className="p-6">
              <div className="flex items-start gap-3">
                <CheckCircle2 className="w-6 h-6 text-[#67E8F9] mt-0.5 shrink-0" />
                <div>
                  <h3 className="font-bold text-lg mb-1 text-[#EAF0FF]">Your AI Recommendation is Ready</h3>
                  <p className="text-base text-[#9AA8D9] leading-relaxed">{executiveSummary || summary}</p>
                  <div className="mt-3">
                    <Badge variant="secondary" className={`${halalOnly ? 'bg-[#67E8F9]/10 text-[#67E8F9] border-[#67E8F9]/20' : 'bg-[#A8B8FF]/10 text-[#A8B8FF] border-[#A8B8FF]/20'}`}>
                      {halalOnly ? 'Halal Filter Enabled' : 'Broad Market Filter'}
                    </Badge>
                  </div>
                  {result.recommendation.expected_annual_return && (
                    <div className="flex items-center gap-4 mt-3 text-sm flex-wrap">
                      <Badge variant="secondary" className="bg-[#67E8F9]/10 text-[#67E8F9] border-[#67E8F9]/20">
                        <TrendingUp className="w-3 h-3 mr-1" />
                        {(result.recommendation.expected_annual_return * 100).toFixed(1)}% expected return
                      </Badge>
                      <Badge variant="secondary" className="bg-[#A8B8FF]/10 text-[#A8B8FF] border-[#A8B8FF]/20">
                        {goal.charAt(0).toUpperCase() + goal.slice(1)} · {horizon}y horizon
                      </Badge>
                      {strategy?.constraint_checks?.passed && (
                        <Badge variant="secondary" className="bg-green-500/10 text-green-400 border-green-500/20">
                          <CheckCircle2 className="w-3 h-3 mr-1" />
                          All constraints passed
                        </Badge>
                      )}
                    </div>
                  )}
                </div>
              </div>
            </div>
          </GlowingBorder>

          {/* Investment Thesis — the core reasoning */}
          {investmentThesis && (
            <SpotlightCard className="border-[#67E8F9]/20">
              <div className="space-y-3">
                <div className="flex items-center gap-2">
                  <div className="w-8 h-8 rounded-lg bg-[#67E8F9]/10 flex items-center justify-center">
                    <Sparkles className="w-4 h-4 text-[#67E8F9]" />
                  </div>
                  <div>
                    <h3 className="font-semibold text-[#EAF0FF]">Investment Thesis</h3>
                    <p className="text-xs text-[#9AA8D9]">Why this portfolio, backed by data</p>
                  </div>
                </div>
                <p className="text-base text-[#9AA8D9] leading-relaxed">{investmentThesis}</p>
              </div>
            </SpotlightCard>
          )}

          {/* Diversification + Market Context row */}
          {(diversificationRationale || marketContext) && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {diversificationRationale && (
                <SpotlightCard>
                  <h4 className="text-sm uppercase tracking-wide text-[#67E8F9] mb-2 flex items-center gap-1.5">
                    <ShieldCheck className="w-4 h-4" />
                    Diversification Logic
                  </h4>
                  <p className="text-base text-[#9AA8D9] leading-relaxed">{diversificationRationale}</p>
                </SpotlightCard>
              )}
              {marketContext && (
                <SpotlightCard>
                  <h4 className="text-sm uppercase tracking-wide text-[#67E8F9] mb-2 flex items-center gap-1.5">
                    <TrendingUp className="w-4 h-4" />
                    Market Context
                  </h4>
                  <p className="text-base text-[#9AA8D9] leading-relaxed">{marketContext}</p>
                </SpotlightCard>
              )}
            </div>
          )}

          {/* Key Risks + What Would Change */}
          {(keyRisks.length > 0 || whatWouldChange) && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {keyRisks.length > 0 && (
                <SpotlightCard className="border-[#FF6B9A]/10">
                  <h4 className="text-sm uppercase tracking-wide text-[#FF6B9A] mb-2 flex items-center gap-1.5">
                    <AlertCircle className="w-4 h-4" />
                    Key Risks
                  </h4>
                  <ul className="space-y-2">
                    {keyRisks.map((risk, i) => (
                      <li key={i} className="flex gap-2 text-base text-[#9AA8D9] leading-relaxed">
                        <span className="text-[#FF6B9A] shrink-0 mt-0.5">•</span>
                        <span>{risk}</span>
                      </li>
                    ))}
                  </ul>
                </SpotlightCard>
              )}
              {whatWouldChange && (
                <SpotlightCard className="border-[#A8B8FF]/10">
                  <h4 className="text-sm uppercase tracking-wide text-[#A8B8FF] mb-2 flex items-center gap-1.5">
                    <Target className="w-4 h-4" />
                    When to Revise This Plan
                  </h4>
                  <p className="text-base text-[#9AA8D9] leading-relaxed">{whatWouldChange}</p>
                </SpotlightCard>
              )}
            </div>
          )}

          {/* Market Sentiment + Further Research */}
          {(marketSentiment.length > 0 || furtherResearch.length > 0) && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {marketSentiment.length > 0 && (
                <SpotlightCard className="border-[#67E8F9]/10">
                  <h4 className="text-sm uppercase tracking-wide text-[#67E8F9] mb-2 flex items-center gap-1.5">
                    <TrendingUp className="w-4 h-4" />
                    Market Sentiment
                  </h4>
                  <ul className="space-y-2">
                    {marketSentiment.map((item, i) => (
                      <li key={i} className="flex gap-2 text-base text-[#9AA8D9] leading-relaxed">
                        <span className="text-[#67E8F9] shrink-0 mt-0.5">•</span>
                        <span>{item}</span>
                      </li>
                    ))}
                  </ul>
                </SpotlightCard>
              )}
              {furtherResearch.length > 0 && (
                <SpotlightCard className="border-[#A8B8FF]/10">
                  <h4 className="text-sm uppercase tracking-wide text-[#A8B8FF] mb-2 flex items-center gap-1.5">
                    <Sparkles className="w-4 h-4" />
                    Dig Deeper
                  </h4>
                  <ul className="space-y-2">
                    {furtherResearch.map((item, i) => (
                      <li key={i} className="flex gap-2 text-base text-[#9AA8D9] leading-relaxed">
                        <span className="text-[#A8B8FF] shrink-0 mt-0.5">→</span>
                        <span>{item}</span>
                      </li>
                    ))}
                  </ul>
                </SpotlightCard>
              )}
            </div>
          )}

          {/* Risk Metrics Bar */}
          {riskMetrics && (riskMetrics.annual_volatility || riskMetrics.max_drawdown) && (
            <div className="flex gap-4 flex-wrap">
              {riskMetrics.annual_volatility && riskMetrics.annual_volatility !== 'N/A' && (
                <Badge variant="secondary" className="bg-[#131B45] text-[#9AA8D9] border-[#283569] text-xs py-1.5 px-3">
                  Est. Volatility: {riskMetrics.annual_volatility}
                </Badge>
              )}
              {riskMetrics.max_drawdown && riskMetrics.max_drawdown !== 'N/A' && (
                <Badge variant="secondary" className="bg-[#131B45] text-[#9AA8D9] border-[#283569] text-xs py-1.5 px-3">
                  Est. Max Drawdown: {riskMetrics.max_drawdown}
                </Badge>
              )}
              {riskMetrics.concentration && riskMetrics.concentration !== 'N/A' && (
                <Badge variant="secondary" className="bg-[#131B45] text-[#9AA8D9] border-[#283569] text-xs py-1.5 px-3">
                  Top-1 Concentration: {riskMetrics.concentration}
                </Badge>
              )}
            </div>
          )}

          {/* Extra Report Sections (regime details, sources, etc.) */}
          {extraReportSections.length > 0 && (
            <SpotlightCard>
              <h3 className="font-semibold text-[#EAF0FF] mb-3">Market Research Details</h3>
              {extraReportSections.map((section) => (
                <div key={section.title} className="mb-3 last:mb-0">
                  <p className="text-xs uppercase tracking-wide text-[#67E8F9] mb-1">{section.title}</p>
                  <pre className="whitespace-pre-wrap text-base text-[#9AA8D9] font-sans leading-relaxed">{section.content}</pre>
                </div>
              ))}
            </SpotlightCard>
          )}

          {/* Portfolio Grid */}
          <div className="grid gap-3">
            <AnimatePresence>
              {portfolio.map((alloc: PortfolioAllocation, i: number) => (
                <motion.div
                  key={alloc.ticker}
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: i * 0.1 }}
                >
                  <SpotlightCard className="hover:border-[#67E8F9]/30">
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                      <div className="flex items-start sm:items-center gap-3">
                        <div className="w-10 h-10 rounded-lg bg-[#131B45] flex items-center justify-center">
                          <span className="text-xs font-bold text-[#67E8F9]">{alloc.ticker.slice(0, 4)}</span>
                        </div>
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <h4 className="font-semibold text-base text-[#EAF0FF]">{alloc.asset_name}</h4>
                            {alloc.role && (
                              <Badge variant="secondary" className="text-xs py-0 px-1.5 bg-[#4F7CFF]/10 text-[#7AA2FF] border-[#4F7CFF]/20 capitalize">
                                {alloc.role}
                              </Badge>
                            )}
                          </div>
                          <div className="flex items-center gap-2 text-[15px] text-[#9AA8D9]">
                            <span>{alloc.ticker}</span>
                            <span className="text-[#283569]">|</span>
                            <span className="capitalize">{alloc.asset_type.replace('_', ' ')}</span>
                          </div>
                        </div>
                      </div>
                      <div className="text-left sm:text-right">
                        <p className="font-bold text-[#EAF0FF]">{fmt(alloc.amount_pkr)}</p>
                        <p className="text-[15px] text-[#67E8F9]">
                          +{(alloc.expected_return * 100).toFixed(0)}% · {alloc.percentage.toFixed(1)}%
                        </p>
                      </div>
                    </div>
                    {alloc.rationale && (
                      <div className="mt-3 pt-3 border-t border-[#283569]/50">
                        <p className="text-sm uppercase tracking-wide text-[#67E8F9] mb-1">Why this investment</p>
                        <p className="text-base text-[#9AA8D9] leading-relaxed">
                          {alloc.rationale}
                        </p>
                      </div>
                    )}
                  </SpotlightCard>
                </motion.div>
              ))}
            </AnimatePresence>
          </div>

          {/* Recommendation Summary */}
          {portfolio.length > 0 && (
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.5 }}
            >
              <SpotlightCard>
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
                  <div>
                    <p className="text-[15px] text-[#9AA8D9]">Total Investment</p>
                    <p className="text-2xl font-bold text-[#EAF0FF]">
                      <AnimatedCounter value={result.recommendation.total_invested || 0} formatter={(v) => formatMoney(v, cur)} />
                    </p>
                  </div>
                  <div className="text-left sm:text-right">
                    <p className="text-[15px] text-[#9AA8D9]">Monthly Surplus</p>
                    <p className="text-2xl font-bold text-[#67E8F9]">
                      <AnimatedCounter value={result.spending_analysis.monthly_surplus} formatter={(v) => formatMoney(v, cur)} />
                    </p>
                  </div>
                </div>

                <div className="rounded-lg border border-[#283569] bg-[#131B45]/60 p-4 text-center">
                  <p className="text-base text-[#EAF0FF]">
                    This recommendation is available in Chat for follow-up questions about allocation, risks, and rationale.
                  </p>
                </div>

                <p className="text-xs text-[#9AA8D9] text-center mt-2">
                  AI-generated recommendation. Not financial advice. Markets can decline.
                </p>
              </SpotlightCard>
            </motion.div>
          )}

          {/* Restart */}
          <div className="text-center">
            <Button variant="ghost" onClick={() => { setPhase('idle'); setResult(null) }} className="text-[#9AA8D9] hover:text-[#67E8F9]">
              Generate New Recommendation
            </Button>
          </div>
        </motion.div>
      )}
    </div>
  )
}
