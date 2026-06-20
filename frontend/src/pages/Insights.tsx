import { motion, AnimatePresence } from 'framer-motion'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell, AreaChart, Area } from 'recharts'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { formatMoney, currencySymbol } from '@/lib/utils'
import { useApp } from '@/context/AppContext'
import { SpotlightCard } from '@/components/ui/spotlight-card'
import { GlowingBorder } from '@/components/ui/glowing-border'
import { MovingBorderButton } from '@/components/ui/moving-border'
import { AnimatedCounter } from '@/components/ui/animated-counter'
import { Meteors } from '@/components/ui/meteors'
import type { InsightItem } from '@/types'
import {
  Brain, PiggyBank, AlertTriangle, TrendingUp, Target, User2,
  Sparkles, Loader2, Zap, BarChart3, MapPin, Coffee, Globe, Compass,
  Home, ShoppingCart, Droplets, ShieldAlert, Scissors, Heart, Award,
  DollarSign, Activity, Flame, Crown, ChevronRight, Quote,
} from 'lucide-react'

/* ── Spending category config ── */
const SPENDING_CATEGORIES = {
  fixed: { label: 'Fixed', color: '#7AA2FF', icon: Home, description: 'Rent, utilities, loan payments' },
  discretionary: { label: 'Discretionary', color: '#67E8F9', icon: ShoppingCart, description: 'Groceries, transport, healthcare' },
  watery: { label: 'Watery', color: '#A8B8FF', icon: Droplets, description: 'Food delivery, shopping, entertainment — reducible!' },
}

/* ── Insight category config ── */
const INSIGHT_CATEGORY_CONFIG: Record<string, { icon: typeof Brain; color: string; label: string }> = {
  behavioral: { icon: Brain, color: '#67E8F9', label: 'Behavioral' },
  saving_opportunity: { icon: PiggyBank, color: '#4F7CFF', label: 'Savings' },
  anomaly: { icon: AlertTriangle, color: '#FF6B9A', label: 'Anomaly' },
  trend: { icon: TrendingUp, color: '#7AA2FF', label: 'Trend' },
  optimization: { icon: Target, color: '#A8B8FF', label: 'Optimize' },
  lifestyle: { icon: Coffee, color: '#67E8F9', label: 'Lifestyle' },
  personality: { icon: User2, color: '#A8B8FF', label: 'Personality' },
}

const SEVERITY_CONFIG: Record<InsightItem['severity'], { bg: string; border: string; text: string }> = {
  info: { bg: 'bg-[#67E8F9]/5', border: 'border-[#67E8F9]/20', text: 'text-[#67E8F9]' },
  warning: { bg: 'bg-[#A8B8FF]/5', border: 'border-[#A8B8FF]/20', text: 'text-[#A8B8FF]' },
  opportunity: { bg: 'bg-[#7AA2FF]/10', border: 'border-[#7AA2FF]/20', text: 'text-[#67E8F9]' },
}

const HEALTH_COMPONENTS: { key: string; label: string; max: number; icon: typeof Brain }[] = [
  { key: 'savings_rate', label: 'Savings Rate', max: 30, icon: PiggyBank },
  { key: 'spending_consistency', label: 'Consistency', max: 20, icon: Activity },
  { key: 'subscription_health', label: 'Subscriptions', max: 15, icon: Scissors },
  { key: 'income_diversity', label: 'Income Mix', max: 10, icon: DollarSign },
  { key: 'micro_leak_control', label: 'Leak Control', max: 10, icon: Droplets },
  { key: 'velocity_trend', label: 'Trend', max: 15, icon: TrendingUp },
]

function getScoreColor(score: number): string {
  if (score >= 75) return '#34D399'
  if (score >= 50) return '#67E8F9'
  if (score >= 30) return '#FBBF24'
  return '#FF6B9A'
}

function getScoreLabel(score: number): string {
  if (score >= 80) return 'Excellent'
  if (score >= 65) return 'Good'
  if (score >= 50) return 'Fair'
  if (score >= 35) return 'Needs Work'
  return 'Critical'
}

