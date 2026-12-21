import React, { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Layers3, ListTodo, BarChart3, Zap, TrendingUp,
  CheckCircle2, ArrowRight, Plus, Calendar,
  Flame, Target, AlertCircle, ChevronRight, Compass, Sparkles,
} from 'lucide-react'
import { AppShell } from '../components/layout/AppShell'
import { useSkills } from '../contexts/SkillContext'
import { useTasks } from '../contexts/TaskContext'
import { PageHeader } from '../components/ui/PageHeader'
import { getEffectiveUser } from '../firebase'
import { useRoadmap } from '../contexts/RoadmapContext'
import CareerMatchCard from '../components/CareerMatchCard'
import RoadmapView from '../components/RoadmapView'
import RoadmapLibrarySwitcher from '../components/RoadmapLibrarySwitcher'
import { Loader2 } from 'lucide-react'

// ─── Helpers ─────────────────────────────────────────────────────────────────
const STATUS_CONFIG = {
  NOT_STARTED: { label: 'Not Started', cls: 'badge-not-started' },
  IN_PROGRESS:  { label: 'In Progress', cls: 'badge-in-progress' },
  COMPLETED:    { label: 'Completed',   cls: 'badge-completed' },
}

const PRIORITY_CONFIG = {
  HIGH:   { label: 'High',   cls: 'priority-high'   },
  MEDIUM: { label: 'Medium', cls: 'priority-medium' },
  LOW:    { label: 'Low',    cls: 'priority-low'    },
}

const formatRelativeDate = (iso) => {
  if (!iso) return null
  const d = new Date(iso)
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  d.setHours(0, 0, 0, 0)
  const diff = Math.floor((d - today) / 86400000)
  if (diff < -1) return { label: `${Math.abs(diff)} days overdue`, cls: 'text-gray-900' }
  if (diff === -1) return { label: 'Yesterday', cls: 'text-gray-900' }
  if (diff === 0)  return { label: 'Today',     cls: 'text-gray-900' }
  if (diff === 1)  return { label: 'Tomorrow',  cls: 'text-gray-900' }
  return { label: `In ${diff} days`, cls: 'text-gray-500' }
}

// ─── Stat Card ────────────────────────────────────────────────────────────────
const StatCard = ({ icon: Icon, label, value, sub, onClick }) => {
  return (
    <button
      onClick={onClick}
      className="stat-card text-left group w-full"
    >
      <div className="w-10 h-10 rounded-[16px] flex items-center justify-center mb-4 bg-gray-50 border border-gray-200 transition-transform group-hover:scale-[1.03] duration-200">
        <Icon className="w-5 h-5 text-black" />
      </div>
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
      {sub && <div className="text-xs text-gray-500 mt-1.5">{sub}</div>}
    </button>
  )
}

// ─── Quick Task Row ───────────────────────────────────────────────────────────
const QuickTaskRow = ({ task, onToggle }) => {
  const isDone = task.status === 'COMPLETED'
  const pCfg   = PRIORITY_CONFIG[task.priority] || PRIORITY_CONFIG.MEDIUM
  const date   = formatRelativeDate(task.deadline)

  return (
    <div className={`task-row group ${isDone ? 'completed' : ''}`}>
      {/* Checkbox */}
      <button
        onClick={() => onToggle(task)}
        className={`check-box shrink-0 mt-0.5 ${isDone ? 'checked' : ''}`}
        role="checkbox"
        aria-checked={isDone}
        aria-label={isDone ? 'Mark task incomplete' : 'Mark task complete'}
      >
        {isDone && <CheckCircle2 className="w-3 h-3 text-white" />}
      </button>

      {/* Content */}
      <div className="flex-1 min-w-0">
        <p className={`text-sm font-medium truncate tracking-[-0.01em] ${isDone ? 'line-through text-gray-400' : 'text-black'}`}>
          {task.title}
        </p>
        {date && (
          <p className={`text-xs mt-0.5 ${date.cls}`}>{date.label}</p>
        )}
      </div>

      <div className="shrink-0 mt-0.5">
        <span className={pCfg.cls} title={pCfg.label}>{pCfg.label}</span>
      </div>
    </div>
  )
}

