import axios from 'axios'
import { auth, db, getEffectiveUser, getEffectiveIdToken, isAuthBypassed } from '../firebase'
import { getApiBaseUrl } from './httpClient'
import { v1Api } from './v1Api'
import {
  collection,
  deleteDoc,
  doc,
  getDoc,
  getDocs,
  setDoc,
  updateDoc,
  writeBatch,
} from 'firebase/firestore'

const nowIso = () => new Date().toISOString()
const slugify = (value) =>
  String(value || '')
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')

const getApiUrl = () => getApiBaseUrl()


const getUserId = () => getEffectiveUser()?.uid

const getUserCollection = (userId, name) => collection(db, 'users', userId, name)

const ensureUserId = (userId = getUserId()) => {
  const uid = userId || getEffectiveUser()?.uid || localStorage.getItem('levelup_guest_user_id')
  if (!uid) {
    const guestUid = 'guest_' + Math.random().toString(36).substring(2, 9)
    localStorage.setItem('levelup_guest_user_id', guestUid)
    return guestUid
  }
  return uid
}

const mapDocs = (snapshot) =>
  snapshot.docs.map((item) => ({ id: item.id, ...item.data() }))

const normalizeItem = (item) => ({
  ...item,
  createdAt: item.createdAt || nowIso(),
  updatedAt: nowIso(),
})

const normalizeCategoryDoc = (doc) => ({
  ...doc,
  name: doc.name || doc.title || '',
  title: doc.title || doc.name || '',
  key: doc.key || slugify(doc.name || doc.title || doc.id),
  description: doc.description || '',
  userId: doc.userId || getUserId() || '',
})

const normalizeSubskill = (subskill, index = 0) => {
  if (typeof subskill === 'string') {
    return {
      id: `${index}-${subskill}`,
      title: subskill,
      done: false,
    }
  }

  return {
    id: subskill?.id || `${index}-${subskill?.title || 'subskill'}`,
    title: subskill?.title || '',
    done: Boolean(subskill?.done),
  }
}

const normalizeSkillDoc = (doc) => ({
  ...doc,
  title: doc.title || doc.name || '',
  name: doc.name || doc.title || '',
  category: doc.category || doc.categoryKey || doc.categoryId || '',
  categoryId: doc.categoryId || doc.category || doc.categoryKey || '',
  userId: doc.userId || getUserId() || '',
  order: Number(doc.order || 0),
  priority: doc.priority || 'MEDIUM',
  progress: Number(doc.progress || 0),
  status: doc.status || 'NOT_STARTED',
  description: doc.description || '',
  notes: doc.notes || '',
  subskills: Array.isArray(doc.subskills) ? doc.subskills.map(normalizeSubskill) : [],
  lastActiveAt: doc.lastActiveAt || null,
})

const toUiStatus = (status) => (!status || status === 'TODO' ? 'NOT_STARTED' : status)
const toApiStatus = (status) => (!status || status === 'NOT_STARTED' ? 'TODO' : status)

const normalizeTaskDoc = (doc) => ({
  ...doc,
  skillId: doc.skillId || doc.user_skill_id || '',
  priority: doc.priority || 'MEDIUM',
  status: toUiStatus(doc.status),
  notes: doc.notes || '',
  deadline: doc.deadline || '',
  estimated_minutes: doc.estimated_minutes ?? null,
  vault_folder: doc.vault_folder || '',
  note_count: Number(doc.note_count || 0),
  completedAt: doc.completedAt || doc.completed_at || null,
})

const toExportable = (items) =>
  items.map(({ id, ...rest }) => rest)

export const listCategories = async () => {
  try {
    const items = await v1Api.listCategories()
    return (items || []).map(normalizeCategoryDoc)
  } catch (err) {
    console.warn('Error listing categories:', err)
    return []
  }
}

export const createCategory = async (category) => {
  const name = (category.name || category.title || '').trim()
  const item = await v1Api.createCategory({ name, description: category.description?.trim() || '' })
  return normalizeCategoryDoc(item)
}

export const updateCategory = async (categoryId, category) => {
  const name = (category.name || category.title || '').trim()
  const item = await v1Api.updateCategory(categoryId, { name, description: category.description?.trim() || '' })
  return normalizeCategoryDoc(item)
}

export const deleteCategory = async (categoryId) => {
  await v1Api.deleteCategory(categoryId)
  return true
}

