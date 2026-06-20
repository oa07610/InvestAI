import api from '@/api/client'

export const uploadApi = {
  // Upload CSV file — AI parses & categorises
  uploadCSV: (file: File, userId?: number) => {
    const formData = new FormData()
    formData.append('file', file)
    if (userId) formData.append('user_id', userId.toString())

    return api.post('/upload/csv', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 180000, // AI parsing can take time
    })
  },

  // Quick rule-based preview (no AI)
  previewCSV: (file: File) => {
    const formData = new FormData()
    formData.append('file', file)

    return api.post('/upload/csv/preview', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },

  // Get uploaded CSV info
  getUploadedCSVInfo: (userId: number) =>
    api.get(`/upload/csv/${userId}/info`),

  // Upload PDF file — AI parses & categorises
  uploadPDF: (file: File, userId?: number) => {
    const formData = new FormData()
    formData.append('file', file)
    if (userId) formData.append('user_id', userId.toString())

    return api.post('/upload/pdf', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 180000,
    })
  },

  // Preview PDF text before AI parsing
  previewPDF: (file: File) => {
    const formData = new FormData()
    formData.append('file', file)

    return api.post('/upload/pdf/preview', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
}
