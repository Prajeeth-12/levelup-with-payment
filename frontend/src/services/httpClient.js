import { getEffectiveIdToken } from '../firebase'

export const getApiBaseUrl = () => {
  if (import.meta.env.VITE_API_URL) return import.meta.env.VITE_API_URL
  if (
    typeof window !== 'undefined' &&
    (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1')
  ) {
    return 'http://localhost:8000'
  }
  return ''
}

export const resolveAssetUrl = (url = '') => {
  if (!url) return ''
  if (url.startsWith('/api/')) return `${getApiBaseUrl()}${url}`
  return url
}

export const getAuthHeaders = async () => {
  try {
    const token = await getEffectiveIdToken()
    return token ? { Authorization: `Bearer ${token}` } : {}
  } catch {
    return {}
  }
}
