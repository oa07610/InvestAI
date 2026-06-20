import axios from 'axios'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || '/api',
  timeout: 60000,
})

export type DataSource = 'csv' | 'supabase'

export const balanceApi = {
  // Health
  health: () => api.get('/health'),

  // Users
  register: (data: { name: string; phone: string; age?: number; monthly_income?: number }) =>
    api.post('/users/register', data),
  getProfile: (id: number) => api.get(`/users/${id}/profile`),
  submitRiskQuiz: (id: number, answers: number[]) =>
    api.post(`/users/${id}/risk-quiz`, { answers }),

  // Transactions
  getAnalysis: (userId: number, source?: DataSource) =>
    api.get(`/transactions/${userId}/analysis`, { params: source ? { source } : {} }),
  getTransactions: (userId: number, source?: DataSource) =>
    api.get(`/transactions/${userId}/list`, { params: source ? { source } : {} }),

  // Recommendations (long-running)
  generateRecommendation: (
    userId: number,
    source?: DataSource,
    halalPreference?: boolean,
    preferences?: { user_prompt?: string; goal?: string; horizon_years?: number; monthly_contribution?: number },
  ) =>
    api.post(
      '/recommendations/generate',
      {
        user_id: userId,
        source,
        halal_preference: halalPreference,
        ...preferences,
      },
      { timeout: 120000 },
    ),

  // AI Insights
  getInsights: (userId: number, source?: DataSource) =>
    api.get(`/insights/${userId}`, { params: source ? { source } : {}, timeout: 120000 }),

  // Admin
  getAdminUsers: () => api.get('/admin/users'),
  simulateTransaction: (data: { user_id: number; merchant: string; amount: number }) =>
    api.post('/admin/simulate-transaction', null, { params: data }),
  sendWeeklyReport: (userId: number) =>
    api.post('/admin/send-weekly-report', null, { params: { user_id: userId } }),
  sendNotification: (data: { user_id: number; message: string }) =>
    api.post('/admin/send-notification', null, { params: data }),

  // Chat (Gemini)
  sendChatMessage: (data: { user_id: number; message: string; data_source: string }) =>
    api.post('/chat/message', data, { timeout: 120000 }),
  getChatHistory: (userId: number) => api.get(`/chat/history/${userId}`),
  clearChatHistory: (userId: number) => api.delete(`/chat/history/${userId}`),
  getChatStatus: () => api.get('/chat/status'),
}

export default api
