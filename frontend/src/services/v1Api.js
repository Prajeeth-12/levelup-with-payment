import axios from 'axios'
import { getApiBaseUrl, getAuthHeaders } from './httpClient'

export const v1Client = axios.create({
  baseURL: getApiBaseUrl(),
})

const authHeaders = getAuthHeaders

export const v1Api = {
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
  saveVaultNote: async (filePath, content, sourceUrl = null) =>
    (
      await v1Client.put(
        '/api/v1/vault/notes',
        sourceUrl === null ? { file_path: filePath, content } : { file_path: filePath, content, source_url: sourceUrl },
        { headers: await authHeaders() }
      )
    ).data,
  syncVaultFiles: async (files, prune = false) =>
    (await v1Client.post('/api/v1/vault/sync', { files, prune }, { headers: await authHeaders() })).data,
  deleteVaultNote: async (noteId) =>
    (await v1Client.delete(`/api/v1/vault/notes/${encodeURIComponent(noteId)}`, { headers: await authHeaders() })).data,
  extractNoteTasks: async (noteId) =>
    (await v1Client.post(`/api/v1/vault/notes/${encodeURIComponent(noteId)}/extract-tasks`, {}, { headers: await authHeaders() })).data,
  linkRelatedNotes: async (noteId) =>
    (await v1Client.post(`/api/v1/vault/notes/${encodeURIComponent(noteId)}/link-related`, {}, { headers: await authHeaders() })).data,
  uploadVaultAsset: async (file) => {
    const form = new FormData()
    form.append('file', file)
    return (await v1Client.post('/api/v1/vault/assets', form, { headers: await authHeaders() })).data
  },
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

  // Unified SQL / RDS Categories, Skills, Tasks & Goals
  listCategories: async () =>
    (await v1Client.get('/api/v1/skills/categories', { headers: await authHeaders() })).data,
  createCategory: async (body) =>
    (await v1Client.post('/api/v1/skills/categories', body, { headers: await authHeaders() })).data,
  updateCategory: async (id, body) =>
    (await v1Client.patch(`/api/v1/skills/categories/${encodeURIComponent(id)}`, body, { headers: await authHeaders() })).data,
  deleteCategory: async (id) =>
    (await v1Client.delete(`/api/v1/skills/categories/${encodeURIComponent(id)}`, { headers: await authHeaders() })).data,

  listSkills: async () =>
    (await v1Client.get('/api/v1/skills', { headers: await authHeaders() })).data,
  createSkill: async (body) =>
    (await v1Client.post('/api/v1/skills', body, { headers: await authHeaders() })).data,
  updateSkill: async (id, body) =>
    (await v1Client.patch(`/api/v1/skills/${encodeURIComponent(id)}`, body, { headers: await authHeaders() })).data,
  deleteSkill: async (id) =>
    (await v1Client.delete(`/api/v1/skills/${encodeURIComponent(id)}`, { headers: await authHeaders() })).data,

  listTasks: async () =>
    (await v1Client.get('/api/v1/tasks', { headers: await authHeaders() })).data,
  createTask: async (body) =>
    (await v1Client.post('/api/v1/tasks', body, { headers: await authHeaders() })).data,
  updateTask: async (id, body) =>
    (await v1Client.patch(`/api/v1/tasks/${encodeURIComponent(id)}`, body, { headers: await authHeaders() })).data,
  deleteTask: async (id) =>
    (await v1Client.delete(`/api/v1/tasks/${encodeURIComponent(id)}`, { headers: await authHeaders() })).data,

  listGoals: async () =>
    (await v1Client.get('/api/v1/goals', { headers: await authHeaders() })).data,
  createGoal: async (body) =>
    (await v1Client.post('/api/v1/goals', body, { headers: await authHeaders() })).data,
  updateGoal: async (id, body) =>
    (await v1Client.patch(`/api/v1/goals/${encodeURIComponent(id)}`, body, { headers: await authHeaders() })).data,
  deleteGoal: async (id) =>
    (await v1Client.delete(`/api/v1/goals/${encodeURIComponent(id)}`, { headers: await authHeaders() })).data,

  // Skill Gap Analyzer history (RDS / SQL)
  listGapAnalyses: async () =>
    (await v1Client.get('/api/v1/gap-analyses', { headers: await authHeaders() })).data,
  deleteGapAnalysis: async (id) =>
    (await v1Client.delete(`/api/v1/gap-analyses/${encodeURIComponent(id)}`, { headers: await authHeaders() })).data,

  // Cloud Chat History (BlobStore-backed)
  getChatHistory: async () =>
    (await v1Client.get('/api/v1/chat/history', { headers: await authHeaders() })).data,
  saveChatHistory: async (messages) =>
    (await v1Client.put('/api/v1/chat/history', { messages }, { headers: await authHeaders() })).data,

  // Unified SQL / RDS Profiles & Roadmaps
  getProfile: async () =>
    (await v1Client.get('/api/v1/profiles/me', { headers: await authHeaders() })).data,
  saveProfile: async (body) =>
    (await v1Client.post('/api/v1/profiles/me', body, { headers: await authHeaders() })).data,

  listRoadmaps: async () =>
    (await v1Client.get('/api/v1/roadmaps', { headers: await authHeaders() })).data,
  adoptRoadmap: async (body) =>
    (await v1Client.post('/api/v1/roadmaps/adopt', body, { headers: await authHeaders() })).data,
  activateRoadmap: async (id) =>
    (await v1Client.post(`/api/v1/roadmaps/${encodeURIComponent(id)}/activate`, {}, { headers: await authHeaders() })).data,
  updateRoadmapPhase: async (roadmapId, phaseIndex, status) =>
    (await v1Client.patch(`/api/v1/roadmaps/${encodeURIComponent(roadmapId)}/phases/${phaseIndex}`, { status }, { headers: await authHeaders() })).data,
  deleteRoadmap: async (id) =>
    (await v1Client.delete(`/api/v1/roadmaps/${encodeURIComponent(id)}`, { headers: await authHeaders() })).data,

  // Custom MCP API Keys (Google / Gemini / Antigravity)
  listMcpKeys: async () =>
    (await v1Client.get('/api/v1/mcp/keys', { headers: await authHeaders() })).data,
  createMcpKey: async (name) =>
    (await v1Client.post('/api/v1/mcp/keys', { name }, { headers: await authHeaders() })).data,
  revokeMcpKey: async (id) =>
    (await v1Client.delete(`/api/v1/mcp/keys/${encodeURIComponent(id)}`, { headers: await authHeaders() })).data,
}