export const listSkills = async () => {
  try {
    const items = await v1Api.listSkills()
    return (items || []).map(normalizeSkillDoc).sort((a, b) => Number(a.order || 0) - Number(b.order || 0))
  } catch (err) {
    console.warn('Error listing skills:', err)
    return []
  }
}

export const createSkill = async (skill) => {
  const title = (skill.title || skill.name || '').trim()
  const item = await v1Api.createSkill({
    name: title,
    category: skill.category || 'General',
    categoryId: skill.categoryId || null,
    priority: skill.priority || 'MEDIUM',
    progress: Number(skill.progress ?? 0),
    status: skill.status || undefined,
    notes: skill.notes || '',
    subskills: Array.isArray(skill.subskills) ? skill.subskills.map(normalizeSubskill) : [],
  })
  return normalizeSkillDoc(item)
}

export const updateSkill = async (skillId, skill) => {
  const payload = {}
  if (skill.title !== undefined || skill.name !== undefined) payload.name = (skill.title || skill.name || '').trim()
  if (skill.category !== undefined) payload.category = skill.category
  if (skill.categoryId !== undefined) payload.categoryId = skill.categoryId || null
  if (skill.priority !== undefined) payload.priority = skill.priority
  if (skill.progress !== undefined) payload.progress = Math.max(0, Math.min(100, Number(skill.progress)))
  if (skill.status !== undefined) payload.status = skill.status
  if (skill.notes !== undefined) payload.notes = skill.notes
  if (skill.subskills !== undefined) payload.subskills = skill.subskills.map(normalizeSubskill)
  const item = await v1Api.updateSkill(skillId, payload)
  return normalizeSkillDoc(item)
}

export const deleteSkill = async (skillId) => {
  await v1Api.deleteSkill(skillId)
  return true
}

export const listTasks = async (userId) => {
  const uid = ensureUserId(userId)
  try {
    const raw = await v1Api.listTasks()
    const tasks = (raw || []).map(normalizeTaskDoc)
    try { localStorage.setItem(`levelup_cached_tasks_${uid}`, JSON.stringify(tasks)) } catch {}
    return tasks
  } catch (err) {
    console.warn('Error listing tasks from /api/v1/tasks:', err)
    try {
      const cached = localStorage.getItem(`levelup_cached_tasks_${uid}`)
      if (cached) return JSON.parse(cached)
    } catch {}
    return []
  }
}

export const subscribeToTasks = (userId, onNext, onError) => {
  let cancelled = false
  listTasks(userId)
    .then((tasks) => { if (!cancelled && onNext) onNext(tasks) })
    .catch((err) => { if (!cancelled && onError) onError(err) })
  return () => { cancelled = true }
}

export const createTask = async (task) => {
  const rawEtd = task.estimated_minutes
  const item = await v1Api.createTask({
    title: (task.title || '').trim(),
    notes: task.notes || '',
    priority: task.priority || 'MEDIUM',
    status: toApiStatus(task.status),
    deadline: task.deadline || null,
    estimated_minutes: rawEtd ? Number(rawEtd) : null,
    vault_folder: task.vault_folder || null,
    user_skill_id: task.skillId || task.user_skill_id || null,
  })
  return normalizeTaskDoc(item)
}

export const updateTask = async (taskId, task) => {
  const payload = {}
  if (task.title !== undefined) payload.title = (task.title || '').trim()
  if (task.notes !== undefined) payload.notes = task.notes
  if (task.priority !== undefined) payload.priority = task.priority
  if (task.status !== undefined) payload.status = toApiStatus(task.status)
  if (task.deadline !== undefined) payload.deadline = task.deadline || null
  if (task.estimated_minutes !== undefined) {
    payload.estimated_minutes = task.estimated_minutes ? Number(task.estimated_minutes) : null
  }
  if (task.vault_folder !== undefined) payload.vault_folder = task.vault_folder || null
  if (task.skillId !== undefined || task.user_skill_id !== undefined) {
    payload.user_skill_id = task.skillId || task.user_skill_id || ''
  }
  const item = await v1Api.updateTask(taskId, payload)
  return normalizeTaskDoc(item)
}

export const deleteTask = async (taskId) => {
  await v1Api.deleteTask(taskId)
  return true
}

export const saveSkillsBatch = async (skills) => {
  const updates = Array.isArray(skills) ? skills : []
  await Promise.all(updates.filter((s) => s?.id).map((s) => updateSkill(s.id, s)))
  return true
}

