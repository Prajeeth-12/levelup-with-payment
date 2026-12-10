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
}