// ─── Skill Progress Card ──────────────────────────────────────────────────────
const SkillProgressCard = ({ skill, onClick }) => {
  const pct = Math.round(skill.progress || 0)
  const sCfg = STATUS_CONFIG[skill.status] || STATUS_CONFIG.NOT_STARTED

  return (
    <button
      onClick={onClick}
      className="skill-card text-left"
    >
      <div className="flex items-center justify-between mb-3">
        <p className="text-sm font-medium text-black truncate pr-2 tracking-[-0.01em]">{skill.name || skill.title}</p>
        <span className={sCfg.cls} style={{ fontSize: 10, whiteSpace: 'nowrap' }}>{sCfg.label}</span>
      </div>
      <div className="progress-track">
        <div className="progress-fill" style={{ width: `${pct}%` }} />
      </div>
      <p className="text-xs text-gray-500 mt-1.5">{pct}% complete</p>
    </button>
  )
}

// ─── Dashboard ────────────────────────────────────────────────────────────────
const Dashboard = () => {
  const navigate     = useNavigate()
  const currentUser  = getEffectiveUser()
  const { skills = [], loading: skillsLoading } = useSkills()
  const { tasks = [], updateTask, createTask, loading: tasksLoading } = useTasks()
  const {
    roadmaps = [],
    roadmap,
    activeRoadmapId,
    loading: roadmapLoading,
    refreshRoadmap,
    switchRoadmap,
    deleteRoadmap
  } = useRoadmap()

  const [newTaskTitle, setNewTaskTitle] = useState('')
  const [addingTask, setAddingTask]     = useState(false)

  const userName = currentUser?.displayName
    || currentUser?.email?.split('@')[0]
    || 'there'

  const greeting = (() => {
    const h = new Date().getHours()
    if (h < 12) return 'Good morning'
    if (h < 18) return 'Good afternoon'
    return 'Good evening'
  })()

  // ── Metrics ──────────────────────────────────────────────────────────────
  const metrics = useMemo(() => {
    const completedSkills   = skills.filter(s => s.status === 'COMPLETED').length
    const inProgressSkills  = skills.filter(s => s.status === 'IN_PROGRESS').length
    const completedTasks    = tasks.filter(t => t.status === 'COMPLETED').length
    const todayTasks = tasks.filter(t => {
      if (!t.deadline) return false
      const d = new Date(t.deadline); d.setHours(0,0,0,0)
      const today = new Date(); today.setHours(0,0,0,0)
      return d.getTime() === today.getTime()
    })
    const overallProgress = skills.length
      ? Math.round(skills.reduce((sum, s) => sum + (s.progress || 0), 0) / skills.length)
      : 0

    const priorityRank = { HIGH: 0, MEDIUM: 1, LOW: 2 }
    const focusTasks = tasks
      .filter((t) => t.status !== 'COMPLETED')
      .slice()
      .sort((a, b) => {
        const activeA = a.status === 'IN_PROGRESS' ? 0 : 1
        const activeB = b.status === 'IN_PROGRESS' ? 0 : 1
        if (activeA !== activeB) return activeA - activeB
        const pDiff = (priorityRank[a.priority] ?? 2) - (priorityRank[b.priority] ?? 2)
        if (pDiff !== 0) return pDiff
        return (a.deadline || '9999-12-31').localeCompare(b.deadline || '9999-12-31')
      })
      .slice(0, 2)

    return { completedSkills, inProgressSkills, completedTasks, overallProgress, todayTasks, focusTasks }
  }, [skills, tasks])

  // ── Today / Upcoming Tasks ───────────────────────────────────────────────
  const todayStr   = new Date().toISOString().slice(0, 10)
  const todayTasks = tasks
    .filter(t => t.status !== 'COMPLETED' && (t.deadline?.slice(0,10) === todayStr || !t.deadline))
    .slice(0, 6)
  const overdueTasks = tasks.filter(t => {
    if (!t.deadline || t.status === 'COMPLETED') return false
    const d = new Date(t.deadline); d.setHours(0,0,0,0)
    const today = new Date(); today.setHours(0,0,0,0)
    return d < today
  })

  // ── Active Skills (sorted by progress desc) ──────────────────────────────
  const handleToggleTask = async (task) => {
    const next = task.status === 'COMPLETED' ? 'IN_PROGRESS' : 'COMPLETED'
    await updateTask(task.id, { ...task, status: next })
  }

  const handleQuickAdd = async (e) => {
    e.preventDefault()
    if (!newTaskTitle.trim()) return
    setAddingTask(true)
    try {
      await createTask({ title: newTaskTitle.trim(), priority: 'MEDIUM', status: 'NOT_STARTED' })
      setNewTaskTitle('')
    } finally {
      setAddingTask(false)
    }
  }

  const loading = skillsLoading || tasksLoading

  return (
    <AppShell>
      <div className="page-container animate-fade-slide-in space-y-8">
        {/* ── Clean Daily Command Header ─────────────────────────────── */}
        <section className="flex flex-col md:flex-row md:items-end justify-between gap-4 pt-2 sm:pt-4">
          <div className="space-y-2">
            <div className="layrs-hero-eyebrow">
              <span className="w-2 h-2 rounded-full bg-orange-500 animate-pulse" />
              <span>{greeting.toUpperCase()}, {userName.toUpperCase()}</span>
            </div>
            <h1 className="layrs-hero-title">
              Your self-study <em>command center</em>.
            </h1>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            <button
              type="button"
              onClick={() => navigate('/planner')}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-2xl text-xs font-bold bg-orange-600 hover:bg-orange-700 text-white transition-all shadow-xs"
            >
              <Zap className="w-4 h-4" />
              <span>Run Gap Analysis</span>
            </button>
            <button
              type="button"
              onClick={() => navigate('/tasks')}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-2xl text-xs font-bold bg-secondary hover:bg-secondary/80 text-foreground border border-border transition-all"
            >
              <ListTodo className="w-4 h-4" />
              <span>Open Kanban</span>
            </button>
          </div>
        </section>

        {/* ── Layrs Cycle Stats Bar (.pk-cycle) ─────────────────────────── */}
        <div className="pk-cycle">
          <div className="pk-stat pr-4 sm:pr-6 sm:border-r border-border">
            <div className="flex items-center gap-2">
              <span className="pk-stat-label">YOUR CAREER ROADMAP</span>
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-orange-500/10 text-orange-600 dark:text-orange-400">
                ACTIVE
              </span>
            </div>
            <h3 className="text-sm sm:text-base font-bold text-foreground font-serif italic mt-0.5">
              {roadmap?.title || 'Full Stack & AI Engineer'}
            </h3>
          </div>

          <div className="pk-stat">
            <span className="pk-stat-label">IN PROGRESS</span>
            <div className="pk-stat-val">
              <span>{metrics.inProgressSkills}</span>
              <span className="pk-stat-unit">skills</span>
            </div>
          </div>

          <div className="pk-stat">
            <span className="pk-stat-label">TODAY'S TASKS</span>
            <div className="pk-stat-val">
              <span>{metrics.todayTasks.length}</span>
              <span className="pk-stat-unit">active</span>
            </div>
          </div>

          <div className="pk-stat">
            <span className="pk-stat-label">MASTERED</span>
            <div className="pk-stat-val text-emerald-600 dark:text-emerald-400">
              <span>{metrics.completedSkills}</span>
              <span className="pk-stat-unit">skills</span>
            </div>
          </div>

          <div className="pk-stat">
            <span className="pk-stat-label">READINESS</span>
            <div className="pk-stat-val text-orange-600 dark:text-orange-400">
              <span>{metrics.overallProgress}%</span>
              <span className="pk-stat-unit">score</span>
            </div>
          </div>
        </div>

        {/* ── Main Grid ──────────────────────────────────────────────────── */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Left / Center Column: Roadmap & Career */}
          <div className="lg:col-span-2 space-y-6">
            {roadmapLoading ? (
              <div className="flex items-center justify-center py-20 bg-white dark:bg-card rounded-2xl border border-gray-200 dark:border-border">
                <Loader2 className="w-8 h-8 animate-spin text-gray-400" />
              </div>
            ) : roadmap || (roadmaps && roadmaps.length > 0) ? (
              <div className="space-y-6 animate-fade-slide-in">
                {/* Multi-Roadmap Library Switcher */}
                <RoadmapLibrarySwitcher
                  roadmaps={roadmaps}
                  activeRoadmapId={activeRoadmapId}
                  onSwitchRoadmap={switchRoadmap}
                  onDeleteRoadmap={deleteRoadmap}
                  loading={roadmapLoading}
                />

                {roadmap?.career_decision && (
                  <CareerMatchCard 
                    careerDecision={roadmap.career_decision} 
                  />
                )}

                {roadmap && (
                  <RoadmapView 
                    roadmap={roadmap} 
                    onRefresh={refreshRoadmap}
                  />
                )}
              </div>
            ) : (
              <div className="empty-state py-16 card-surface">
                <div className="empty-state-icon">
                  <Target className="w-8 h-8 text-gray-400" />
                </div>
                <h3 className="text-lg font-bold text-gray-900 mt-4">No active roadmap</h3>
                <p className="text-sm text-gray-500 mt-2 max-w-sm mb-6">
                  Ready to level up? Run a skill gap analysis or AI path recommender to build your personalized career roadmap.
                </p>
                <div className="flex items-center justify-center gap-3">
                  <button 
                    onClick={() => navigate('/planner?tab=path')}
                    className="btn-primary"
                  >
                    <Sparkles className="w-4 h-4" /> AI Study Path
                  </button>
                  <button 
                    onClick={() => navigate('/planner')}
                    className="btn-secondary"
                  >
                    <Zap className="w-4 h-4" /> Skill Gap Analyzer
                  </button>
                </div>
              </div>
            )}
          </div>

          <div className="space-y-6">
            {/* Tonight's 90m Focus (Anti-Burnout Pick 1-2) */}
            <div className="card-surface p-5 border-orange-500/25 bg-gradient-to-br from-card to-orange-500/5">
              <div className="flex items-center justify-between gap-2 mb-3">
                <div>
                  <span className="text-[10px] font-bold uppercase tracking-[0.18em] text-orange-600 dark:text-orange-400">
                    ANTI-BURNOUT SPRINT
                  </span>
                  <h2 className="text-sm font-bold text-foreground flex items-center gap-1.5 mt-0.5">
                    <Flame className="w-4 h-4 text-orange-500" />
                    Tonight&apos;s 90m Focus
                  </h2>
                </div>
                <button
                  type="button"
                  onClick={() => navigate('/tasks')}
                  className="text-[11px] font-semibold text-muted-foreground hover:text-foreground"
                >
                  Kanban →
                </button>
              </div>
              {metrics.focusTasks.length === 0 ? (
                <p className="text-xs text-muted-foreground leading-relaxed">
                  Queue 1–2 concrete tasks to get an automatic 90-minute focus pick here.
                </p>
              ) : (
                <div className="space-y-2">
                  {metrics.focusTasks.map((task, idx) => (
                    <div
                      key={task.id}
                      className="flex items-start gap-2.5 p-2.5 rounded-2xl bg-card border border-border hover:border-orange-500/40 transition-colors"
                    >
                      <button
                        type="button"
                        onClick={() => handleToggleTask(task)}
                        className="mt-0.5 w-4 h-4 rounded-full border-2 border-orange-500 flex items-center justify-center shrink-0 hover:bg-orange-500/10"
                        title="Mark task done"
                      />
                      <div className="min-w-0 flex-1">
                        <div className="text-xs font-bold text-foreground truncate">
                          {idx + 1}. {task.title}
                        </div>
                        <div className="text-[10px] text-muted-foreground mt-0.5 flex items-center gap-2">
                          <span className="font-semibold text-orange-600 dark:text-orange-400">{task.priority}</span>
                          <span>•</span>
                          <span>{task.status === 'IN_PROGRESS' ? 'In Progress' : 'Up Next'}</span>
                          {task.estimated_minutes ? <span>• {task.estimated_minutes}m</span> : null}
                          {task.deadline && <span>• Due {task.deadline.slice(0, 10)}</span>}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Today's Tasks */}
            <div className="card-surface p-5">
              <div className="section-header">
                <div>
                  <h2 className="section-title flex items-center gap-2">
                    <Calendar className="text-black" style={{width:18,height:18}} />
                    Today's Tasks
                  </h2>
                  <p className="section-subtitle">{new Date().toLocaleDateString('en-US', { weekday:'long', month:'long', day:'numeric' })}</p>
                </div>
                <button
                  onClick={() => navigate('/tasks')}
                  className="btn-ghost text-xs gap-1"
                >
                  View all <ChevronRight className="w-3 h-3" />
                </button>
              </div>

              {/* Quick add */}
              <form onSubmit={handleQuickAdd} className="flex gap-2 mb-4">
                <input
                  value={newTaskTitle}
                  onChange={e => setNewTaskTitle(e.target.value)}
                  placeholder="Quick add a task..."
                  className="input-base flex-1 py-2 text-sm"
                />
                <button type="submit" disabled={addingTask || !newTaskTitle.trim()} className="btn-primary py-2 px-3">
                  <Plus className="w-4 h-4" />
                </button>
              </form>

              {/* Task list */}
              {loading ? (
                <div className="space-y-2">
                  {[...Array(3)].map((_, i) => <div key={i} className="skeleton h-14" />)}
                </div>
              ) : todayTasks.length === 0 ? (
                <div className="empty-state py-10">
                  <div className="empty-state-icon">
                    <CheckCircle2 className="w-7 h-7 text-black" />
                  </div>
                  <p className="text-sm font-medium text-black">All clear!</p>
                  <p className="text-xs text-gray-500 mt-1">No tasks for today. Add one above.</p>
                </div>
              ) : (
                <div className="space-y-2">
                  {todayTasks.map(task => (
                    <QuickTaskRow key={task.id} task={task} onToggle={handleToggleTask} />
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </AppShell>
  )
}

export default Dashboard
