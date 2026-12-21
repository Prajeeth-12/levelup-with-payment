import React, { lazy, Suspense, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Plus, X, Layers3, Target, Trash2, Zap, CheckCircle2, Network } from 'lucide-react'
import { AppShell } from '../components/layout/AppShell'
import { PageHeader } from '../components/ui/PageHeader'
import { SkillCard } from '../components/learning/SkillCard'
import ConfirmModal from '../components/ConfirmModal'
import { useSkills } from '../contexts/SkillContext'
import { useGoals } from '../contexts/GoalContext'
import { AnimatePresence } from 'framer-motion'

const KnowledgeGraphPanel = lazy(() => import('../components/vault/KnowledgeGraphPanel'))

const emptyCategory = { name: '', description: '' }
const emptySkill = {
  name: '', categoryId: '', description: '',
  priority: 'MEDIUM', progress: 0, status: 'NOT_STARTED',
  notes: '', subskills: [],
}

// ─── Slide-Over Panel ──────────────────────────────────────────────────────────
const SlideOver = ({ title, isOpen, onClose, onSubmit, children, actions }) => {
  if (!isOpen) return null
  return (
    <>
      <div className="slideover-backdrop" onClick={onClose} />
      <div className="slideover-panel" role="dialog" aria-modal="true" aria-labelledby="skills-slideover-title">
        <div className="flex items-center justify-between px-6 py-4 border-b border-border shrink-0">
          <h2 id="skills-slideover-title" className="text-base font-bold text-foreground">{title}</h2>
          <button onClick={onClose} className="btn-icon" aria-label="Close panel"><X className="w-4 h-4" /></button>
        </div>
        <div className="flex-1 overflow-y-auto px-6 py-5 space-y-5">
          {children}
        </div>
        <div className="px-6 py-4 border-t border-border flex gap-3 shrink-0">
          <button onClick={onClose} className="btn-outline flex-1">Cancel</button>
          {actions}
        </div>
      </div>
    </>
  )
}

