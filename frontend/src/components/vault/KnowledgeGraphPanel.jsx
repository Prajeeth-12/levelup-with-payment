import React, { useEffect, useMemo, useRef, useState } from 'react'
import ForceGraph2D from 'react-force-graph-2d'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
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

const stripFrontmatter = (raw = '') =>
  String(raw).replace(/^---\s*\r?\n[\s\S]*?\r?\n---\s*\r?\n?/, '')

export const KnowledgeGraphPanel = ({ onOpenSkill }) => {
  const toast = useToast()
  const { refreshTasks } = useTasks()
  const containerRef = useRef(null)
  const fgRef = useRef(null)
  const fileInputRef = useRef(null)

  const [mode, setMode] = useState('all')
  const [graphData, setGraphData] = useState({ nodes: [], links: [] })
  const [notes, setNotes] = useState([])
  const [search, setSearch] = useState('')
  const [selectedNode, setSelectedNode] = useState(null)
  const [hoveredNodeId, setHoveredNodeId] = useState(null)
  const [activeNote, setActiveNote] = useState(null)
  const [editMode, setEditMode] = useState(false)
  const [draftPath, setDraftPath] = useState('')
  const [draftContent, setDraftContent] = useState('')
  const [askQuestion, setAskQuestion] = useState('')
  const [askResult, setAskResult] = useState(null)
  const [quizResult, setQuizResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [dims, setDims] = useState({ width: 520, height: 520 })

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
    const el = containerRef.current
    if (!el) return
    const syncSize = () => {
      const rect = el.getBoundingClientRect()
      if (rect.width > 0 && rect.height > 0) {
        setDims({ width: Math.floor(rect.width), height: Math.floor(rect.height) })
        setTimeout(() => fgRef.current?.zoomToFit?.(250, 48), 50)
      }
    }
    syncSize()
    if (typeof ResizeObserver !== 'undefined') {
      const ro = new ResizeObserver(syncSize)
      ro.observe(el)
      return () => ro.disconnect()
    }
    window.addEventListener('resize', syncSize)
    return () => window.removeEventListener('resize', syncSize)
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
    } else if (node.type === 'skill' && node.entity_id) {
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
      toast?.error?.(err?.response?.data?.detail || 'Could not generate Vault Quiz')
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
      toast?.error?.(err?.response?.data?.detail || 'Could not run Vault AI Ask')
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

  const renderedMarkdown = useMemo(
    () => stripFrontmatter(activeNote?.content || activeNote?.excerpt || ''),
    [activeNote]
  )

  return (
    <div className="space-y-4">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 card-surface p-3.5">
        <div className="flex flex-wrap items-center gap-1.5">
          {MODES.map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => setMode(m.id)}
              className={`px-3.5 py-1.5 rounded-xl text-xs font-bold transition-all ${
                mode === m.id ? 'bg-orange-600 text-white shadow-2xs' : 'bg-secondary text-muted-foreground hover:text-foreground'
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={fileInputRef}
            id="vault-folder-upload"
            name="vault-folder-upload"
            aria-label="Sync Obsidian markdown folder"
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
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-bold bg-orange-600 hover:bg-orange-700 text-white transition-colors"
          >
            <Plus className="w-3.5 h-3.5" /> New Note
          </button>
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={busy}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-secondary hover:bg-secondary/80 border border-border text-foreground transition-colors"
          >
            <FolderUp className="w-3.5 h-3.5 text-orange-500" /> Sync .md Folder
          </button>
          <button
            type="button"
            onClick={handleExportZip}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-secondary hover:bg-secondary/80 border border-border text-foreground transition-colors"
          >
            <Download className="w-3.5 h-3.5" /> Export .zip
          </button>
        </div>
      </div>

      {/* Main Responsive Workspace Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-12 gap-5 items-stretch">
        {/* Vault Notes Sidebar & Ask Vault */}
        <div className="order-2 xl:order-1 xl:col-span-3 card-surface p-4 flex flex-col gap-3 h-[500px] xl:h-[calc(100vh-15.5rem)] xl:min-h-[540px]">
          <div className="relative shrink-0">
            <Search className="w-3.5 h-3.5 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              id="vault-note-search"
              name="vault-note-search"
              aria-label="Filter vault notes"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter vault notes..."
              className="w-full h-9 pl-8 pr-3 rounded-xl border border-border bg-secondary/40 text-xs text-foreground placeholder:text-muted-foreground outline-none focus:border-orange-500/50"
            />
          </div>

          <div className="flex-1 min-h-0 overflow-y-auto space-y-1 pr-1">
            {filteredNotes.length === 0 ? (
              <p className="text-xs text-muted-foreground py-6 text-center">
                No notes yet. Click <strong>New Note</strong> or sync an Obsidian folder.
              </p>
            ) : (
              filteredNotes.map((n) => (
                <button
                  key={n.id}
                  type="button"
                  onClick={() => openNoteById(n.id)}
                  className={`w-full text-left px-3 py-2 rounded-xl text-xs flex items-center gap-2 transition-colors ${
                    activeNote?.id === n.id
                      ? 'bg-orange-500/12 text-orange-600 dark:text-orange-400 font-bold border border-orange-500/20'
                      : 'hover:bg-secondary/80 text-foreground'
                  }`}
                >
                  <FileText className="w-3.5 h-3.5 shrink-0 opacity-75" />
                  <span className="truncate">{n.title}</span>
                </button>
              ))
            )}
          </div>

          <form onSubmit={handleAskVault} className="pt-3 border-t border-border space-y-2 shrink-0">
            <label
              htmlFor="ask-vault-input"
              className="text-[11px] font-bold uppercase tracking-wider text-muted-foreground flex items-center gap-1"
            >
              <Sparkles className="w-3 h-3 text-orange-500" /> Ask Your Vault
            </label>
            <div className="flex gap-1.5">
              <input
                id="ask-vault-input"
                name="ask-vault-input"
                value={askQuestion}
                onChange={(e) => setAskQuestion(e.target.value)}
                placeholder="Ask from your notes..."
                className="flex-1 min-w-0 h-9 px-3 rounded-xl border border-border bg-secondary/40 text-xs text-foreground placeholder:text-muted-foreground outline-none focus:border-orange-500/50"
              />
              <button
                type="submit"
                disabled={busy}
                className="px-3 h-9 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-bold shrink-0"
              >
                Ask
              </button>
            </div>
            {askResult && (
              <div className="p-2.5 rounded-xl bg-secondary/70 text-xs space-y-1 max-h-28 overflow-y-auto">
                <p className="text-foreground leading-relaxed">{askResult.answer}</p>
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
        <div
          ref={containerRef}
          className="order-1 md:col-span-2 xl:order-2 xl:col-span-5 card-surface overflow-hidden relative h-[460px] xl:h-[calc(100vh-15.5rem)] xl:min-h-[540px]"
        >
          <div className="absolute top-3 left-3 z-10 flex flex-wrap items-center gap-2 px-2.5 py-1 rounded-full bg-card/85 backdrop-blur-sm border border-border text-[10px] font-semibold text-muted-foreground pointer-events-none">
            <span className="inline-flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-indigo-500" /> Notes</span>
            <span className="inline-flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-emerald-500" /> Mastered</span>
            <span className="inline-flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-orange-500" /> In Progress</span>
          </div>

          {graphData.nodes.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center p-6">
              <BookOpen className="w-8 h-8 text-orange-500 mb-2" />
              <p className="text-sm font-bold text-foreground">Your Knowledge Graph is empty</p>
              <p className="text-xs text-muted-foreground mt-1 max-w-xs">
                Add a skill, adopt a roadmap, or create a vault note to see live nodes.
              </p>
            </div>
          ) : (
            <ForceGraph2D
              ref={fgRef}
              width={dims.width}
              height={dims.height}
              graphData={graphData}
              cooldownTicks={80}
              onEngineStop={() => fgRef.current?.zoomToFit?.(300, 48)}
              nodeLabel={(n) => `${n.label} (${n.type}${n.progress != null ? ` • ${n.progress}%` : ''})`}
              nodeColor={(n) => (n.id === selectedNode?.id ? '#ea580c' : n.color || '#6366f1')}
              linkColor={() => 'rgba(148,163,184,0.45)'}
              linkDirectionalArrowLength={4}
              linkDirectionalArrowRelPos={1}
              onNodeClick={handleNodeClick}
              onNodeHover={(node) => setHoveredNodeId(node?.id || null)}
              nodeCanvasObjectMode={() => 'after'}
              nodeCanvasObject={(node, ctx, globalScale) => {
                const isFocus = node.id === hoveredNodeId || node.id === selectedNode?.id
                if (!isFocus && globalScale < 0.75) return
                const raw = node.label || ''
                const label = !isFocus && raw.length > 20 ? `${raw.slice(0, 19)}…` : raw
                const fontSize = Math.max(10 / globalScale, 3.2)
                ctx.font = `${isFocus ? '600 ' : ''}${fontSize}px Plus Jakarta Sans, Sans-Serif`
                ctx.textAlign = 'center'
                ctx.textBaseline = 'top'
                const yOffset = (node.val ? Math.sqrt(node.val) * 3 : 5) + 4
                ctx.fillStyle = isFocus ? '#ea580c' : '#64748b'
                ctx.fillText(label, node.x, node.y + yOffset)
              }}
            />
          )}
        </div>

        {/* Right: Node / Markdown Note Inspector */}
        <div className="order-3 xl:order-3 xl:col-span-4 card-surface p-4 flex flex-col gap-3 h-[500px] xl:h-[calc(100vh-15.5rem)] xl:min-h-[540px]">
          {activeNote ? (
            <>
              <div className="flex items-center justify-between gap-2 pb-2 border-b border-border shrink-0">
                <span className="text-xs font-bold uppercase tracking-wider text-indigo-500 truncate">
                  {activeNote.id ? activeNote.file_path : 'New Cloud Note'}
                </span>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    onClick={() => setEditMode((v) => !v)}
                    className="px-2.5 py-1 rounded-lg bg-secondary hover:bg-secondary/80 text-xs font-semibold"
                  >
                    {editMode ? 'Preview' : 'Edit'}
                  </button>
                  {activeNote.id && (
                    <button type="button" onClick={handleDeleteNote} className="p-1 text-destructive hover:bg-destructive/10 rounded-lg" title="Delete note">
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                  <button type="button" onClick={() => setActiveNote(null)} className="p-1 text-muted-foreground hover:text-foreground rounded-lg" aria-label="Close note">
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>

              {editMode ? (
                <div className="flex-1 min-h-0 flex flex-col gap-2.5">
                  <div>
                    <label htmlFor="vault-note-path" className="sr-only">Note file path</label>
                    <input
                      id="vault-note-path"
                      name="vault-note-path"
                      value={draftPath}
                      onChange={(e) => setDraftPath(e.target.value)}
                      placeholder="Folder/Note.md"
                      className="w-full h-9 px-3 rounded-xl border border-border bg-secondary/40 text-xs font-mono text-foreground outline-none focus:border-orange-500/50"
                    />
                  </div>
                  <div className="flex-1 min-h-0 flex flex-col">
                    <label htmlFor="vault-note-editor" className="sr-only">Markdown note content</label>
                    <textarea
                      id="vault-note-editor"
                      name="vault-note-editor"
                      value={draftContent}
                      onChange={(e) => setDraftContent(e.target.value)}
                      className="flex-1 min-h-[260px] w-full p-3 rounded-xl border border-border bg-secondary/30 text-xs font-mono leading-relaxed text-foreground resize-none outline-none focus:border-orange-500/50"
                    />
                  </div>
                  <button
                    type="button"
                    onClick={handleSaveNote}
                    disabled={busy}
                    className="w-full inline-flex items-center justify-center gap-1.5 py-2.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-bold shrink-0"
                  >
                    <Save className="w-3.5 h-3.5" /> Save Note
                  </button>
                </div>
              ) : (
                <div className="flex-1 min-h-0 flex flex-col gap-3">
                  {activeNote.tags?.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 shrink-0">
                      {activeNote.tags.map((tag) => (
                        <span key={tag} className="px-2 py-0.5 rounded-full bg-secondary text-[10px] font-semibold text-muted-foreground border border-border">
                          #{tag}
                        </span>
                      ))}
                    </div>
                  )}

                  <div className="flex-1 min-h-0 overflow-y-auto border border-border rounded-2xl p-3.5 bg-secondary/20">
                    <div className="vault-markdown">
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>{renderedMarkdown}</ReactMarkdown>
                    </div>
                  </div>

                  {activeNote.backlinks?.length > 0 && (
                    <div className="text-xs space-y-1 shrink-0">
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

                  <div className="flex flex-wrap gap-2 pt-2 border-t border-border shrink-0">
                    <button
                      type="button"
                      onClick={handleExtractTasks}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-secondary hover:bg-secondary/80 text-xs font-semibold"
                    >
                      <ListTodo className="w-3.5 h-3.5 text-orange-500" /> Extract Tasks
                    </button>
                    <button
                      type="button"
                      onClick={handleQuizFromNote}
                      disabled={busy}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-bold"
                    >
                      <Sparkles className="w-3.5 h-3.5" /> Quiz Me
                    </button>
                  </div>

                  {quizResult?.questions?.length > 0 && (
                    <div className="p-3 rounded-xl bg-secondary/60 text-xs space-y-1.5 shrink-0">
                      <p className="font-bold text-foreground">Quick Check ({quizResult.topic})</p>
                      <p>{quizResult.questions[0].q}</p>
                    </div>
                  )}
                </div>
              )}
            </>
          ) : selectedNode ? (
            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between pb-2 border-b border-border">
                <span className="font-bold uppercase tracking-wider text-orange-500">{selectedNode.type}</span>
                <button type="button" onClick={() => setSelectedNode(null)} aria-label="Clear node selection">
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
                  className="px-3.5 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white font-bold"
                >
                  Open Skill Detail
                </button>
              )}
            </div>
          ) : (
            <div className="flex-1 flex flex-col items-center justify-center text-center text-xs text-muted-foreground space-y-2 p-6">
              <FileText className="w-7 h-7 text-orange-500/70" />
              <p className="font-semibold text-foreground">Node & Note Inspector</p>
              <p className="max-w-xs leading-relaxed">
                Click any node in the graph or pick a note on the left to read, edit, extract tasks, or generate an AI quiz.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

export default KnowledgeGraphPanel
