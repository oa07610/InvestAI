import { createContext, useContext, useState, useEffect, useCallback, type ReactNode } from 'react'
import { balanceApi, type DataSource } from '@/api/client'
import type { User, SpendingAnalysis, InsightsResponse, RecommendationResult, AgentStreamEvent, ChatMessage } from '@/types'

type InvestPhase = 'idle' | 'agents' | 'loading' | 'result' | 'error'

interface AppState {
  userId: number
  user: User | null
  analysis: SpendingAnalysis | null
  insights: InsightsResponse | null
  insightsLoading: boolean
  insightsError: string | null
  loading: boolean
  dataSource: DataSource | null
  refreshAll: () => Promise<void>
  fetchInsights: () => Promise<void>
  setUserId: (id: number) => void
  switchDataSource: (source: DataSource, newUserId?: number) => void
  // Invest page state (persisted across navigation)
  investPhase: InvestPhase
  setInvestPhase: (phase: InvestPhase) => void
  investResult: RecommendationResult | null
  setInvestResult: (result: RecommendationResult | null) => void
  investError: string
  setInvestError: (error: string) => void
  agentEvents: AgentStreamEvent[]
  setAgentEvents: React.Dispatch<React.SetStateAction<AgentStreamEvent[]>>
  // Chat state (persisted across navigation)
  chatMessages: ChatMessage[]
  setChatMessages: React.Dispatch<React.SetStateAction<ChatMessage[]>>
}

const AppContext = createContext<AppState | null>(null)

export function AppProvider({ children }: { children: ReactNode }) {
  const [userId, setUserIdState] = useState(() =>
    Number(
      localStorage.getItem('balance_user_id')
      || localStorage.getItem('baqi_user_id')
      || '0'
    )
  )
  const [dataSource, setDataSource] = useState<DataSource | null>(() => {
    const persistedSource = localStorage.getItem('balance_data_source')
      || localStorage.getItem('baqi_data_source')
    return (persistedSource as DataSource) || null
  })
  const [user, setUser] = useState<User | null>(null)
  const [analysis, setAnalysis] = useState<SpendingAnalysis | null>(null)
  const [insights, setInsights] = useState<InsightsResponse | null>(null)
  const [insightsLoading, setInsightsLoading] = useState(false)
  const [insightsError, setInsightsError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  // Invest page state — lives in context so it survives navigation
  const [investPhase, setInvestPhase] = useState<InvestPhase>('idle')
  const [investResult, setInvestResult] = useState<RecommendationResult | null>(null)
  const [investError, setInvestError] = useState('')
  const [agentEvents, setAgentEvents] = useState<AgentStreamEvent[]>([])

  // Chat state — lives in context so it survives navigation between tabs
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([])

  // Refresh key — incremented by switchDataSource to force re-fetch even when
  // source/userId haven't changed (e.g. re-uploading a CSV for the same user)
  const [refreshKey, setRefreshKey] = useState(0)

  const setUserId = useCallback((id: number) => {
    localStorage.setItem('balance_user_id', String(id))
    setUserIdState(id)
  }, [])

  const switchDataSource = useCallback((source: DataSource, newUserId?: number) => {
    localStorage.setItem('balance_data_source', source)
    setDataSource(source)
    // Clear stale data from previous source
    setAnalysis(null)
    setInsights(null)
    setInsightsError(null)
    setUser(null)
    // Reset invest state for new data source
    setInvestPhase('idle')
    setInvestResult(null)
    setInvestError('')
    setAgentEvents([])
    setChatMessages([])
    if (newUserId !== undefined) {
      setUserId(newUserId)
    }
    // Always bump refresh key so the fetch effect fires even when
    // source and userId are unchanged (e.g. re-uploading CSV for same user)
    setRefreshKey(k => k + 1)
  }, [setUserId])

  const refreshAll = useCallback(async () => {
    if (!dataSource) {
      setLoading(false)
      return
    }

    setLoading(true)
    const id = userId || 1

    try {
      const analysisRes = await balanceApi.getAnalysis(id, dataSource)
      setAnalysis(analysisRes.data)
    } catch {
      // No data available for this source
    }

    // Profile is only relevant for supabase users
    if (userId && dataSource === 'supabase') {
      try {
        const profileRes = await balanceApi.getProfile(userId)
        setUser(profileRes.data)
      } catch {
        // User might not exist
      }
    }

    setLoading(false)
  }, [userId, dataSource])

  const fetchInsights = useCallback(async () => {
    const id = userId || 1
    if (!dataSource) return
    setInsightsLoading(true)
    setInsightsError(null)
    try {
      const res = await balanceApi.getInsights(id, dataSource)
      setInsights(res.data)
    } catch (err: any) {
      const msg = err?.response?.data?.detail
        || (err?.code === 'ECONNABORTED' ? 'Request timed out — the AI is processing a large dataset. Please try again.' : null)
        || err?.message
        || 'Failed to generate insights. Please try again.'
      setInsightsError(msg)
    } finally {
      setInsightsLoading(false)
    }
  }, [userId, dataSource])

  useEffect(() => {
    if (dataSource) {
      refreshAll()
    }
    // refreshKey is bumped by switchDataSource to force re-fetch when
    // source/userId are unchanged
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refreshAll, dataSource, refreshKey])

  return (
    <AppContext.Provider value={{
      userId, user, analysis, insights, insightsLoading, insightsError, loading,
      dataSource, refreshAll, fetchInsights, setUserId, switchDataSource,
      investPhase, setInvestPhase, investResult, setInvestResult,
      investError, setInvestError,
      agentEvents, setAgentEvents,
      chatMessages, setChatMessages,
    }}>
      {children}
    </AppContext.Provider>
  )
}

export function useApp() {
  const ctx = useContext(AppContext)
  if (!ctx) throw new Error('useApp must be used within AppProvider')
  return ctx
}