// ─── Skills Page ─────────────────────────────────────────────────────────────
const Skills = () => {
  const navigate = useNavigate()
  const { categories, skills, loading, createCategory, updateCategory, deleteCategory, createSkill, updateSkill, deleteSkill } = useSkills()
  const { goals = [], addGoal, editGoal, removeGoal } = useGoals()
  const [goalTitle, setGoalTitle] = useState('')
  const [showGoalInput, setShowGoalInput] = useState(false)
  const [viewMode, setViewMode] = useState('cards')
  
  const [showCategoryForm, setShowCategoryForm] = useState(false)
  const [showSkillForm, setShowSkillForm]       = useState(false)
  
  const [categoryForm, setCategoryForm]         = useState(emptyCategory)
  const [skillForm, setSkillForm]               = useState(emptySkill)
  
  const [editingCategoryId, setEditingCategoryId] = useState(null)
  const [editingSkillId, setEditingSkillId]       = useState(null)
  const [subskillText, setSubskillText]           = useState('')
  const [confirmDelete, setConfirmDelete]         = useState(null)

  const skillsByCategory = useMemo(() => {
    return categories.map((cat) => ({
      ...cat,
      items: skills.filter((s) => s.categoryId === cat.id),
    }))
  }, [categories, skills])

  // ── Category Handlers ──
  const handleEditCategory = (cat) => {
    setEditingCategoryId(cat.id)
    setCategoryForm({ name: cat.name || '', description: cat.description || '' })
    setShowCategoryForm(true)
  }

  const handleSaveCategory = async () => {
    if (!categoryForm.name.trim()) return
    if (editingCategoryId) await updateCategory(editingCategoryId, categoryForm)
    else await createCategory(categoryForm)
    setShowCategoryForm(false)
  }

  const handleDeleteCategory = async () => {
    if (!editingCategoryId) return
    await deleteCategory(editingCategoryId)
    setConfirmDelete(null)
    setShowCategoryForm(false)
  }

  // ── Skill Handlers ──
  const handleEditSkill = (skill) => {
    setEditingSkillId(skill.id)
    setSkillForm({
      name: skill.name || '', categoryId: skill.categoryId || '',
      description: skill.description || '', priority: skill.priority || 'MEDIUM',
      progress: skill.progress || 0, status: skill.status || 'NOT_STARTED',
      notes: skill.notes || '', subskills: skill.subskills || [],
    })
    setSubskillText((skill.subskills || []).map(i => i.title || i).join('\n'))
    setShowSkillForm(true)
  }

  const handleSaveSkill = async () => {
    if (!skillForm.name.trim() || !skillForm.categoryId) return
    const payload = {
      ...skillForm,
      subskills: subskillText ? subskillText.split('\n').map(i => i.trim()).filter(Boolean) : skillForm.subskills || [],
    }
    if (editingSkillId) await updateSkill(editingSkillId, payload)
    else await createSkill(payload)
    setShowSkillForm(false)
  }

  const handleDeleteSkill = async () => {
    if (!editingSkillId) return
    await deleteSkill(editingSkillId)
    setConfirmDelete(null)
    setShowSkillForm(false)
  }

  return (
    <AppShell>
      <div className="page-container animate-fade-slide-in">
        <PageHeader 
          title="Skills & Career Goals" 
          subtitle="Set your target goals, group skills by category, and track your mastery." 
          actions={
            <>
              <div className="inline-flex p-1 rounded-2xl bg-secondary border border-border gap-1">
                <button
                  type="button"
                  onClick={() => setViewMode('cards')}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
                    viewMode === 'cards' ? 'bg-card text-foreground shadow-2xs' : 'text-muted-foreground'
                  }`}
                >
                  <Layers3 className="w-3.5 h-3.5" /> Cards
                </button>
                <button
                  type="button"
                  onClick={() => setViewMode('graph')}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
                    viewMode === 'graph' ? 'bg-card text-foreground shadow-2xs' : 'text-muted-foreground'
                  }`}
                >
                  <Network className="w-3.5 h-3.5 text-orange-500" /> Graph & Vault
                </button>
              </div>
              <button 
                onClick={() => setShowGoalInput((v) => !v)}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-2xl text-xs font-semibold bg-secondary hover:bg-secondary/80 text-foreground border border-border transition-all"
              >
                <Target className="w-3.5 h-3.5 text-orange-500" /> {showGoalInput ? 'Close Goal' : '+ Goal'}
              </button>
              <button 
                onClick={() => { setEditingCategoryId(null); setCategoryForm(emptyCategory); setShowCategoryForm(true) }}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-2xl text-xs font-semibold bg-secondary hover:bg-secondary/80 text-foreground border border-border transition-all"
              >
                + New Category
              </button>
              <button 
                onClick={() => { setEditingSkillId(null); setSkillForm(emptySkill); setSubskillText(''); setShowSkillForm(true) }}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-2xl text-xs font-bold bg-orange-600 hover:bg-orange-700 text-white transition-all shadow-xs"
              >
                <Plus className="w-4 h-4" /> Add Skill
              </button>
            </>
          }
        />

      {/* Compact Career Goals Strip (merged from /goals) */}
      {(goals.length > 0 || showGoalInput) && (
        <div className="card-surface p-4 mb-6 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
              <Target className="w-3.5 h-3.5 text-orange-500" /> Active Career Goals
            </span>
          </div>
          {showGoalInput && (
            <form
              onSubmit={async (e) => {
                e.preventDefault()
                if (!goalTitle.trim()) return
                await addGoal({ title: goalTitle.trim(), targetRole: goalTitle.trim() })
                setGoalTitle('')
                setShowGoalInput(false)
              }}
              className="flex gap-2"
            >
              <input
                value={goalTitle}
                onChange={(e) => setGoalTitle(e.target.value)}
                placeholder="e.g. Backend Python Engineer"
                className="input-base flex-1 py-1.5 text-xs"
              />
              <button type="submit" className="px-3 py-1.5 rounded-xl bg-orange-600 text-white text-xs font-bold">
                Save
              </button>
            </form>
          )}
          <div className="flex flex-wrap gap-2">
            {goals.map((g) => (
              <div key={g.id} className="inline-flex items-center gap-2 px-3 py-1.5 rounded-2xl bg-secondary/70 border border-border text-xs">
                <button
                  type="button"
                  onClick={() => editGoal(g.id, { ...g, status: g.status === 'COMPLETED' ? 'ACTIVE' : 'COMPLETED' })}
                  className={g.status === 'COMPLETED' ? 'text-emerald-600' : 'text-muted-foreground'}
                  title="Toggle goal completion"
                >
                  <CheckCircle2 className="w-3.5 h-3.5" />
                </button>
                <span className={g.status === 'COMPLETED' ? 'line-through text-muted-foreground' : 'font-semibold text-foreground'}>
                  {g.title}
                </span>
                <button
                  type="button"
                  onClick={() => navigate(`/planner?role=${encodeURIComponent(g.targetRole || g.title)}`)}
                  className="text-orange-600 dark:text-orange-400 font-bold hover:underline"
                >
                  Map Gap →
                </button>
                <button
                  type="button"
                  onClick={() => removeGoal(g.id)}
                  className="text-muted-foreground hover:text-destructive"
                  title="Remove goal"
                >
                  <X className="w-3 h-3" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
      
      {viewMode === 'graph' ? (
        <Suspense fallback={<div className="py-16 text-center text-xs text-muted-foreground">Loading Knowledge Graph...</div>}>
          <KnowledgeGraphPanel onOpenSkill={(skillId) => navigate(`/skills/${skillId}`)} />
        </Suspense>
      ) : loading ? (
        <div className="flex items-center justify-center py-16">
          <div className="animate-spin rounded-full h-8 w-8 border-2 border-border border-t-orange-600" />
        </div>
      ) : categories.length === 0 ? (
        <div className="empty-state py-16">
          <div className="empty-state-icon bg-secondary text-foreground">
            <Zap className="w-6 h-6 text-orange-500" />
          </div>
          <h3 className="text-lg font-bold text-foreground mt-4">Start your learning map</h3>
          <p className="text-sm text-muted-foreground mt-2 max-w-sm mb-6">
            Create categories like "Frontend", "Backend", or "System Design" to organize what you want to master.
          </p>
          <button onClick={() => setShowCategoryForm(true)} className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-2xl text-xs font-bold bg-orange-600 hover:bg-orange-700 text-white transition-all">
            Create First Category
          </button>
        </div>
      ) : (
        <div className="space-y-12">
          {skillsByCategory.map(cat => (
            <div key={cat.id}>
              {/* Category Header */}
              <div className="flex items-center justify-between mb-5 group">
                <div>
                  <h2 className="text-xl font-bold text-foreground flex items-center gap-2">
                    {cat.name}
                    <span className="text-xs font-semibold bg-secondary border border-border text-foreground px-2.5 py-0.5 rounded-full">
                      {cat.items.length}
                    </span>
                  </h2>
                  {cat.description && <p className="text-sm text-muted-foreground mt-1">{cat.description}</p>}
                </div>
                <button 
                  onClick={() => handleEditCategory(cat)}
                  className="btn-ghost text-xs opacity-0 group-hover:opacity-100 transition-opacity"
                >
                  Edit Category
                </button>
              </div>

              {/* Grid of skills */}
              {cat.items.length === 0 ? (
                <div className="rounded-xl border-2 border-dashed border-border p-8 text-center bg-secondary/40">
                  <p className="text-sm text-muted-foreground">No skills in this category yet.</p>
                  <button 
                    onClick={() => { setEditingSkillId(null); setSkillForm({ ...emptySkill, categoryId: cat.id }); setSubskillText(''); setShowSkillForm(true) }}
                    className="mt-3 text-sm font-semibold text-black hover:text-foreground/90"
                  >
                    + Add a skill
                  </button>
                </div>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                  {cat.items.map(skill => (
                    <SkillCard key={skill.id} skill={skill} onEdit={handleEditSkill} />
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* ── Forms ── */}
      <AnimatePresence>
        {/* Category Form */}
        <SlideOver
          key="category-slideover"
          isOpen={showCategoryForm}
          onClose={() => setShowCategoryForm(false)}
          title={editingCategoryId ? 'Edit Category' : 'New Category'}
          actions={
            <>
              {editingCategoryId && (
                <button onClick={() => setConfirmDelete('category')} className="btn-icon w-auto px-3 text-red-500 hover:bg-red-50" title="Delete">
                  <Trash2 className="w-4 h-4" />
                </button>
              )}
              <button onClick={handleSaveCategory} disabled={!categoryForm.name.trim()} className="btn-primary flex-[2]">
                {editingCategoryId ? 'Save Changes' : 'Create Category'}
              </button>
            </>
          }
        >
          <div>
            <label className="label-base">Category Name</label>
            <input autoFocus className="input-base" value={categoryForm.name} onChange={e => setCategoryForm({...categoryForm, name: e.target.value})} placeholder="e.g. Frontend Development" />
          </div>
          <div>
            <label className="label-base">Description (Optional)</label>
            <textarea className="input-base resize-none" rows={3} value={categoryForm.description} onChange={e => setCategoryForm({...categoryForm, description: e.target.value})} placeholder="What kind of skills live here?" />
          </div>
        </SlideOver>

        {/* Skill Form */}
        <SlideOver
          key="skill-slideover"
          isOpen={showSkillForm}
          onClose={() => setShowSkillForm(false)}
          title={editingSkillId ? 'Edit Skill' : 'New Skill'}
          actions={
            <>
              {editingSkillId && (
                <button onClick={() => setConfirmDelete('skill')} className="btn-icon w-auto px-3 text-red-500 hover:bg-red-50">
                  <Trash2 className="w-4 h-4" />
                </button>
              )}
              <button onClick={handleSaveSkill} disabled={!skillForm.name.trim() || !skillForm.categoryId} className="btn-primary flex-[2]">
                {editingSkillId ? 'Save Skill' : 'Add Skill'}
              </button>
            </>
          }
        >
          <div>
            <label className="label-base">Skill Name</label>
            <input autoFocus className="input-base" value={skillForm.name} onChange={e => setSkillForm({...skillForm, name: e.target.value})} placeholder="e.g. React.js" />
          </div>
          
          <div>
            <label className="label-base">Category</label>
            <select className="input-base" value={skillForm.categoryId} onChange={e => setSkillForm({...skillForm, categoryId: e.target.value})}>
              <option value="">Select a category</option>
              {categories.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </div>

          <div>
            <label className="label-base">Description</label>
            <textarea className="input-base resize-none" rows={2} value={skillForm.description} onChange={e => setSkillForm({...skillForm, description: e.target.value})} />
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label-base">Status</label>
              <select className="input-base" value={skillForm.status} onChange={e => setSkillForm({...skillForm, status: e.target.value})}>
                <option value="NOT_STARTED">Not Started</option>
                <option value="IN_PROGRESS">In Progress</option>
                <option value="COMPLETED">Completed</option>
              </select>
            </div>
            <div>
              <label className="label-base">Priority</label>
              <select className="input-base" value={skillForm.priority} onChange={e => setSkillForm({...skillForm, priority: e.target.value})}>
                <option value="HIGH">High</option>
                <option value="MEDIUM">Medium</option>
                <option value="LOW">Low</option>
              </select>
            </div>
          </div>

          <div>
            <div className="flex justify-between mb-1.5">
              <label className="label-base mb-0">Progress</label>
              <span className="text-xs font-bold text-black">{skillForm.progress}%</span>
            </div>
            <input type="range" min="0" max="100" value={skillForm.progress} onChange={e => setSkillForm({...skillForm, progress: Number(e.target.value)})} className="w-full accent-indigo-600" />
          </div>

          <div>
            <label className="label-base">Key Topics / Modules</label>
            <textarea className="input-base resize-none" rows={3} value={subskillText} onChange={e => setSubskillText(e.target.value)} placeholder="Hooks&#10;Context API&#10;Redux" />
            <p className="text-[10px] text-muted-foreground mt-1">One item per line</p>
          </div>
        </SlideOver>
      </AnimatePresence>

      <ConfirmModal
        isOpen={Boolean(confirmDelete)}
        title={confirmDelete === 'category' ? 'Delete category?' : 'Delete skill?'}
        message={
          confirmDelete === 'category'
            ? 'This removes the category. Skills inside may become uncategorized.'
            : 'This removes the skill and its progress from your learning map.'
        }
        confirmText="Delete"
        cancelText="Cancel"
        type="danger"
        onConfirm={confirmDelete === 'category' ? handleDeleteCategory : handleDeleteSkill}
        onCancel={() => setConfirmDelete(null)}
      />

      </div>
    </AppShell>
  )
}

export default Skills