export default function Insights() {
  const {
    dataSource, analysis, loading,
    insights, insightsLoading, insightsError, fetchInsights,
  } = useApp()

  const cur = analysis?.currency
  const prefix = currencySymbol(cur)
  const fmt = (v: number) => formatMoney(v, cur)
  const months = analysis?.monthly_breakdown?.length || 6

  const persona = insights?.persona
  const exhaust = insights?.data_exhaust

  /* ── Spending helpers ── */
  const categories = analysis ? [
    { key: 'fixed' as const, data: analysis.fixed },
    { key: 'discretionary' as const, data: analysis.discretionary },
    { key: 'watery' as const, data: analysis.watery },
  ] : []

  const topMerchants = analysis ? [
    ...analysis.fixed.items.slice(0, 3).map(m => ({ ...m, category: 'fixed' })),
    ...analysis.discretionary.items.slice(0, 3).map(m => ({ ...m, category: 'discretionary' })),
    ...analysis.watery.items.slice(0, 3).map(m => ({ ...m, category: 'watery' })),
  ].sort((a, b) => b.total - a.total).slice(0, 8) : []

  /* ── Loading state ── */
  if (loading) {
    return (
      <div className="flex items-center justify-center h-[60vh]">
        <div className="flex flex-col items-center gap-4">
          <div className="w-12 h-12 rounded-xl bg-[#67E8F9]/10 flex items-center justify-center animate-glow-pulse">
            <Loader2 className="w-6 h-6 animate-spin text-[#67E8F9]" />
          </div>
          <p className="text-[15px] text-[#9AA8D9]">Analyzing your data...</p>
        </div>
      </div>
    )
  }

  /* ── No data ── */
  if (!dataSource || !analysis) {
    return (
      <div className="flex flex-col items-center justify-center h-[60vh] text-center">
        <div className="w-16 h-16 rounded-2xl bg-[#67E8F9]/10 flex items-center justify-center mb-4">
          <BarChart3 className="w-8 h-8 text-[#9AA8D9]" />
        </div>
        <h2 className="text-xl font-bold mb-2 text-[#EAF0FF]">No Data Yet</h2>
        <p className="text-[#9AA8D9]">Go to Dashboard and choose a data source first.</p>
      </div>
    )
  }

  return (
    <div className="space-y-8">
      {/* ═══════════════════════════════════════════════════
          SECTION 1 — Spending Analysis
          ═══════════════════════════════════════════════════ */}

      {/* Header */}
      <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }}>
        <h1 className="text-2xl font-bold text-[#EAF0FF]">Analysis &amp; Insights</h1>
        <p className="text-[#9AA8D9] text-[15px] mt-1">
          {months}-month spending breakdown + AI-discovered behavioral patterns
        </p>
      </motion.div>

      {/* Surplus Highlight */}
      <GlowingBorder>
        <div className="p-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <p className="text-sm text-[#9AA8D9] uppercase tracking-wider mb-1">Your Monthly Surplus (Investable)</p>
              <p className="text-3xl font-bold text-[#67E8F9]">
                <AnimatedCounter value={analysis.surplus_amount / months} formatter={(v) => formatMoney(v, cur)} />
              </p>
              <p className="text-sm text-[#9AA8D9] mt-2">
                {analysis.savings_rate.toFixed(1)}% savings rate • Potential: {fmt(analysis.recommended_investment / months)}/mo with watery reduction
              </p>
            </div>
            <div className="w-14 h-14 rounded-xl bg-[#67E8F9]/10 flex items-center justify-center glow-sage">
              <TrendingUp className="w-7 h-7 text-[#67E8F9]" />
            </div>
          </div>
        </div>
      </GlowingBorder>

      {/* Category Breakdown Cards */}
      <div className="grid gap-4">
        {categories.map(({ key, data: catData }, i) => {
          const config = SPENDING_CATEGORIES[key]
          const Icon = config.icon
          return (
            <motion.div
              key={key}
              initial={{ opacity: 0, x: -20 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: i * 0.1 }}
            >
              <SpotlightCard spotlightColor={`${config.color}15`}>
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
                  <div className="flex items-start sm:items-center gap-3">
                    <div className="w-10 h-10 rounded-lg flex items-center justify-center" style={{ background: `${config.color}15` }}>
                      <Icon className="w-5 h-5" style={{ color: config.color }} />
                    </div>
                    <div>
                      <h3 className="font-semibold text-[15px] text-[#EAF0FF]">{config.label} Spending</h3>
                      <p className="text-[15px] text-[#9AA8D9]">{config.description}</p>
                    </div>
                  </div>
                  <div className="text-left sm:text-right">
                    <p className="font-bold text-[#EAF0FF]">{fmt(catData.total)}</p>
                    <Badge variant="secondary" className="text-xs" style={{ background: `${config.color}15`, color: config.color, borderColor: `${config.color}30` }}>
                      {catData.percentage.toFixed(1)}%
                    </Badge>
                  </div>
                </div>
                <div className="space-y-2">
                  {catData.items.slice(0, 4).map((m, j) => (
                    <div key={j} className="flex items-start sm:items-center justify-between gap-2 text-[15px]">
                      <span className="text-[#9AA8D9]">{m.merchant}</span>
                      <div className="flex items-center gap-2">
                        <span className="text-[#EAF0FF]">{fmt(m.total)}</span>
                        <div className="w-20 h-1.5 rounded-full bg-[#131B45] overflow-hidden">
                          <motion.div
                            className="h-full rounded-full"
                            initial={{ width: 0 }}
                            animate={{ width: `${Math.min((m.total / catData.total) * 100, 100)}%` }}
                            transition={{ duration: 0.8, delay: 0.2 + j * 0.1 }}
                            style={{ background: config.color }}
                          />
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </SpotlightCard>
            </motion.div>
          )
        })}
      </div>

      {/* Top Merchants Bar Chart */}
      {topMerchants.length > 0 && (
        <SpotlightCard>
          <h3 className="font-semibold text-[15px] mb-4 text-[#A8B8FF]">Top Merchants by Spending</h3>
          <ResponsiveContainer width="100%" height={250}>
            <BarChart data={topMerchants} layout="vertical" margin={{ left: 20 }}>
              <XAxis type="number" tick={{ fontSize: 11, fill: '#9AA8D9' }} tickFormatter={v => `${prefix}${(v/1000).toFixed(0)}k`} axisLine={false} />
              <YAxis dataKey="merchant" type="category" tick={{ fontSize: 11, fill: '#9AA8D9' }} width={72} axisLine={false} tickLine={false} />
              <Tooltip
                contentStyle={{ background: '#0C1230', border: '1px solid #283569', borderRadius: '10px', boxShadow: '0 4px 20px rgba(0,0,0,0.3)', color: '#EAF0FF', fontSize: '12px' }}
                formatter={(val: any) => fmt(Number(val))}
              />
              <Bar dataKey="total" radius={[0, 6, 6, 0]}>
                {topMerchants.map((entry, i) => (
                  <Cell key={i} fill={SPENDING_CATEGORIES[entry.category as keyof typeof SPENDING_CATEGORIES]?.color || '#9AA8D9'} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </SpotlightCard>
      )}

      {/* ═══════════════════════════════════════════════════
          SECTION 2 — AI Insights (on-demand)
          ═══════════════════════════════════════════════════ */}

      {/* Divider */}
      <div className="relative py-2">
        <div className="absolute inset-0 flex items-center">
          <div className="w-full border-t border-[#283569]/50" />
        </div>
        <div className="relative flex justify-center">
          <span className="bg-[#050816] px-4 text-sm text-[#9AA8D9] flex items-center gap-2">
            <Brain className="w-4 h-4 text-[#67E8F9]" />
            AI-Powered Deep Analysis
          </span>
        </div>
      </div>

      {/* CTA — Generate Insights */}
      {!insights && !insightsLoading && !insightsError && (
        <motion.div
          initial={{ opacity: 0, scale: 0.95 }}
          animate={{ opacity: 1, scale: 1 }}
          className="text-center py-10 relative"
        >
          <Meteors count={10} />
          <div className="w-20 h-20 rounded-2xl bg-[#67E8F9]/10 flex items-center justify-center glow-sage mx-auto mb-6 animate-float relative z-10">
            <Brain className="w-10 h-10 text-[#67E8F9]" />
          </div>
          <div className="relative z-10">
            <h2 className="text-xl font-bold mb-2 text-[#EAF0FF]">Who Are You, Really?</h2>
            <p className="text-base text-[#9AA8D9] mb-6 max-w-md mx-auto leading-relaxed">
              Our AI scans your real transaction data to build a financial personality profile,
              detect geographic patterns, uncover hidden habits, and reveal things about you
              that you can't see yourself.
            </p>
            <MovingBorderButton onClick={fetchInsights} className="text-[#EAF0FF] font-semibold px-8 py-4 text-lg">
              <Sparkles className="w-5 h-5 mr-2 inline" />
              Analyze My Data Exhaust
            </MovingBorderButton>
            <div className="flex items-center justify-center gap-4 mt-6 text-sm text-[#9AA8D9]">
              <span>14 Signal Types</span>
              <span className="text-[#283569]">|</span>
              <span>3,000+ Transactions</span>
              <span className="text-[#283569]">|</span>
              <span>AI-Powered</span>
            </div>
          </div>
        </motion.div>
      )}

      {/* Error State */}
      {!insights && !insightsLoading && insightsError && (
        <motion.div
          initial={{ opacity: 0, scale: 0.95 }}
          animate={{ opacity: 1, scale: 1 }}
          className="text-center py-10"
        >
          <div className="w-20 h-20 rounded-2xl bg-[#FF6B9A]/10 flex items-center justify-center mx-auto mb-6">
            <AlertTriangle className="w-10 h-10 text-[#FF6B9A]" />
          </div>
          <h2 className="text-xl font-bold mb-2 text-[#EAF0FF]">Something Went Wrong</h2>
          <p className="text-[#9AA8D9] mb-6 max-w-md mx-auto text-[15px]">{insightsError}</p>
          <MovingBorderButton onClick={fetchInsights} className="text-[#EAF0FF] font-semibold px-8 py-4 text-lg">
            <Sparkles className="w-5 h-5 mr-2 inline" />
            Try Again
          </MovingBorderButton>
        </motion.div>
      )}

      {/* Loading State */}
      {insightsLoading && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          className="text-center py-10"
        >
          <div className="w-20 h-20 rounded-2xl bg-[#67E8F9]/10 flex items-center justify-center mx-auto mb-6 animate-glow-pulse">
            <Loader2 className="w-10 h-10 text-[#67E8F9] animate-spin" />
          </div>
          <h2 className="text-xl font-bold mb-3 text-[#EAF0FF]">Scanning Your Data Exhaust</h2>
          <div className="max-w-sm mx-auto space-y-2">
            {[
              'Parsing 3,000+ real transactions...',
              'Clustering merchants into behavioral groups...',
              'Detecting geographic footprint...',
              'Identifying subscriptions & recurring patterns...',
              'Computing spending velocity & binge days...',
              'Building your financial personality profile...',
              'Generating AI-powered insights...',
            ].map((text, i) => (
              <motion.div
                key={i}
                initial={{ opacity: 0, x: -10 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: i * 0.5 }}
                className="flex items-center gap-2 text-[15px] text-[#9AA8D9]"
              >
                <motion.div
                  initial={{ scale: 0 }}
                  animate={{ scale: 1 }}
                  transition={{ delay: i * 0.5 + 0.25 }}
                  className="w-1.5 h-1.5 rounded-full bg-[#67E8F9]"
                />
                {text}
              </motion.div>
            ))}
          </div>
        </motion.div>
      )}

      {/* AI Insights Results */}
      {insights && !insightsLoading && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          className="space-y-5"
        >
          {/* ── Monthly Narrative Banner ── */}
          {insights.monthly_narrative && (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
            >
              <SpotlightCard spotlightColor="#67E8F910">
                <div className="flex items-start gap-3">
                  <Quote className="w-5 h-5 text-[#67E8F9] mt-0.5 shrink-0" />
                  <p className="text-base text-[#9AA8D9] leading-relaxed italic">
                    {insights.monthly_narrative}
                  </p>
                </div>
              </SpotlightCard>
            </motion.div>
          )}

          {/* ── Persona Card (Enhanced) ── */}
          {persona && (
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
            >
              <GlowingBorder>
                <div className="p-6 relative overflow-hidden">
                  <div className="absolute top-0 right-0 w-48 h-48 bg-[#67E8F9]/5 rounded-full blur-3xl -mr-24 -mt-24" />
                  <div className="relative z-10">
                    {/* Top row: Archetype + Health Score */}
                    <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4 mb-4">
                      <div className="flex items-start sm:items-center gap-4">
                        <div className="w-14 h-14 rounded-2xl bg-[#67E8F9]/10 flex items-center justify-center glow-sage">
                          <Crown className="w-7 h-7 text-[#67E8F9]" />
                        </div>
                        <div>
                          <p className="text-sm text-[#9AA8D9] font-medium uppercase tracking-wider">Your Financial Archetype</p>
                          <h2 className="text-2xl font-bold text-gradient">{persona.archetype}</h2>
                        </div>
                      </div>

                      {/* Health Score Ring */}
                      {persona.financial_health_score != null && (
                        <div className="flex flex-col items-center shrink-0">
                          <div className="relative w-20 h-20">
                            <svg className="w-20 h-20 -rotate-90" viewBox="0 0 80 80">
                              <circle cx="40" cy="40" r="34" fill="none" stroke="#131B45" strokeWidth="6" />
                              <motion.circle
                                cx="40" cy="40" r="34" fill="none"
                                stroke={getScoreColor(persona.financial_health_score)}
                                strokeWidth="6"
                                strokeLinecap="round"
                                strokeDasharray={`${2 * Math.PI * 34}`}
                                initial={{ strokeDashoffset: 2 * Math.PI * 34 }}
                                animate={{ strokeDashoffset: 2 * Math.PI * 34 * (1 - persona.financial_health_score / 100) }}
                                transition={{ duration: 1.2, ease: 'easeOut' }}
                              />
                            </svg>
                            <div className="absolute inset-0 flex flex-col items-center justify-center">
                              <span className="text-xl font-bold" style={{ color: getScoreColor(persona.financial_health_score) }}>
                                {persona.financial_health_score}
                              </span>
                            </div>
                          </div>
                          <span className="text-xs mt-1 font-medium" style={{ color: getScoreColor(persona.financial_health_score) }}>
                            {getScoreLabel(persona.financial_health_score)}
                          </span>
                        </div>
                      )}
                    </div>

                    {/* One-liner */}
                    {persona.one_liner && (
                      <div className="bg-[#131B45]/60 rounded-lg p-3 mb-4 border border-[#283569]/30">
                        <p className="text-base text-[#67E8F9] italic font-medium text-center">
                          &ldquo;{persona.one_liner}&rdquo;
                        </p>
                      </div>
                    )}

                    <p className="text-base text-[#9AA8D9] leading-relaxed mb-4">
                      {persona.lifestyle_summary}
                    </p>

                    {/* Traits */}
                    <div className="flex flex-wrap gap-2 mb-4">
                      {persona.traits?.map((trait, i) => (
                        <Badge key={i} variant="secondary" className="bg-[#67E8F9]/10 text-[#67E8F9] border-[#67E8F9]/20 text-xs">
                          {trait}
                        </Badge>
                      ))}
                    </div>

                    <div className="flex flex-wrap items-center gap-2 sm:gap-4 text-sm text-[#9AA8D9]">
                      <span><strong className="text-[#EAF0FF]">Type:</strong> {persona.financial_type}</span>
                      <span className="text-[#283569]">|</span>
                      <span><strong className="text-[#EAF0FF]">Style:</strong> {persona.spending_personality}</span>
                    </div>
                  </div>
                </div>
              </GlowingBorder>
            </motion.div>
          )}

          {/* ── Health Score Breakdown ── */}
          {persona?.health_score_breakdown && (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.05 }}
            >
              <SpotlightCard>
                <div className="flex items-center gap-2 mb-4">
                  <Heart className="w-5 h-5 text-[#67E8F9]" />
                  <h3 className="font-semibold text-[15px] text-[#A8B8FF]">Health Score Breakdown</h3>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
                  {HEALTH_COMPONENTS.map(({ key, label, max, icon: HIcon }) => {
                    const val = (persona.health_score_breakdown as any)?.[key] ?? 0
                    const pct = max > 0 ? (val / max) * 100 : 0
                    return (
                      <div key={key} className="space-y-1.5">
                        <div className="flex items-center gap-1.5">
                          <HIcon className="w-3.5 h-3.5 text-[#9AA8D9]" />
                          <span className="text-xs text-[#9AA8D9]">{label}</span>
                          <span className="text-xs font-bold ml-auto" style={{ color: getScoreColor(pct) }}>
                            {val}/{max}
                          </span>
                        </div>
                        <div className="h-1.5 rounded-full bg-[#131B45] overflow-hidden">
                          <motion.div
                            className="h-full rounded-full"
                            initial={{ width: 0 }}
                            animate={{ width: `${pct}%` }}
                            transition={{ duration: 0.8, delay: 0.2 }}
                            style={{ background: getScoreColor(pct) }}
                          />
                        </div>
                      </div>
                    )
                  })}
                </div>
              </SpotlightCard>
            </motion.div>
          )}

          {/* ── Risk Flags ── */}
          {persona?.risk_flags && persona.risk_flags.length > 0 && (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.1 }}
            >
              <SpotlightCard spotlightColor="#FF6B9A10">
                <div className="flex items-center gap-2 mb-3">
                  <ShieldAlert className="w-5 h-5 text-[#FF6B9A]" />
                  <h3 className="font-semibold text-[15px] text-[#FF6B9A]">Risk Flags</h3>
                </div>
                <div className="space-y-2">
                  {persona.risk_flags.map((flag, i) => (
                    <div key={i} className="flex items-start gap-2.5">
                      <AlertTriangle className="w-3.5 h-3.5 text-[#FF6B9A] mt-1 shrink-0" />
                      <p className="text-base text-[#EAF0FF] leading-relaxed">{flag}</p>
                    </div>
                  ))}
                </div>
              </SpotlightCard>
            </motion.div>
          )}

          {/* ── Savings Potential Card ── */}
          {persona?.monthly_savings_potential != null && persona.top_savings_actions?.length > 0 && (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.12 }}
            >
              <SpotlightCard spotlightColor="#34D39910">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-4">
                  <div className="flex items-center gap-2">
                    <Scissors className="w-5 h-5 text-[#34D399]" />
                    <h3 className="font-semibold text-[15px] text-[#34D399]">Monthly Savings Potential</h3>
                  </div>
                  <span className="text-lg font-bold text-[#34D399]">
                    {prefix}{persona.monthly_savings_potential.toLocaleString()}/mo
                  </span>
                </div>
                <div className="space-y-2.5">
                  {persona.top_savings_actions.map((sa, i) => (
                    <div key={i} className="flex flex-col sm:flex-row sm:items-start gap-3 bg-[#131B45]/40 rounded-lg p-3">
                      <div className="w-6 h-6 rounded-full bg-[#34D399]/15 flex items-center justify-center shrink-0 mt-0.5">
                        <span className="text-xs font-bold text-[#34D399]">{i + 1}</span>
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="text-base text-[#EAF0FF] leading-relaxed">{sa.action}</p>
                      </div>
                      <Badge variant="secondary" className="text-xs bg-[#34D399]/10 text-[#34D399] border-[#34D399]/20 shrink-0 self-start sm:self-auto">
                        {prefix}{sa.monthly_impact}/mo
                      </Badge>
                    </div>
                  ))}
                </div>
              </SpotlightCard>
            </motion.div>
          )}

          {/* ── Overview Stats ── */}
          {exhaust?.overview && (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.15 }}
            >
              <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-3">
                <SpotlightCard>
                  <p className="text-xs text-[#9AA8D9] uppercase tracking-wider">Transactions</p>
                  <p className="text-lg font-bold text-[#EAF0FF]">{exhaust.overview.total_transactions?.toLocaleString()}</p>
                </SpotlightCard>
                <SpotlightCard>
                  <p className="text-xs text-[#9AA8D9] uppercase tracking-wider">Months</p>
                  <p className="text-lg font-bold text-[#EAF0FF]">{exhaust.overview.months_covered}</p>
                </SpotlightCard>
                <SpotlightCard>
                  <p className="text-xs text-[#9AA8D9] uppercase tracking-wider">Avg Daily</p>
                  <p className="text-lg font-bold text-[#EAF0FF]">{prefix}{exhaust.overview.avg_daily_spend?.toLocaleString()}</p>
                </SpotlightCard>
                <SpotlightCard>
                  <p className="text-xs text-[#9AA8D9] uppercase tracking-wider">Avg Txn</p>
                  <p className="text-lg font-bold text-[#EAF0FF]">{prefix}{exhaust.overview.avg_transaction_size?.toLocaleString()}</p>
                </SpotlightCard>
              </div>
            </motion.div>
          )}

          {/* ── Spending Velocity Chart ── */}
          {exhaust?.spending_velocity && exhaust.spending_velocity.length > 1 && (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.18 }}
            >
              <SpotlightCard>
                <div className="flex flex-wrap items-center gap-2 mb-3">
                  <Activity className="w-5 h-5 text-[#7AA2FF]" />
                  <h3 className="font-semibold text-[15px] text-[#A8B8FF]">Spending Velocity</h3>
                  <span className="text-xs text-[#9AA8D9] sm:ml-auto">Month-over-month trend</span>
                </div>
                <ResponsiveContainer width="100%" height={180}>
                  <AreaChart data={(exhaust.spending_velocity as Array<{ period: string; current: number; change_pct: number }>).map(v => ({
                    name: v.period.split(' → ')[1],
                    amount: v.current,
                    change: v.change_pct,
                  }))}>
                    <defs>
                      <linearGradient id="velocityGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#7AA2FF" stopOpacity={0.3} />
                        <stop offset="100%" stopColor="#7AA2FF" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#9AA8D9' }} axisLine={false} tickLine={false} />
                    <YAxis tick={{ fontSize: 10, fill: '#9AA8D9' }} axisLine={false} tickLine={false} tickFormatter={v => `${(v/1000).toFixed(0)}k`} />
                    <Tooltip
                      contentStyle={{ background: '#0C1230', border: '1px solid #283569', borderRadius: '10px', boxShadow: '0 4px 20px rgba(0,0,0,0.3)', color: '#EAF0FF', fontSize: '12px' }}
                      formatter={(val: any, name?: string) => [name === 'amount' ? fmt(Number(val)) : `${val}%`, name === 'amount' ? 'Spending' : 'Change']}
                    />
                    <Area type="monotone" dataKey="amount" stroke="#7AA2FF" fill="url(#velocityGrad)" strokeWidth={2} dot={{ r: 3, fill: '#7AA2FF' }} />
                  </AreaChart>
                </ResponsiveContainer>
              </SpotlightCard>
            </motion.div>
          )}

          {/* ── Merchant Loyalty Top 5 ── */}
          {exhaust?.merchant_loyalty && (exhaust.merchant_loyalty as any[]).length > 0 && (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.2 }}
            >
              <SpotlightCard>
                <div className="flex items-center gap-2 mb-3">
                  <Award className="w-5 h-5 text-[#FBBF24]" />
                  <h3 className="font-semibold text-[15px] text-[#A8B8FF]">Top Merchant Loyalty</h3>
                </div>
                <div className="space-y-2.5">
                  {(exhaust.merchant_loyalty as Array<{ merchant: string; visits: number; total: number }>).slice(0, 5).map((m, i) => {
                    const maxVisits = (exhaust.merchant_loyalty as any[])[0]?.visits || 1
                    return (
                      <div key={i} className="flex items-center gap-3">
                        <div className="w-6 h-6 rounded-full flex items-center justify-center shrink-0"
                          style={{ background: i === 0 ? '#FBBF2420' : i === 1 ? '#9AA8D920' : '#283569' }}>
                          <span className="text-xs font-bold" style={{ color: i === 0 ? '#FBBF24' : i === 1 ? '#A8B8FF' : '#9AA8D9' }}>
                            {i + 1}
                          </span>
                        </div>
                        <div className="flex-1 min-w-0">
                          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-1 mb-1">
                            <span className="text-[15px] text-[#EAF0FF] truncate">{m.merchant}</span>
                            <div className="flex items-center gap-2 shrink-0">
                              <span className="text-xs text-[#9AA8D9]">{m.visits} visits</span>
                              <span className="text-[15px] font-medium text-[#EAF0FF]">{fmt(m.total)}</span>
                            </div>
                          </div>
                          <div className="h-1 rounded-full bg-[#131B45] overflow-hidden">
                            <motion.div
                              className="h-full rounded-full bg-[#FBBF24]"
                              initial={{ width: 0 }}
                              animate={{ width: `${(m.visits / maxVisits) * 100}%` }}
                              transition={{ duration: 0.6, delay: 0.1 + i * 0.08 }}
                              style={{ opacity: 1 - i * 0.15 }}
                            />
                          </div>
                        </div>
                      </div>
                    )
                  })}
                </div>
              </SpotlightCard>
            </motion.div>
          )}

          {/* ── Binge Days ── */}
          {exhaust?.binge_days && (exhaust.binge_days as any[]).length > 0 && (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.22 }}
            >
              <SpotlightCard spotlightColor="#FF6B9A10">
                <div className="flex items-center gap-2 mb-3">
                  <Flame className="w-5 h-5 text-[#FF6B9A]" />
                  <h3 className="font-semibold text-[15px] text-[#A8B8FF]">Binge Spending Days</h3>
                </div>
                <div className="space-y-2">
                  {(exhaust.binge_days as Array<{ date: string; total_spent: number; multiplier: number; transaction_count: number; merchants: string[] }>).map((bd, i) => (
                    <div key={i} className="flex items-center gap-3 bg-[#131B45]/40 rounded-lg p-3">
                      <div className="text-center shrink-0 w-12">
                        <p className="text-xs text-[#9AA8D9]">{new Date(bd.date + 'T12:00:00').toLocaleDateString('en', { month: 'short' })}</p>
                        <p className="text-lg font-bold text-[#EAF0FF]">{new Date(bd.date + 'T12:00:00').getDate()}</p>
                      </div>
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="text-[15px] font-medium text-[#EAF0FF]">{fmt(bd.total_spent)}</span>
                          <Badge variant="secondary" className="text-xs bg-[#FF6B9A]/10 text-[#FF6B9A] border-[#FF6B9A]/20">
                            {bd.multiplier}x daily avg
                          </Badge>
                        </div>
                        <p className="text-xs text-[#9AA8D9] mt-0.5 truncate">
                          {bd.transaction_count} transactions • {bd.merchants.slice(0, 3).join(', ')}
                        </p>
                      </div>
                    </div>
                  ))}
                </div>
              </SpotlightCard>
            </motion.div>
          )}

          {/* ── Geographic Footprint ── */}
          {exhaust?.geographic_signals && Object.keys(exhaust.geographic_signals).length > 0 && (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.24 }}
            >
              <SpotlightCard>
                <div className="flex items-center gap-2 mb-3">
                  <Globe className="w-5 h-5 text-[#67E8F9]" />
                  <h3 className="font-semibold text-[15px] text-[#A8B8FF]">Geographic Footprint</h3>
                </div>
                <div className="space-y-2">
                  {Object.entries(exhaust.geographic_signals as Record<string, {
                    transactions: number; total_spent: number; date_range: string; avg_per_transaction: number
                  }>).map(([region, data]) => (
                    <div key={region} className="flex flex-col sm:flex-row sm:items-center justify-between gap-1.5">
                      <div className="flex items-center gap-2">
                        <MapPin className="w-3.5 h-3.5 text-[#9AA8D9]" />
                        <span className="text-base font-medium text-[#EAF0FF]">{region}</span>
                      </div>
                      <div className="flex items-center gap-3 text-sm text-[#9AA8D9]">
                        <span>{data.transactions} txns</span>
                        <span className="font-medium text-[#EAF0FF]">{prefix}{data.total_spent.toLocaleString()}</span>
                      </div>
                    </div>
                  ))}
                </div>
              </SpotlightCard>
            </motion.div>
          )}

          {/* ── Insight Cards ── */}
          <div className="flex items-center gap-2 pt-2">
            <Zap className="w-5 h-5 text-[#67E8F9]" />
            <h3 className="font-semibold text-[15px] text-[#A8B8FF]">{insights.insights.length} AI-Discovered Insights</h3>
          </div>

          <AnimatePresence>
            {insights.insights.map((insight: InsightItem, i: number) => {
              const catConfig = INSIGHT_CATEGORY_CONFIG[insight.category] || INSIGHT_CATEGORY_CONFIG.behavioral
              const sevConfig = SEVERITY_CONFIG[insight.severity] || SEVERITY_CONFIG.info
              const Icon = catConfig.icon
              return (
                <motion.div
                  key={i}
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 0.2 + i * 0.06 }}
                >
                  <SpotlightCard className={`${sevConfig.border} border`} spotlightColor={`${catConfig.color}10`}>
                    <div className="flex items-start gap-4">
                      <div
                        className="w-10 h-10 rounded-lg flex items-center justify-center shrink-0"
                        style={{ background: `${catConfig.color}15` }}
                      >
                        <Icon className="w-5 h-5" style={{ color: catConfig.color }} />
                      </div>
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 mb-1 flex-wrap">
                          <h4 className="font-semibold text-[15px] text-[#EAF0FF]">{insight.title}</h4>
                          <Badge
                            variant="secondary"
                            className="text-xs"
                            style={{ background: `${catConfig.color}15`, color: catConfig.color, borderColor: `${catConfig.color}30` }}
                          >
                            {catConfig.label}
                          </Badge>
                          {insight.impact_amount != null && insight.impact_amount > 0 && (
                            <Badge variant="secondary" className="text-xs bg-[#34D399]/10 text-[#34D399] border-[#34D399]/20">
                              {prefix}{Math.abs(insight.impact_amount).toLocaleString()}/yr saveable
                            </Badge>
                          )}
                        </div>
                        <p className={`text-base leading-relaxed mb-2 ${sevConfig.text}`}>
                          {insight.description}
                        </p>
                        <div className="flex items-start gap-2 bg-[#131B45]/60 rounded-lg p-2.5">
                          <ChevronRight className="w-4 h-4 text-[#67E8F9] mt-0.5 shrink-0" />
                          <p className="text-base font-medium text-[#EAF0FF] leading-relaxed">{insight.action}</p>
                        </div>
                      </div>
                    </div>
                  </SpotlightCard>
                </motion.div>
              )
            })}
          </AnimatePresence>

          {/* ── Data Exhaust Summary ── */}
          {exhaust && (
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.8 }}
            >
              <SpotlightCard>
                <div className="flex items-center gap-2 mb-4">
                  <BarChart3 className="w-5 h-5 text-[#9AA8D9]" />
                  <h3 className="font-semibold text-[15px] text-[#A8B8FF]">Raw Data Exhaust Signals</h3>
                </div>

                {/* Day of Week Pattern */}
                {exhaust.day_of_week_pattern && (
                  <div className="mb-4">
                    <p className="text-sm text-[#9AA8D9] mb-2">Spending by Day of Week</p>
                    <div className="flex items-end gap-1.5 h-16">
                      {Object.entries(exhaust.day_of_week_pattern.totals as Record<string, number>).map(
                        ([day, total]) => {
                          const max = Math.max(
                            ...Object.values(exhaust.day_of_week_pattern.totals as Record<string, number>)
                          )
                          const pct = max > 0 ? (total / max) * 100 : 0
                          const isPeak = day === exhaust.day_of_week_pattern.peak_day
                          return (
                            <div key={day} className="flex-1 flex flex-col items-center gap-1">
                              <motion.div
                                className="w-full rounded-t transition-all duration-500"
                                initial={{ height: 0 }}
                                animate={{ height: `${Math.max(pct, 4)}%` }}
                                transition={{ duration: 0.6, delay: 0.1 }}
                                style={{
                                  background: isPeak ? '#67E8F9' : '#283569',
                                }}
                              />
                              <span className={`text-[9px] ${isPeak ? 'text-[#67E8F9] font-bold' : 'text-[#9AA8D9]'}`}>
                                {day.slice(0, 3)}
                              </span>
                            </div>
                          )
                        }
                      )}
                    </div>
                  </div>
                )}

                {/* Merchant Clusters */}
                {exhaust.merchant_clusters && Object.keys(exhaust.merchant_clusters).length > 0 && (
                  <div className="mb-4">
                    <p className="text-sm text-[#9AA8D9] mb-2">Behavioral Clusters</p>
                    <div className="flex flex-wrap gap-2">
                      {Object.entries(exhaust.merchant_clusters as Record<string, { count: number; total: number }>).map(
                        ([cluster, data]) => (
                          <Badge key={cluster} variant="outline" className="text-xs gap-1 border-[#283569] text-[#A8B8FF]">
                            {cluster.replace(/_/g, ' ')}
                            <span className="text-[#9AA8D9]">({data.count})</span>
                          </Badge>
                        )
                      )}
                    </div>
                  </div>
                )}

                {/* Detected Subscriptions */}
                {exhaust.subscription_detection?.length > 0 && (
                  <div className="mb-4">
                    <p className="text-sm text-[#9AA8D9] mb-2">Detected Subscriptions</p>
                    <div className="space-y-1.5">
                      {(exhaust.subscription_detection as Array<{
                        merchant: string; monthly_cost: number; months_detected: number; annual_cost: number
                      }>).slice(0, 8).map((sub, i) => (
                        <div key={i} className="flex flex-col sm:flex-row sm:items-center justify-between gap-1 text-sm">
                          <span className="text-[#EAF0FF] truncate">{sub.merchant}</span>
                          <div className="flex items-center gap-2 shrink-0">
                            <span className="text-[#9AA8D9]">{sub.months_detected}mo</span>
                            <span className="font-medium text-[#EAF0FF]">{prefix}{sub.monthly_cost.toFixed(2)}/mo</span>
                          </div>
                        </div>
                      ))}
                      {(() => {
                        const subs = exhaust.subscription_detection as Array<{ annual_cost: number }>
                        const totalAnnual = subs.reduce((s, sub) => s + (sub.annual_cost || 0), 0)
                        return totalAnnual > 0 ? (
                          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-1 text-sm pt-2 mt-2 border-t border-[#283569]/30">
                            <span className="text-[#9AA8D9] font-medium">Total Annual Subscription Cost</span>
                            <span className="font-bold text-[#FF6B9A]">{prefix}{totalAnnual.toLocaleString()}/yr</span>
                          </div>
                        ) : null
                      })()}
                    </div>
                  </div>
                )}

                {/* Lifestyle Scores */}
                {exhaust.lifestyle_indicators && (
                  <div>
                    <p className="text-sm text-[#9AA8D9] mb-2">Lifestyle Scores</p>
                    <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2">
                      {[
                        { label: 'Coffee Addict', val: (exhaust.lifestyle_indicators as any).coffee_addict_score, emoji: '☕' },
                        { label: 'Foodie', val: (exhaust.lifestyle_indicators as any).foodie_score, emoji: '🍕' },
                        { label: 'Ride-Hailing', val: (exhaust.lifestyle_indicators as any).ride_hailing_dependency, emoji: '🚗' },
                        { label: 'Digital Subs', val: (exhaust.lifestyle_indicators as any).digital_subscriber_count, emoji: '📱' },
                        { label: 'Travel Bug', val: (exhaust.lifestyle_indicators as any).travel_transactions, emoji: '✈️' },
                        { label: 'Micro-Txn %', val: `${(exhaust.lifestyle_indicators as any).micro_transaction_ratio}%`, emoji: '🪙' },
                      ].map((item, i) => (
                        <div key={i} className="flex items-center gap-2 bg-[#131B45]/40 rounded-lg p-2">
                          <span className="text-base">{item.emoji}</span>
                          <div>
                            <p className="text-[10px] text-[#9AA8D9] uppercase">{item.label}</p>
                            <p className="text-sm font-bold text-[#EAF0FF]">{item.val}</p>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </SpotlightCard>
            </motion.div>
          )}

          {/* Regenerate */}
          <div className="text-center pb-4">
            <Button variant="ghost" onClick={fetchInsights} className="text-[#9AA8D9] hover:text-[#67E8F9]">
              <Sparkles className="w-4 h-4 mr-2" />
              Regenerate Insights
            </Button>
          </div>
        </motion.div>
      )}
    </div>
  )
}