export const linkTaskToSkill = async (taskId, skillId) => {
  await v1Api.updateTask(taskId, { user_skill_id: skillId || '' })
  return true
}

export const exportUserData = async (userId) => {
  const uid = ensureUserId(userId)
  const [categories, skills, tasks] = await Promise.all([
    listCategories(uid),
    listSkills(uid),
    listTasks(uid),
  ])

  return {
    exportedAt: nowIso(),
    categories: toExportable(categories),
    skills: toExportable(skills),
    tasks: toExportable(tasks),
  }
}

export const saveSkillProgress = async (skillId, progress) => {
  const nextProgress = Math.max(0, Math.min(100, Number(progress)))
  await v1Api.updateSkill(skillId, { progress: nextProgress })
  return true
}

export const saveSkillNotes = async (skillId, notes) => {
  await v1Api.updateSkill(skillId, { notes })
  return true
}

export const saveSkillSubskills = async (skillId, subskills) => {
  await v1Api.updateSkill(skillId, { subskills: (subskills || []).map(normalizeSubskill) })
  return true
}

export const getActiveRoadmap = async (userId) => {
  const uid = userId || getEffectiveUser()?.uid || localStorage.getItem('levelup_guest_user_id')
  if (!uid) return null

  // 1. Direct Firestore document fetch
  try {
    const docRef = doc(db, 'users', uid, 'active_roadmap', 'current')
    const docSnap = await getDoc(docRef)
    if (docSnap.exists()) {
      return { id: docSnap.id, ...docSnap.data() }
    }
  } catch (err) {
    console.warn('Firestore direct getDoc failed, attempting backend fallback:', err)
  }

  // 2. Fallback to Backend Admin API
  try {
    const token = await getEffectiveIdToken()
    const API_URL = getApiUrl()
    const res = await axios.get(`${API_URL}/api/career/roadmap?uid=${uid}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {}
    })
    if (res.data && !res.data.message && (res.data.learning_roadmap || res.data.career_decision)) {
      return res.data
    }
  } catch (err) {
    console.warn('Backend active roadmap fallback error:', err)
  }

  return null
}

export const listRoadmaps = async (userId) => {
  const uid = userId || getEffectiveUser()?.uid || localStorage.getItem('levelup_guest_user_id')
  if (!uid) return []

  // 1. Direct Firestore collection fetch
  try {
    const colRef = collection(db, 'users', uid, 'roadmaps')
    const snapshot = await getDocs(colRef)
    if (!snapshot.empty) {
      const items = snapshot.docs.map(d => ({ id: d.id, ...d.data() }))
      items.sort((a, b) => new Date(b.updatedAt || b.updated_at || 0) - new Date(a.updatedAt || a.updated_at || 0))
      return items
    }
  } catch (err) {
    console.warn('Firestore roadmaps list failed, attempting backend fallback:', err)
  }

  // 2. Fallback to Backend API
  try {
    const token = await getEffectiveIdToken()
    const API_URL = getApiUrl()
    const res = await axios.get(`${API_URL}/api/career/roadmaps?uid=${uid}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {}
    })
    if (Array.isArray(res.data) && res.data.length > 0) {
      return res.data
    }
  } catch (err) {
    console.warn('Backend roadmaps list error:', err)
  }

  // 3. Fallback to single active roadmap doc
  const current = await getActiveRoadmap(uid)
  return current ? [current] : []
}

export const switchActiveRoadmap = async (roadmapId, userId) => {
  const uid = userId || getEffectiveUser()?.uid || localStorage.getItem('levelup_guest_user_id')
  if (!uid || !roadmapId) return null

  try {
    const API_URL = getApiUrl()
    const token = await getEffectiveIdToken()
    const res = await axios.post(`${API_URL}/api/career/roadmaps/switch/${roadmapId}?uid=${uid}`, {}, {
      headers: token ? { Authorization: `Bearer ${token}` } : {}
    })
    if (res.data?.active_roadmap) {
      return res.data.active_roadmap
    }
  } catch (err) {
    console.warn('Backend switch roadmap error, falling back to local Firestore:', err)
  }

  // Local fallback: update Firestore doc
  try {
    const docRef = doc(db, 'users', uid, 'roadmaps', roadmapId)
    const snap = await getDoc(docRef)
    if (snap.exists()) {
      const data = { id: snap.id, ...snap.data(), is_active: true, updatedAt: nowIso() }
      await setDoc(doc(db, 'users', uid, 'active_roadmap', 'current'), data, { merge: true })
      return data
    }
  } catch (err) {
    console.error('Local switch roadmap error:', err)
  }

  return null
}

