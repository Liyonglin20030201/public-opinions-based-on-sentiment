import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json'
  }
})

api.interceptors.response.use(
  response => response,
  error => {
    console.error('API Error:', error)
    return Promise.reject(error)
  }
)

export const healthApi = {
  check: () => api.get('/health')
}

export const statsApi = {
  get: () => api.get('/stats')
}

export const commentsApi = {
  list: (params = {}) => api.get('/comments', { params }),
  detail: (commentId) => api.get(`/comments/${commentId}`)
}

export const trendsApi = {
  get: (params = {}) => api.get('/trends', { params })
}

export const distributionApi = {
  get: (params = {}) => api.get('/distribution', { params })
}

export const peaksApi = {
  get: (params = {}) => api.get('/peaks', { params })
}

export const alertsApi = {
  list: (params = {}) => api.get('/alerts', { params }),
  stats: () => api.get('/alerts/stats'),
  resolve: (alertId, resolvedBy) => api.post(`/alerts/${alertId}/resolve`, { resolved_by: resolvedBy })
}

export const analysisApi = {
  analyze: (text, commentId = '') => api.post('/analyze', { text, comment_id: commentId }),
  analyzeBatch: (texts, commentIds = null) => api.post('/analyze/batch', { texts, comment_ids: commentIds })
}

export default {
  healthApi,
  statsApi,
  commentsApi,
  trendsApi,
  distributionApi,
  peaksApi,
  alertsApi,
  analysisApi
}
