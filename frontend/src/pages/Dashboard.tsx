import { useState } from 'react'
import { motion } from 'framer-motion'
import { useNavigate } from 'react-router-dom'
import { PieChart, Pie, Cell, ResponsiveContainer, AreaChart, Area, XAxis, YAxis, Tooltip } from 'recharts'
import { Card } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Dialog, DialogContent, DialogTitle, DialogDescription } from '@/components/ui/dialog'
import { formatMoney } from '@/lib/utils'
import { useApp } from '@/context/AppContext'
import UploadCSV from '@/components/UploadCSV'
import { SpotlightCard } from '@/components/ui/spotlight-card'
import { TextGenerate } from '@/components/ui/text-generate'
import { AnimatedCounter } from '@/components/ui/animated-counter'
import { Meteors } from '@/components/ui/meteors'
import { GlowingBorder } from '@/components/ui/glowing-border'
import {
  TrendingUp, Wallet, PiggyBank, AlertTriangle, ArrowRight, Bot,
  Loader2, FileSpreadsheet, Globe
} from 'lucide-react'

export default function Dashboard() {
  const { userId, user, analysis, loading, dataSource, setUserId, switchDataSource, refreshAll } = useApp()
  const [demoLoading, setDemoLoading] = useState(false)
  const [showUploadModal, setShowUploadModal] = useState(false)
  const navigate = useNavigate()

  const handleUploadComplete = async (uploadData: any) => {
    setShowUploadModal(false)
    const uploadUserId = uploadData.user_id || 1
    switchDataSource('csv', uploadUserId)
  }

  const handleCSVClick = () => {
    setShowUploadModal(true)
  }

  const handleDemo = async () => {
    setDemoLoading(true)
    try {
      // Load the built-in demo transaction data
      switchDataSource('csv', 1)
    } catch (err) {
      console.error(err)
    } finally {
      setDemoLoading(false)
    }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center h-[60vh]">
        <div className="flex flex-col items-center gap-4">
          <div className="w-12 h-12 rounded-xl bg-[#67E8F9]/10 flex items-center justify-center animate-glow-pulse">
            <Loader2 className="w-6 h-6 animate-spin text-[#67E8F9]" />
          </div>
          <p className="text-[15px] text-[#9AA8D9]">Loading your financial data...</p>
        </div>
      </div>
    )
  }

  // Onboarding state — no data source chosen yet
  if (!dataSource || !analysis) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[75vh] text-center relative px-1 sm:px-0">
        {/* Meteors background */}
        <Meteors count={15} />

        <motion.div
          initial={{ scale: 0.9, opacity: 0 }}
          animate={{ scale: 1, opacity: 1 }}
          transition={{ duration: 0.6 }}
          className="mb-10 relative z-10"
        >
          <div className="w-20 h-20 rounded-2xl bg-[#67E8F9]/10 flex items-center justify-center mx-auto mb-6 animate-float glow-sage">
            <Bot className="w-10 h-10 text-[#67E8F9]" />
          </div>
          <h1 className="text-4xl sm:text-5xl font-bold mb-4">
            <span className="text-gradient">Balance AI</span>
          </h1>
          <div className="text-lg text-[#9AA8D9] max-w-lg mx-auto">
            <TextGenerate
              words="Discover your hidden investment potential. Our AI agents analyze your spending and build a personalized diversified portfolio strategy."
              delay={200}
            />
          </div>
        </motion.div>

        <motion.div
          initial={{ y: 30, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          transition={{ delay: 0.4 }}
          className="w-full max-w-2xl relative z-10"
        >
          <p className="text-sm text-[#9AA8D9] mb-4 font-medium uppercase tracking-wider">Choose your data source</p>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Existing US Transaction Data — Primary */}
            <SpotlightCard
              className="cursor-pointer group"
              spotlightColor="rgba(103, 232, 249, 0.1)"
            >
              <div onClick={!demoLoading ? handleDemo : undefined}>
                <div className="w-11 h-11 rounded-xl bg-[#67E8F9]/10 flex items-center justify-center mb-4 group-hover:scale-110 transition-transform">
                  <Globe className="w-5 h-5 text-[#67E8F9]" />
                </div>
                <h3 className="font-bold text-lg mb-1 text-[#EAF0FF]">US Transaction Data</h3>
                <p className="text-[15px] text-[#9AA8D9] mb-3">
                  Analyze 2+ years of real US transaction data with detailed spending patterns.
                </p>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="secondary" className="bg-[#67E8F9]/10 text-[#67E8F9] border-[#67E8F9]/20 text-xs">USD</Badge>
                  <Badge variant="secondary" className="bg-[#67E8F9]/10 text-[#67E8F9] border-[#67E8F9]/20 text-xs">2+ Years</Badge>
                  <Badge variant="secondary" className="bg-[#67E8F9]/10 text-[#67E8F9] border-[#67E8F9]/20 text-xs">Instant</Badge>
                </div>
                {demoLoading && (
                  <div className="absolute inset-0 bg-card/90 flex items-center justify-center rounded-2xl z-20">
                    <Loader2 className="w-6 h-6 animate-spin text-[#67E8F9]" />
                  </div>
                )}
              </div>
            </SpotlightCard>

            {/* Upload Your Own CSV */}
            <SpotlightCard
              className="cursor-pointer group"
              spotlightColor="rgba(168, 184, 255, 0.1)"
            >
              <div onClick={handleCSVClick}>
                <div className="w-11 h-11 rounded-xl bg-[#A8B8FF]/10 flex items-center justify-center mb-4 group-hover:scale-110 transition-transform">
                  <FileSpreadsheet className="w-5 h-5 text-[#A8B8FF]" />
                </div>
                <h3 className="font-bold text-lg mb-1 text-[#EAF0FF]">Upload Bank Statement</h3>
                <p className="text-[15px] text-[#9AA8D9] mb-3">
                  Upload your own CSV bank statement for personalized analysis.
                </p>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="secondary" className="bg-[#A8B8FF]/10 text-[#A8B8FF] border-[#A8B8FF]/20 text-xs">Your Data</Badge>
                  <Badge variant="secondary" className="bg-[#A8B8FF]/10 text-[#A8B8FF] border-[#A8B8FF]/20 text-xs">CSV</Badge>
                  <Badge variant="secondary" className="bg-[#A8B8FF]/10 text-[#A8B8FF] border-[#A8B8FF]/20 text-xs">Custom</Badge>
                </div>
              </div>
            </SpotlightCard>
          </div>

          {/* Upload Modal */}
          <Dialog open={showUploadModal} onOpenChange={setShowUploadModal}>
            <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto bg-card border-border" aria-describedby={undefined}>
              <DialogTitle className="sr-only">Upload Bank Statement</DialogTitle>
              <UploadCSV
                userId={userId || undefined}
                onUploadComplete={handleUploadComplete}
                onCancel={() => setShowUploadModal(false)}
              />
            </DialogContent>
          </Dialog>
        </motion.div>
      </div>
    )
  }

  // Dashboard with data
  const cur = analysis.currency
  const fmt = (v: number) => formatMoney(v, cur)
  const months = analysis.monthly_breakdown.length || 6

  const pieData = [
    { name: 'Fixed', value: analysis.fixed.percentage, color: '#7AA2FF' },
    { name: 'Discretionary', value: analysis.discretionary.percentage, color: '#67E8F9' },
    { name: 'Watery', value: analysis.watery.percentage, color: '#A8B8FF' },
    { name: 'Surplus', value: analysis.savings_rate, color: '#4F7CFF' },
  ]

  const monthlyData = analysis.monthly_breakdown.map(m => ({
    ...m,
    month: m.month.slice(0, 7),
  }))

  return (
    <div className="space-y-6">
      {/* Header */}
      <motion.div
        initial={{ opacity: 0, y: -10 }}
        animate={{ opacity: 1, y: 0 }}
        className="flex flex-col sm:flex-row sm:items-center justify-between gap-3"
      >
        <div>
          <h1 className="text-2xl font-bold text-[#EAF0FF]">
            {user ? `Welcome back, ${user.name?.split(' ')[0] || 'there'}` : 'Welcome back'}
          </h1>
          <p className="text-[15px] text-[#9AA8D9] mt-1">
            {months}-month analysis
          </p>
        </div>
        <Badge variant="secondary" className="bg-[#67E8F9]/10 text-[#67E8F9] border-[#67E8F9]/20 self-start sm:self-auto">
          {dataSource === 'csv' ? 'CSV Data' : 'Demo Data'}
        </Badge>
      </motion.div>

      {/* Surplus Highlight Card */}
      <GlowingBorder>
        <div className="p-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <p className="text-sm text-[#9AA8D9] uppercase tracking-wider mb-1">Your Monthly Surplus</p>
              <p className="text-3xl font-bold text-[#67E8F9]">
                <AnimatedCounter
                  value={analysis.surplus_amount / months}
                  formatter={(v) => formatMoney(v, cur)}
                />
              </p>
              <p className="text-sm text-[#9AA8D9] mt-2">
                {analysis.savings_rate.toFixed(1)}% savings rate • Potential: {fmt(analysis.recommended_investment / months)}/mo
              </p>
            </div>
            <div className="w-14 h-14 rounded-xl bg-[#67E8F9]/10 flex items-center justify-center glow-sage">
              <TrendingUp className="w-7 h-7 text-[#67E8F9]" />
            </div>
          </div>
        </div>
      </GlowingBorder>

      {/* Stats Grid */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <SpotlightCard>
          <div className="flex items-center gap-3 mb-3">
            <div className="w-9 h-9 rounded-lg bg-[#7AA2FF]/15 flex items-center justify-center">
              <Wallet className="w-5 h-5 text-[#67E8F9]" />
            </div>
            <p className="text-sm text-[#9AA8D9] uppercase tracking-wider">Total Income</p>
          </div>
          <p className="text-2xl font-bold text-[#EAF0FF]">
            <AnimatedCounter value={analysis.total_income} formatter={(v) => formatMoney(v, cur)} />
          </p>
          <p className="text-sm text-[#9AA8D9] mt-1">{fmt(analysis.total_income / months)}/month avg</p>
        </SpotlightCard>

        <SpotlightCard>
          <div className="flex items-center gap-3 mb-3">
            <div className="w-9 h-9 rounded-lg bg-[#A8B8FF]/10 flex items-center justify-center">
              <PiggyBank className="w-5 h-5 text-[#A8B8FF]" />
            </div>
            <p className="text-sm text-[#9AA8D9] uppercase tracking-wider">Total Expenses</p>
          </div>
          <p className="text-2xl font-bold text-[#EAF0FF]">
            <AnimatedCounter value={analysis.total_spending} formatter={(v) => formatMoney(v, cur)} />
          </p>
          <p className="text-sm text-[#9AA8D9] mt-1">{fmt(analysis.total_spending / months)}/month avg</p>
        </SpotlightCard>

        <SpotlightCard spotlightColor="rgba(255, 107, 154, 0.08)">
          <div className="flex items-center gap-3 mb-3">
            <div className="w-9 h-9 rounded-lg bg-[#FF6B9A]/10 flex items-center justify-center">
              <AlertTriangle className="w-5 h-5 text-[#FF6B9A]" />
            </div>
            <p className="text-sm text-[#9AA8D9] uppercase tracking-wider">Watery Spending</p>
          </div>
          <p className="text-2xl font-bold text-[#EAF0FF]">
            <AnimatedCounter value={analysis.watery.total} formatter={(v) => formatMoney(v, cur)} />
          </p>
          <p className="text-sm text-[#FF6B9A] mt-1">{analysis.watery.percentage.toFixed(1)}% of expenses — reducible</p>
        </SpotlightCard>
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
        {/* Spending Pie */}
        <SpotlightCard className="lg:col-span-2">
          <h3 className="font-semibold text-[15px] text-[#A8B8FF] mb-4">Spending Breakdown</h3>
          <div className="flex flex-col sm:flex-row sm:items-center gap-4">
            <div className="w-full sm:w-1/2 h-40">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={pieData} cx="50%" cy="50%" innerRadius={45} outerRadius={65} paddingAngle={3} dataKey="value">
                    {pieData.map((entry, i) => (
                      <Cell key={i} fill={entry.color} stroke="transparent" />
                    ))}
                  </Pie>
                </PieChart>
              </ResponsiveContainer>
            </div>
            <div className="flex-1 space-y-2.5">
              {pieData.map(d => (
                <div key={d.name} className="flex items-center gap-2 text-sm">
                  <div className="w-2.5 h-2.5 rounded-full" style={{ background: d.color }} />
                  <span className="text-[#9AA8D9]">{d.name}</span>
                  <span className="ml-auto font-medium text-[#EAF0FF]">{d.value.toFixed(1)}%</span>
                </div>
              ))}
            </div>
          </div>
        </SpotlightCard>

        {/* Monthly Trend */}
        <SpotlightCard className="lg:col-span-3">
          <h3 className="font-semibold text-[15px] text-[#A8B8FF] mb-4">Monthly Trend</h3>
          <ResponsiveContainer width="100%" height={160}>
            <AreaChart data={monthlyData}>
              <defs>
                <linearGradient id="gradientIncome" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#67E8F9" stopOpacity={0.3} />
                  <stop offset="100%" stopColor="#67E8F9" stopOpacity={0} />
                </linearGradient>
                <linearGradient id="gradientExpense" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#A8B8FF" stopOpacity={0.2} />
                  <stop offset="100%" stopColor="#A8B8FF" stopOpacity={0} />
                </linearGradient>
              </defs>
              <XAxis dataKey="month" tick={{ fontSize: 10, fill: '#9AA8D9' }} axisLine={false} tickLine={false} />
              <YAxis hide />
              <Tooltip
                contentStyle={{
                  background: '#0C1230',
                  border: '1px solid #283569',
                  borderRadius: '10px',
                  boxShadow: '0 4px 20px rgba(0,0,0,0.3)',
                  color: '#EAF0FF',
                  fontSize: '12px',
                }}
                formatter={(val: any) => fmt(Number(val))}
              />
              <Area type="monotone" dataKey="income" stroke="#67E8F9" fill="url(#gradientIncome)" strokeWidth={2} />
              <Area type="monotone" dataKey="spending" stroke="#A8B8FF" fill="url(#gradientExpense)" strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        </SpotlightCard>
      </div>

      {/* AI Recommendation CTA */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.3 }}
      >
        <Card
          className="p-0 overflow-hidden cursor-pointer border-border hover:border-[#67E8F9]/30 transition-all group"
          onClick={() => navigate('/invest')}
        >
          <div className="relative p-6 bg-gradient-to-r from-[#0C1230] via-[#131B45] to-[#0C1230]">
            <div className="absolute inset-0 bg-gradient-to-r from-[#67E8F9]/5 via-transparent to-[#7AA2FF]/5 opacity-0 group-hover:opacity-100 transition-opacity duration-500" />
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 relative z-10">
              <div>
                <Badge variant="secondary" className="mb-2 bg-[#67E8F9]/10 text-[#67E8F9] border-[#67E8F9]/20 text-xs">
                  AI-Powered
                </Badge>
                <h3 className="text-lg font-bold mb-1 text-[#EAF0FF]">
                  Generate Investment Recommendation
                </h3>
                <p className="text-[15px] text-[#9AA8D9]">
                  Watch 4 AI agents collaborate to build your multi-asset portfolio strategy
                </p>
              </div>
              <div className="w-12 h-12 bg-[#67E8F9]/10 rounded-xl flex items-center justify-center group-hover:scale-110 transition-transform">
                <ArrowRight className="w-6 h-6 text-[#67E8F9]" />
              </div>
            </div>
          </div>
        </Card>
      </motion.div>
    </div>
  )
}
