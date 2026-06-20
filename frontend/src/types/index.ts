export interface User {
  id: number
  name: string
  phone: string
  age?: number
  risk_profile: string
  halal_preference: boolean
  monthly_income: number
}

export interface SpendingAnalysis {
  total_income: number
  total_spending: number
  fixed: CategoryBreakdown
  discretionary: CategoryBreakdown
  watery: CategoryBreakdown
  surplus_amount: number
  savings_rate: number
  watery_savings_potential: number
  recommended_investment: number
  monthly_breakdown: MonthlyBreakdown[]
  currency?: 'USD' | 'PKR' | 'AED'
  source?: 'csv' | 'supabase'
}

export interface CategoryBreakdown {
  total: number
  percentage: number
  items: MerchantItem[]
}

export interface MerchantItem {
  merchant: string
  total: number
  count: number
}

export interface MonthlyBreakdown {
  month: string
  income: number
  spending: number
  surplus: number
}

export interface RiskQuizResponse {
  risk_profile: string
  risk_score: number
  allocation: {
    equity: number
    fixed_income: number
    mutual_fund: number
  }
}

export interface PortfolioAllocation {
  asset_name: string
  ticker: string
  asset_type: string
  amount_pkr: number
  percentage: number
  expected_return: number
  is_halal: boolean
  rationale: string
  role?: string // growth | stability | hedge | income | liquidity | diversifier
}

export interface RecommendationResult {
  user_id: number
  spending_analysis: {
    total_income: number
    total_spending: number
    surplus_amount: number
    monthly_surplus: number
  }
  risk_profile: string
  halal_preference?: boolean
  recommendation: {
    portfolio?: PortfolioAllocation[]
    total_invested?: number
    expected_annual_return?: number
    summary?: string
    strategy?: Record<string, any>
    report?: Record<string, any>
    raw_output?: string
  }
}

export interface PortfolioData {
  user_id: number
  holdings: Holding[]
  total_invested: number
  current_value: number
  total_return: number
  return_percentage: number
  snapshots: PortfolioSnapshot[]
}

export interface Holding {
  id: number
  asset_name: string
  ticker: string
  asset_type: string
  amount: number
  quantity: number
  purchase_price: number
  current_price: number
  current_value?: number
  return_pct?: number
  status: string
}

export interface PortfolioSnapshot {
  id: number
  snapshot_date: string
  total_invested: number
  current_value: number
  return_percentage: number
}

// Data Exhaust Insights types
export interface HealthScoreBreakdown {
  savings_rate: number
  spending_consistency: number
  subscription_health: number
  income_diversity: number
  micro_leak_control: number
  velocity_trend: number
}

export interface SavingsAction {
  action: string
  monthly_impact: number
}

export interface PersonaProfile {
  archetype: string
  traits: string[]
  lifestyle_summary: string
  financial_type: string
  spending_personality: string
  financial_health_score: number
  health_score_breakdown: HealthScoreBreakdown
  risk_flags: string[]
  one_liner: string
  monthly_savings_potential: number
  top_savings_actions: SavingsAction[]
}

export interface InsightItem {
  title: string
  description: string
  action: string
  category: 'behavioral' | 'saving_opportunity' | 'anomaly' | 'trend' | 'optimization' | 'lifestyle' | 'personality'
  severity: 'info' | 'warning' | 'opportunity'
  impact_amount: number | null
}

export interface InsightsResponse {
  user_id: number
  persona: PersonaProfile
  insights: InsightItem[]
  monthly_narrative: string
  data_exhaust: Record<string, any>
  generated_at: string
}

// Agent pipeline types
export interface AgentStep {
  id: string
  name: string
  role: string
  icon: string
  color: string
  status: 'waiting' | 'active' | 'streaming' | 'done'
  output: string
  streamedText: string
}

export type AgentStage = 'spending' | 'profiler' | 'researcher' | 'screener' | 'builder' | 'system'
  // Legacy stages kept for backward compat
  | 'risk' | 'market' | 'instruments' | 'investment'

export interface AgentStreamEvent {
  type: 'stage_start' | 'stage_update' | 'stage_done' | 'stage_error' | 'heartbeat' | 'result' | 'error'
  stage: AgentStage
  message: string
  timestamp: string
  data?: Record<string, any>
}

// Chat message type (shared between Chat page and AppContext)
export interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
  thinking?: string
}
