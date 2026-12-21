import axios from 'axios'
import { getEffectiveIdToken } from '../firebase'

const getBaseUrl = () => {
  if (import.meta.env.VITE_API_URL) return import.meta.env.VITE_API_URL
  if (typeof window !== 'undefined' && (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1')) {
    return 'http://localhost:8000'
  }
  return ''
}

export const v1Client = axios.create({
  baseURL: getBaseUrl(),
})

const authHeaders = async () => {
  const token = await getEffectiveIdToken()
  return token ? { Authorization: `Bearer ${token}` } : {}
}

export const v1Api = {
  getPlans: async () => (await v1Client.get('/api/v1/billing/plans')).data,
  getBillingStatus: async () =>
    (await v1Client.get('/api/v1/billing/status', { headers: await authHeaders() })).data,
  createCheckout: async (planCode, idempotencyKey) =>
    (
      await v1Client.post(
        '/api/v1/billing/checkout',
        { plan_code: planCode },
        {
          headers: {
            ...(await authHeaders()),
            'Idempotency-Key': idempotencyKey,
          },
        }
      )
    ).data,
  getPublicPortfolio: async (username) =>
    (await v1Client.get(`/api/v1/u/${encodeURIComponent(username)}`)).data,
  listPortfolioProjects: async () =>
    (await v1Client.get('/api/v1/portfolio/projects', { headers: await authHeaders() })).data,

  // Knowledge Graph & Cloud Vault
  getGraph: async (mode = 'all') =>
    (await v1Client.get(`/api/v1/graph?mode=${encodeURIComponent(mode)}`, { headers: await authHeaders() })).data,
  listVaultNotes: async () =>
    (await v1Client.get('/api/v1/vault/notes', { headers: await authHeaders() })).data,
  getVaultNote: async (noteId) =>
    (await v1Client.get(`/api/v1/vault/notes/${encodeURIComponent(noteId)}`, { headers: await authHeaders() })).data,
  saveVaultNote: async (filePath, content) =>
    (await v1Client.put('/api/v1/vault/notes', { file_path: filePath, content }, { headers: await authHeaders() })).data,
  syncVaultFiles: async (files, prune = false) =>
    (await v1Client.post('/api/v1/vault/sync', { files, prune }, { headers: await authHeaders() })).data,
  deleteVaultNote: async (noteId) =>
    (await v1Client.delete(`/api/v1/vault/notes/${encodeURIComponent(noteId)}`, { headers: await authHeaders() })).data,
  extractNoteTasks: async (noteId) =>
    (await v1Client.post(`/api/v1/vault/notes/${encodeURIComponent(noteId)}/extract-tasks`, {}, { headers: await authHeaders() })).data,
  generateVaultQuiz: async (noteId) =>
    (await v1Client.post('/api/v1/ai-coach/vault-quiz', { note_id: noteId }, { headers: await authHeaders() })).data,
  askVault: async (question) =>
    (await v1Client.post('/api/v1/ai-coach/vault-ask', { question }, { headers: await authHeaders() })).data,
  exportVaultZip: async () =>
    (
      await v1Client.get('/api/v1/vault/export', {
        headers: await authHeaders(),
        responseType: 'blob',
      })
    ).data,
}