export const deleteRoadmap = async (roadmapId, userId) => {
  const uid = userId || getEffectiveUser()?.uid || localStorage.getItem('levelup_guest_user_id')
  if (!uid || !roadmapId) return false

  try {
    const API_URL = getApiUrl()
    const token = await getEffectiveIdToken()
    await axios.delete(`${API_URL}/api/career/roadmaps/${roadmapId}?uid=${uid}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {}
    })
    return true
  } catch (err) {
    console.warn('Backend delete roadmap error, attempting local Firestore delete:', err)
    try {
      await deleteDoc(doc(db, 'users', uid, 'roadmaps', roadmapId))
      return true
    } catch (e) {
      console.error('Failed to delete roadmap:', e)
      return false
    }
  }
}

export const updateActiveRoadmap = async (data, userId) => {
  const uid = userId || getEffectiveUser()?.uid || localStorage.getItem('levelup_guest_user_id')
  if (!uid) return false

  try {
    const ref = doc(db, 'users', uid, 'active_roadmap', 'current')
    await setDoc(ref, {
      ...data,
      updatedAt: nowIso(),
    }, { merge: true })
    return true
  } catch (err) {
    console.error('Error updating active roadmap:', err)
    return false
  }
}

// ── Goals CRUD ─────────────────────────────────────────────────────────────

const normalizeGoalDoc = (d) => ({
  ...d,
  title: d.title || '',
  targetRole: d.targetRole || d.target_role || '',
  status: d.status || 'ACTIVE',
  deadline: d.deadline || d.target_date || '',
  notes: d.notes || '',
})

export const listGoals = async () => {
  try {
    const items = await v1Api.listGoals()
    return (items || []).map(normalizeGoalDoc)
  } catch (err) {
    console.warn('Error listing goals:', err)
    return []
  }
}

export const createGoal = async (goal) => {
  const item = await v1Api.createGoal({
    title: (goal.title || '').trim(),
    target_role: (goal.targetRole || goal.target_role || '').trim(),
    target_date: goal.deadline || goal.target_date || null,
  })
  return normalizeGoalDoc(item)
}

export const updateGoal = async (goalId, goal) => {
  const item = await v1Api.updateGoal(goalId, {
    title: (goal.title || '').trim(),
    target_role: (goal.targetRole || goal.target_role || '').trim(),
    status: goal.status || 'ACTIVE',
    target_date: goal.deadline || goal.target_date || null,
  })
  return normalizeGoalDoc(item)
}

export const deleteGoal = async (goalId) => {
  await v1Api.deleteGoal(goalId)
  return true
}

// ── Chat History ───────────────────────────────────────────────────────────

export const loadChatHistory = async (userId) => {
  const uid = ensureUserId(userId)
  if (isAuthBypassed || !auth.currentUser) {
    try {
      const raw = localStorage.getItem(`levelup_chat_history_${uid}`)
      return raw ? JSON.parse(raw) : []
    } catch {
      return []
    }
  }
  try {
    const ref = doc(db, 'users', uid, 'chat_history', 'messages')
    const snap = await getDoc(ref)
    if (snap.exists()) {
      const data = snap.data()
      return Array.isArray(data.messages) ? data.messages : []
    }
  } catch {
    // Fallback quietly when offline or unauthenticated
  }
  return []
}

export const saveChatHistory = async (messages, userId) => {
  const uid = ensureUserId(userId)
  const trimmed = (messages || []).slice(-50).map(m => ({
    id: m.id,
    role: m.role,
    content: m.content || '',
    suggestedFollowUps: m.suggestedFollowUps || [],
    pendingActions: [],
    actionsExecuted: m.actionsExecuted || [],
  }))
  if (isAuthBypassed || !auth.currentUser) {
    try {
      localStorage.setItem(`levelup_chat_history_${uid}`, JSON.stringify(trimmed))
      return true
    } catch {
      return false
    }
  }
  try {
    const ref = doc(db, 'users', uid, 'chat_history', 'messages')
    await setDoc(ref, { messages: trimmed, updatedAt: nowIso() })
    return true
  } catch {
    return false
  }
}
