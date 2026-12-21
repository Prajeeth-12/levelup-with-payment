import React, { useEffect, useRef, useState } from 'react'
import ForceGraph2D from 'react-force-graph-2d'
import ReactMarkdown from 'react-markdown'
import {
  BookOpen, Download, FileText, FolderUp, Link2, ListTodo,
  Plus, Save, Search, Sparkles, Trash2, X,
} from 'lucide-react'
import { v1Api } from '../../services/v1Api'
import { useToast } from '../../contexts/ToastContext'
import { useTasks } from '../../contexts/TaskContext'

const MODES = [
  { id: 'all', label: 'All Knowledge' },
  { id: 'skills', label: 'Skills & Roadmap' },
  { id: 'vault', label: 'Vault Notes' },
]

export const KnowledgeGraphPanel = ({ onOpenSkill }) => {
  const toast = useToast()
  const { refreshTasks } = useTasks()
  const containerRef = useRef(null)
  const fileInputRef = useRef(null)

  const [mode, setMode] = useState('all')
  const [graphData, setGraphData] = useState({ nodes: [], links: [] })
  const [notes, setNotes] = useState([])
  const [search, setSearch] = useState('')
  const [selectedNode, setSelectedNode] = useState(null)
  const [activeNote, setActiveNote] = useState(null)
  const [editMode, setEditMode] = useState(false)
  const [draftPath, setDraftPath] = useState('')
  const [draftContent, setDraftContent] = useState('')
  const [askQuestion, setAskQuestion] = useState('')
  const [askResult, setAskResult] = useState(null)
  const [quizResult, setQuizResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [dims, setDims] = useState({ width: 700, height: 480 })

  const loadData = async (nextMode = mode) => {
    try {
      const [g, n] = await Promise.all([v1Api.getGraph(nextMode), v1Api.listVaultNotes()])
      setGraphData({
        nodes: (g.nodes || []).map((node) => ({ ...node })),
        links: (g.links || []).map((link) => ({ ...link })),
      })
      setNotes(n || [])
    } catch {
      toast?.error?.('Could not load knowledge graph')
    }
  }

  useEffect(() => {
    loadData(mode)
  }, [mode])

  useEffect(() => {
    const updateDims = () => {
      if (containerRef.current) {
        setDims({ width: Math.max(320, containerRef.current.clientWidth), height: 480 })
      }
    }
    updateDims()
    window.addEventListener('resize', updateDims)
    return () => window.removeEventListener('resize', updateDims)
  }, [])

  const openNoteById = async (noteId) => {
    try {
      const detail = await v1Api.getVaultNote(noteId)
      setActiveNote(detail)
      setDraftPath(detail.file_path)
      setDraftContent(detail.content || '')
      setEditMode(false)
      setQuizResult(null)
    } catch {
      toast?.error?.('Failed to load note')
    }
  }

  const handleNodeClick = async (node) => {
    setSelectedNode(node)
    if (node.type === 'note' && node.entity_id) {
      await openNoteById(node.entity_id)
    } else if (node.type === 'skill' && node.entity_id && onOpenSkill) {
      setActiveNote(null)
    }
  }

  const handleSaveNote = async () => {
    if (!draftPath.trim()) return
    setBusy(true)
    try {
      const saved = await v1Api.saveVaultNote(draftPath.trim(), draftContent)
      toast?.success?.('Note saved to cloud vault')
      await loadData(mode)
      if (saved?.id) await openNoteById(saved.id)
      setEditMode(false)
    } catch (err) {
      toast?.error?.(err?.response?.data?.detail || 'Save failed')
    } finally {
      setBusy(false)
    }
  }

  const handleFolderUpload = async (e) => {
    const files = Array.from(e.target.files || []).filter((f) => f.name.endsWith('.md'))
    if (!files.length) return
    setBusy(true)
    try {
      const payload = await Promise.all(
        files.map(async (f) => ({
          file_path: f.webkitRelativePath || f.name,
          content: await f.text(),
        }))
      )
      const res = await v1Api.syncVaultFiles(payload, false)
      toast?.success?.(`Synced vault: +${res.added} added, ${res.updated} updated, ${res.skipped} unchanged`)
      await loadData(mode)
    } catch (err) {
      toast?.error?.(err?.response?.data?.detail || 'Vault sync failed')
    } finally {
      setBusy(false)
      e.target.value = ''
    }
  }

  const handleExtractTasks = async () => {
    if (!activeNote) return
    try {
      const res = await v1Api.extractNoteTasks(activeNote.id)
      toast?.success?.(`Added ${res.created_count} task(s) to Kanban`)
      if (refreshTasks) await refreshTasks()
    } catch {
      toast?.error?.('Failed to extract tasks')
    }
  }

  const handleQuizFromNote = async () => {
    if (!activeNote) return
    setBusy(true)
    try {
      const res = await v1Api.generateVaultQuiz(activeNote.id)
      setQuizResult(res)
    } catch (err) {
      toast?.error?.(err?.response?.data?.detail || 'Pro subscription required for Vault Quiz')
    } finally {
      setBusy(false)
    }
  }

  const handleAskVault = async (e) => {
    e.preventDefault()
    if (!askQuestion.trim()) return
    setBusy(true)
    try {
      const res = await v1Api.askVault(askQuestion.trim())
      setAskResult(res)
    } catch (err) {
      toast?.error?.(err?.response?.data?.detail || 'Pro subscription required for Vault AI Ask')
    } finally {
      setBusy(false)
    }
  }

  const handleExportZip = async () => {
    try {
      const blob = await v1Api.exportVaultZip()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'levelup-vault.zip'
      a.click()
      URL.revokeObjectURL(url)
    } catch {
      toast?.error?.('Export failed')
    }
  }

  const handleDeleteNote = async () => {
    if (!activeNote) return
    await v1Api.deleteVaultNote(activeNote.id)
    setActiveNote(null)
    setSelectedNode(null)
    toast?.success?.('Note deleted')
    await loadData(mode)
  }

  const filteredNotes = notes.filter((n) =>
    `${n.title} ${n.file_path} ${(n.tags || []).join(' ')}`.toLowerCase().includes(search.toLowerCase())
  )

  return (
    <div className="space-y-5">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 card-surface p-3.5">
        <div className="flex flex-wrap items-center gap-1.5">
          {MODES.map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => setMode(m.id)}
              className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
                mode === m.id ? 'bg-orange-600 text-white' : 'bg-secondary text-muted-foreground hover:text-foreground'
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept=".md"
            webkitdirectory=""
            className="hidden"
            onChange={handleFolderUpload}
          />
          <button
            type="button"
            onClick={() => {
              setActiveNote({ id: null, title: 'New Note', backlinks: [], tags: [] })
              setDraftPath('Study/New_Note.md')
              setDraftContent('# New Study Note\n\nLink concepts with [[SQLAlchemy]] #backend\n- [ ] Practice exercises\n')
              setEditMode(true)
            }}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold bg-orange-600 text-white"
          >
            <Plus className="w-3.5 h-3.5" /> New Note
          </button>
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={busy}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-secondary border border-border text-foreground"
          >
            <FolderUp className="w-3.5 h-3.5 text-orange-500" /> Sync .md Folder
          </button>
          <button
            type="button"
            onClick={handleExportZip}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-secondary border border-border text-foreground"
          >
            <Download className="w-3.5 h-3.5" /> Export .zip
          </button>
        </div>
      </div>

      {/* Main Split: Vault Sidebar + Interactive Force Graph + Inspector */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Left: Vault Notes Tree & Ask Vault */}
        <div className="lg:col-span-3 card-surface p-4 space-y-4">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter vault notes..."
              className="input-base pl-8 py-1.5 text-xs w-full"
            />
          </div>

          <div className="space-y-1 max-h-64 overflow-y-auto">
            {filteredNotes.length === 0 ? (
              <p className="text-xs text-muted-foreground py-4 text-center">
                No notes yet. Click <strong>New Note</strong> or sync an Obsidian folder.
              </p>
            ) : (
              filteredNotes.map((n) => (
                <button
                  key={n.id}
                  type="button"
                  onClick={() => openNoteById(n.id)}
                  className={`w-full text-left px-2.5 py-2 rounded-xl text-xs flex items-center gap-2 transition-colors ${
                    activeNote?.id === n.id ? 'bg-orange-500/10 text-orange-600 font-bold' : 'hover:bg-secondary text-foreground'
                  }`}
                >
                  <FileText className="w-3.5 h-3.5 shrink-0" />
                  <span className="truncate">{n.title}</span>
                </button>
              ))
            )}
          </div>

          <form onSubmit={handleAskVault} className="pt-3 border-t border-border space-y-2">
            <label className="text-[11px] font-bold uppercase tracking-wider text-muted-foreground flex items-center gap-1">
              <Sparkles className="w-3 h-3 text-orange-500" /> Ask Your Vault (Pro)
            </label>
            <div className="flex gap-1.5">
              <input
                value={askQuestion}
                onChange={(e) => setAskQuestion(e.target.value)}
                placeholder="Ask from your notes..."
                className="input-base py-1.5 text-xs flex-1"
              />
              <button type="submit" disabled={busy} className="px-2.5 py-1.5 rounded-xl bg-orange-600 text-white text-xs font-bold">
                Ask
              </button>
            </div>
            {askResult && (
              <div className="p-2.5 rounded-xl bg-secondary/70 text-xs space-y-1">
                <p className="text-foreground">{askResult.answer}</p>
                {askResult.citations?.length > 0 && (
                  <p className="text-[11px] text-muted-foreground">
                    Sources: {askResult.citations.map((c) => c.title).join(', ')}
                  </p>
                )}
              </div>
            )}
          </form>
        </div>

        {/* Center: Interactive Force Graph */}
        <div ref={containerRef} className="lg:col-span-5 card-surface overflow-hidden relative min-h-[480px]">
          {graphData.nodes.length === 0 ? (
            <div className="h-[480px] flex flex-col items-center justify-center text-center p-6">
              <BookOpen className="w-8 h-8 text-orange-500 mb-2" />
              <p className="text-sm font-bold text-foreground">Your Knowledge Graph is empty</p>
              <p className="text-xs text-muted-foreground mt-1">Add a skill, adopt a roadmap, or create a vault note to see live nodes.</p>
            </div>
          ) : (
            <ForceGraph2D
              width={dims.width}
              height={dims.height}
              graphData={graphData}
              nodeLabel={(n) => `${n.label} (${n.type}${n.progress != null ? ` • ${n.progress}%` : ''})`}
              nodeColor={(n) => n.color || '#6366f1'}
              linkColor={() => 'rgba(148,163,184,0.45)'}
              linkDirectionalArrowLength={3.5}
              linkDirectionalArrowRelPos={1}
              onNodeClick={handleNodeClick}
              nodeCanvasObjectMode={() => 'after'}
              nodeCanvasObject={(node, ctx, globalScale) => {
                const fontSize = Math.max(10 / globalScale, 3)
                ctx.font = `${fontSize}px Sans-Serif`
                ctx.fillStyle = '#64748b'
                ctx.textAlign = 'center'
                ctx.fillText(node.label || '', node.x, node.y + 8)
              }}
            />
          )}
        </div>

        {/* Right: Node / Markdown Note Inspector */}
        <div className="lg:col-span-4 card-surface p-4 space-y-3">
          {activeNote ? (
            <>
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-bold uppercase tracking-wider text-indigo-500">
                  {activeNote.id ? activeNote.file_path : 'New Cloud Note'}
                </span>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => setEditMode((v) => !v)}
                    className="px-2.5 py-1 rounded-lg bg-secondary text-xs font-semibold"
                  >
                    {editMode ? 'Preview' : 'Edit'}
                  </button>
                  {activeNote.id && (
                    <button type="button" onClick={handleDeleteNote} className="p-1 text-destructive" title="Delete note">
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                  <button type="button" onClick={() => setActiveNote(null)} className="p-1 text-muted-foreground">
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>

              {editMode ? (
                <div className="space-y-2.5">
                  <input
                    value={draftPath}
                    onChange={(e) => setDraftPath(e.target.value)}
                    placeholder="Folder/Note.md"
                    className="input-base text-xs w-full py-1.5"
                  />
                  <textarea
                    value={draftContent}
                    onChange={(e) => setDraftContent(e.target.value)}
                    rows={12}
                    className="input-base text-xs w-full font-mono"
                  />
                  <button
                    type="button"
                    onClick={handleSaveNote}
                    disabled={busy}
                    className="w-full inline-flex items-center justify-center gap-1.5 py-2 rounded-xl bg-orange-600 text-white text-xs font-bold"
                  >
                    <Save className="w-3.5 h-3.5" /> Save Note
                  </button>
                </div>
              ) : (
                <div className="space-y-3">
                  <div className="prose prose-sm dark:prose-invert max-h-64 overflow-y-auto text-xs border border-border rounded-xl p-3 bg-secondary/20">
                    <ReactMarkdown>{activeNote.content || activeNote.excerpt || ''}</ReactMarkdown>
                  </div>

                  {activeNote.backlinks?.length > 0 && (
                    <div className="text-xs space-y-1">
                      <span className="font-bold text-muted-foreground flex items-center gap-1">
                        <Link2 className="w-3 h-3" /> Backlinks
                      </span>
                      <div className="flex flex-wrap gap-1.5">
                        {activeNote.backlinks.map((b) => (
                          <button
                            key={b.id}
                            type="button"
                            onClick={() => openNoteById(b.id)}
                            className="px-2 py-0.5 rounded-lg bg-secondary text-foreground hover:text-orange-500"
                          >
                            [[{b.title}]]
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="flex flex-wrap gap-2 pt-2 border-t border-border">
                    <button
                      type="button"
                      onClick={handleExtractTasks}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-secondary text-xs font-semibold"
                    >
                      <ListTodo className="w-3.5 h-3.5 text-orange-500" /> Extract Tasks
                    </button>
                    <button
                      type="button"
                      onClick={handleQuizFromNote}
                      disabled={busy}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-orange-600 text-white text-xs font-bold"
                    >
                      <Sparkles className="w-3.5 h-3.5" /> Quiz Me (Pro)
                    </button>
                  </div>

                  {quizResult?.questions?.length > 0 && (
                    <div className="p-3 rounded-xl bg-secondary/60 text-xs space-y-1.5">
                      <p className="font-bold text-foreground">Quick Check ({quizResult.topic})</p>
                      <p>{quizResult.questions[0].q}</p>
                    </div>
                  )}
                </div>
              )}
            </>
          ) : selectedNode ? (
            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-bold uppercase tracking-wider text-orange-500">{selectedNode.type}</span>
                <button type="button" onClick={() => setSelectedNode(null)}>
                  <X className="w-3.5 h-3.5 text-muted-foreground" />
                </button>
              </div>
              <h3 className="text-base font-bold text-foreground">{selectedNode.label}</h3>
              {selectedNode.progress != null && (
                <p className="text-muted-foreground">Mastery: {selectedNode.progress}% ({selectedNode.status})</p>
              )}
              {selectedNode.type === 'skill' && onOpenSkill && (
                <button
                  type="button"
                  onClick={() => onOpenSkill(selectedNode.entity_id)}
                  className="px-3 py-1.5 rounded-xl bg-orange-600 text-white font-bold"
                >
                  Open Skill Detail
                </button>
              )}
            </div>
          ) : (
            <div className="py-12 text-center text-xs text-muted-foreground space-y-2">
              <p className="font-semibold text-foreground">Node & Note Inspector</p>
              <p>Click any node in the graph or pick a note on the left to read, edit, extract tasks, or generate an AI quiz.</p>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

export default KnowledgeGraphPanel
