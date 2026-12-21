import React, { useEffect, useMemo, useRef, useState } from 'react'
import ForceGraph2D from 'react-force-graph-2d'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import {
  ArrowRight, BookOpen, Download, FileText, FolderUp, Link2, ListTodo,
  Maximize2, Network, Plus, Save, Search, Sparkles, Trash2, X, ZoomIn, ZoomOut,
} from 'lucide-react'
import { v1Api } from '../../services/v1Api'
import { useToast } from '../../contexts/ToastContext'
import { useTasks } from '../../contexts/TaskContext'
import { useTheme } from '../../contexts/ThemeContext'

const GRAPH_MODES = [
  { id: 'all', label: 'All Knowledge' },
  { id: 'skills', label: 'Skills & Roadmap' },
  { id: 'vault', label: 'Vault Notes' },
]

const stripFrontmatter = (raw = '') =>
  String(raw).replace(/^---\s*\r?\n[\s\S]*?\r?\n---\s*\r?\n?/, '')

export const KnowledgeGraphPanel = ({ onOpenSkill }) => {
  const toast = useToast()
  const { refreshTasks } = useTasks()
  const { theme } = useTheme()
  const containerRef = useRef(null)
  const fgRef = useRef(null)
  const fileInputRef = useRef(null)

  const [workspaceTab, setWorkspaceTab] = useState('graph') // 'graph' | 'notes'
  const [graphMode, setGraphMode] = useState('all')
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
  const [dims, setDims] = useState({ width: 900, height: 540 })

  const loadData = async (nextMode = graphMode) => {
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
    loadData(graphMode)
  }, [graphMode])

  const fitGraph = () => {
    const fg = fgRef.current
    if (!fg) return
    fg.zoomToFit?.(250, 96)
    setTimeout(() => {
      const currentZoom = fg.zoom?.()
      if (typeof currentZoom === 'number' && currentZoom > 2.0) {
        fg.zoom(2.0, 200)
      }
    }, 280)
  }

  useEffect(() => {
    if (workspaceTab !== 'graph') return
    const el = containerRef.current
    if (!el) return
    const syncSize = () => {
      const rect = el.getBoundingClientRect()
      if (rect.width > 0 && rect.height > 0) {
        setDims({ width: Math.floor(rect.width), height: Math.floor(rect.height) })
        setTimeout(fitGraph, 60)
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
  }, [workspaceTab])

  const openNoteById = async (noteId, switchToNotes = false) => {
    try {
      const detail = await v1Api.getVaultNote(noteId)
      setActiveNote(detail)
      setDraftPath(detail.file_path)
      setDraftContent(detail.content || '')
      setEditMode(false)
      setQuizResult(null)
      if (switchToNotes) setWorkspaceTab('notes')
    } catch {
      toast?.error?.('Failed to load note')
    }
  }

  const handleNodeClick = async (node) => {
    setSelectedNode(node)
    if (node.type === 'note' && node.entity_id) {
      await openNoteById(node.entity_id, false)
    } else {
      setActiveNote(null)
    }
  }

  const handleSaveNote = async () => {
    if (!draftPath.trim()) return
    setBusy(true)
    try {
      const saved = await v1Api.saveVaultNote(draftPath.trim(), draftContent)
      toast?.success?.('Note saved to cloud vault')
      await loadData(graphMode)
      if (saved?.id) await openNoteById(saved.id, true)
      setEditMode(false)
    } catch (err) {
      toast?.error?.(err?.response?.data?.detail || 'Save failed')
    } finally {
      setBusy(false)
    }
  }

  // Ctrl/Cmd + S shortcut inside edit mode
  useEffect(() => {
    if (workspaceTab !== 'notes' || !editMode) return
    const onKeyDown = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault()
        handleSaveNote()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [workspaceTab, editMode, draftPath, draftContent])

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
      await loadData(graphMode)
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
    await loadData(graphMode)
  }

  const startNewNote = () => {
    setWorkspaceTab('notes')
    setActiveNote({ id: null, title: 'New Note', backlinks: [], tags: [] })
    setDraftPath('Study/New_Note.md')
    setDraftContent('# New Study Note\n\nLink concepts with [[SQLAlchemy]] #backend\n- [ ] Practice exercises\n')
    setEditMode(true)
  }

  const handleZoomBy = (factor) => {
    const fg = fgRef.current
    if (!fg) return
    const current = fg.zoom?.() || 1
    fg.zoom(Math.max(0.4, Math.min(2.5, current * factor)), 200)
  }

  const filteredNotes = notes.filter((n) =>
    `${n.title} ${n.file_path} ${(n.tags || []).join(' ')}`.toLowerCase().includes(search.toLowerCase())
  )

  const renderedMarkdown = useMemo(
    () => stripFrontmatter(activeNote?.content || activeNote?.excerpt || ''),
    [activeNote]
  )

  const isDark = theme === 'dark'

  return (
    <div className="space-y-4">
      {/* Top Bar: Mode Switcher + Vault Actions */}
      <div className="flex flex-wrap items-center justify-between gap-3 card-surface px-4 py-3">
        <div className="flex flex-wrap items-center gap-3">
          <div className="inline-flex p-1 rounded-2xl bg-secondary/90 border border-border gap-1">
            <button
              type="button"
              onClick={() => setWorkspaceTab('graph')}
              className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-bold transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
                workspaceTab === 'graph'
                  ? 'bg-card text-foreground shadow-xs border border-border/60'
                  : 'text-muted-foreground hover:text-foreground'
              }`}
            >
              <Network className="w-3.5 h-3.5 text-orange-500" /> Graph View
            </button>
            <button
              type="button"
              onClick={() => {
                setWorkspaceTab('notes')
                if (!activeNote && notes.length > 0) openNoteById(notes[0].id, false)
              }}
              className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-bold transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
                workspaceTab === 'notes'
                  ? 'bg-card text-foreground shadow-xs border border-border/60'
                  : 'text-muted-foreground hover:text-foreground'
              }`}
            >
              <FileText className="w-3.5 h-3.5 text-indigo-500" /> Notes &amp; Editor ({notes.length})
            </button>
          </div>

          {workspaceTab === 'graph' && (
            <div className="flex flex-wrap items-center gap-1.5">
              {GRAPH_MODES.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setGraphMode(m.id)}
                  className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
                    graphMode === m.id
                      ? 'bg-orange-600 text-white shadow-xs'
                      : 'bg-secondary/70 text-muted-foreground hover:text-foreground hover:bg-secondary'
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>
          )}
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
            onClick={startNewNote}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-bold bg-orange-600 hover:bg-orange-700 text-white transition-all shadow-xs active:scale-[0.98]"
          >
            <Plus className="w-3.5 h-3.5" /> New Note
          </button>
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={busy}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-secondary hover:bg-secondary/80 border border-border text-foreground transition-all"
          >
            <FolderUp className="w-3.5 h-3.5 text-orange-500" /> Sync .md Folder
          </button>
          <button
            type="button"
            onClick={handleExportZip}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-secondary hover:bg-secondary/80 border border-border text-foreground transition-all"
          >
            <Download className="w-3.5 h-3.5" /> Export .zip
          </button>
        </div>
      </div>

      {/* ── VIEW 1: DEDICATED FULL-CANVAS GRAPH VIEW ─────────────────────── */}
      {workspaceTab === 'graph' ? (
        <div
          ref={containerRef}
          className="card-surface vault-canvas-bg overflow-hidden relative w-full min-w-0 h-[calc(100vh-14.5rem)] min-h-[480px]"
        >
          {/* Floating Glassmorphic Legend */}
          <div className="absolute top-3.5 left-3.5 z-10 flex flex-wrap items-center gap-3 px-3.5 py-1.5 rounded-full bg-card/85 backdrop-blur-md border border-border shadow-xs text-[11px] font-semibold text-muted-foreground pointer-events-none">
            <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-indigo-500" /> Notes</span>
            <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-emerald-500" /> Mastered</span>
            <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-orange-500" /> In Progress</span>
            <span className="hidden sm:inline text-muted-foreground/70">• Click node to inspect</span>
          </div>

          {/* Floating Glassmorphic Zoom Controls */}
          {graphData.nodes.length > 0 && (
            <div className="absolute bottom-3.5 left-3.5 z-10 inline-flex items-center gap-1 p-1 rounded-2xl bg-card/85 backdrop-blur-md border border-border shadow-sm">
              <button
                type="button"
                onClick={() => handleZoomBy(1.25)}
                className="p-1.5 rounded-xl text-muted-foreground hover:text-foreground hover:bg-secondary transition-colors"
                title="Zoom in"
                aria-label="Zoom in"
              >
                <ZoomIn className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={() => handleZoomBy(0.8)}
                className="p-1.5 rounded-xl text-muted-foreground hover:text-foreground hover:bg-secondary transition-colors"
                title="Zoom out"
                aria-label="Zoom out"
              >
                <ZoomOut className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={fitGraph}
                className="p-1.5 rounded-xl text-muted-foreground hover:text-foreground hover:bg-secondary transition-colors"
                title="Fit graph to screen"
                aria-label="Fit graph to screen"
              >
                <Maximize2 className="w-3.5 h-3.5" />
              </button>
            </div>
          )}

          {graphData.nodes.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center p-6">
              <div className="w-12 h-12 rounded-2xl bg-card border border-border flex items-center justify-center mb-3 shadow-xs">
                <BookOpen className="w-6 h-6 text-orange-500" />
              </div>
              <p className="text-sm font-bold text-foreground">Your Knowledge Graph is empty</p>
              <p className="text-xs text-muted-foreground mt-1 max-w-sm leading-relaxed">
                Add a skill, adopt a roadmap, or switch to Notes &amp; Editor to create your first markdown note.
              </p>
            </div>
          ) : (
            <div className="absolute inset-0">
              <ForceGraph2D
                ref={fgRef}
                width={dims.width}
                height={dims.height}
                graphData={graphData}
                nodeRelSize={5}
                minZoom={0.4}
                maxZoom={2.5}
                cooldownTicks={90}
                onEngineStop={fitGraph}
                nodeLabel={(n) => `${n.label} (${n.type}${n.progress != null ? ` • ${n.progress}%` : ''})`}
                linkColor={() => (isDark ? 'rgba(148,163,184,0.32)' : 'rgba(100,116,139,0.32)')}
                linkDirectionalArrowLength={4}
                linkDirectionalArrowRelPos={1}
                onNodeClick={handleNodeClick}
                onNodeHover={(node) => setHoveredNodeId(node?.id || null)}
                nodeCanvasObject={(node, ctx, globalScale) => {
                  const isFocus = node.id === hoveredNodeId || node.id === selectedNode?.id
                  const radius = Math.sqrt(Math.max(1, node.val || 5)) * 4.5
                  const fill = isFocus ? '#ea580c' : node.color || '#6366f1'

                  // Soft outer ring on hovered/selected node
                  if (isFocus) {
                    ctx.beginPath()
                    ctx.arc(node.x, node.y, radius + 4 / globalScale, 0, 2 * Math.PI)
                    ctx.fillStyle = 'rgba(234, 88, 12, 0.18)'
                    ctx.fill()
                  }

                  // Main node circle
                  ctx.beginPath()
                  ctx.arc(node.x, node.y, radius, 0, 2 * Math.PI)
                  ctx.fillStyle = fill
                  ctx.fill()
                  ctx.lineWidth = 1.5 / globalScale
                  ctx.strokeStyle = isDark ? 'rgba(15,23,42,0.8)' : 'rgba(255,255,255,0.9)'
                  ctx.stroke()

                  // Pill-backed label for high legibility
                  if (!isFocus && globalScale < 0.65) return
                  const raw = node.label || ''
                  const label = !isFocus && raw.length > 22 ? `${raw.slice(0, 21)}…` : raw
                  const fontSize = Math.min(12, Math.max(11 / globalScale, 4.5))
                  ctx.font = `${isFocus ? '700 ' : '500 '}${fontSize}px Plus Jakarta Sans, Sans-Serif`
                  const textW = ctx.measureText(label).width
                  const padX = 5 / globalScale
                  const padY = 2.5 / globalScale
                  const boxW = textW + padX * 2
                  const boxH = fontSize + padY * 2
                  const labelY = node.y + radius + 5 / globalScale

                  ctx.fillStyle = isDark ? 'rgba(15, 23, 42, 0.85)' : 'rgba(255, 255, 255, 0.9)'
                  ctx.beginPath()
                  if (ctx.roundRect) {
                    ctx.roundRect(node.x - boxW / 2, labelY, boxW, boxH, 4 / globalScale)
                  } else {
                    ctx.rect(node.x - boxW / 2, labelY, boxW, boxH)
                  }
                  ctx.fill()

                  ctx.textAlign = 'center'
                  ctx.textBaseline = 'middle'
                  ctx.fillStyle = isFocus ? '#ea580c' : isDark ? '#e2e8f0' : '#1e293b'
                  ctx.fillText(label, node.x, labelY + boxH / 2)
                }}
              />
            </div>
          )}

          {/* Lightweight Floating Drawer when clicking a node */}
          {selectedNode && (
            <div className="absolute top-3.5 right-3.5 bottom-3.5 w-80 max-w-[calc(100%-1.75rem)] z-20 card-surface p-4 flex flex-col gap-3 shadow-xl bg-card/92 backdrop-blur-xl">
              <div className="flex items-center justify-between pb-2 border-b border-border shrink-0">
                <span className="text-[10px] font-bold uppercase tracking-[0.18em] text-orange-500">
                  {selectedNode.type}
                </span>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedNode(null)
                    setActiveNote(null)
                  }}
                  aria-label="Close node preview"
                  className="p-1 rounded-lg hover:bg-secondary text-muted-foreground transition-colors"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>

              <div className="flex-1 min-h-0 overflow-y-auto space-y-3">
                <h3 className="text-base font-bold text-foreground leading-snug">{selectedNode.label}</h3>

                {selectedNode.type === 'note' && activeNote ? (
                  <>
                    <p className="text-[11px] font-mono text-muted-foreground truncate">{activeNote.file_path}</p>
                    <p className="text-xs text-muted-foreground leading-relaxed line-clamp-6">
                      {stripFrontmatter(activeNote.content || activeNote.excerpt || '')}
                    </p>
                    {activeNote.backlinks?.length > 0 && (
                      <div className="space-y-1.5 pt-1">
                        <span className="text-[11px] font-bold text-muted-foreground flex items-center gap-1">
                          <Link2 className="w-3 h-3" /> Backlinks ({activeNote.backlinks.length})
                        </span>
                        <div className="flex flex-wrap gap-1.5">
                          {activeNote.backlinks.map((b) => (
                            <button
                              key={b.id}
                              type="button"
                              onClick={() => openNoteById(b.id, true)}
                              className="px-2 py-0.5 rounded-lg bg-secondary text-[11px] hover:text-orange-500 transition-colors"
                            >
                              [[{b.title}]]
                            </button>
                          ))}
                        </div>
                      </div>
                    )}
                  </>
                ) : (
                  selectedNode.progress != null && (
                    <p className="text-xs text-muted-foreground">
                      Mastery: <strong>{selectedNode.progress}%</strong> ({selectedNode.status})
                    </p>
                  )
                )}
              </div>

              <div className="pt-2 border-t border-border flex gap-2 shrink-0">
                {selectedNode.type === 'note' && activeNote && (
                  <button
                    type="button"
                    onClick={() => setWorkspaceTab('notes')}
                    className="flex-1 inline-flex items-center justify-center gap-1.5 py-2.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-bold transition-all shadow-xs"
                  >
                    <span>Open in Notes Editor</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                )}
                {selectedNode.type === 'skill' && onOpenSkill && (
                  <button
                    type="button"
                    onClick={() => onOpenSkill(selectedNode.entity_id)}
                    className="flex-1 inline-flex items-center justify-center gap-1.5 py-2.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-bold transition-all shadow-xs"
                  >
                    <span>Open Skill Detail</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            </div>
          )}
        </div>
      ) : (
        /* ── VIEW 2: DEDICATED SPACIOUS NOTES & EDITOR WORKSPACE (2-PANE) ── */
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
          {/* Left Pane: Vault Notes Tree & Ask Your Vault */}
          <div className="lg:col-span-4 xl:col-span-3 card-surface p-4 flex flex-col gap-3 h-[420px] lg:h-[calc(100vh-14.5rem)] lg:min-h-[480px]">
            <div className="relative shrink-0">
              <Search className="w-3.5 h-3.5 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                id="vault-note-search"
                name="vault-note-search"
                aria-label="Filter vault notes"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter vault notes..."
                className="w-full h-9 pl-8 pr-3 rounded-xl border border-border bg-secondary/40 text-xs text-foreground placeholder:text-muted-foreground outline-none focus:border-orange-500/50 transition-colors"
              />
            </div>

            <div className="flex-1 min-h-0 overflow-y-auto space-y-1 pr-1">
              {filteredNotes.length === 0 ? (
                <p className="text-xs text-muted-foreground py-8 text-center">
                  No notes found. Click <strong>New Note</strong> or sync an Obsidian folder.
                </p>
              ) : (
                filteredNotes.map((n) => (
                  <button
                    key={n.id}
                    type="button"
                    onClick={() => openNoteById(n.id, false)}
                    className={`w-full text-left px-3 py-2 rounded-xl text-xs flex items-center gap-2 transition-all ${
                      activeNote?.id === n.id
                        ? 'bg-orange-500/12 text-orange-600 dark:text-orange-400 font-bold border border-orange-500/20 shadow-2xs'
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
                  className="flex-1 min-w-0 h-9 px-3 rounded-xl border border-border bg-secondary/40 text-xs text-foreground placeholder:text-muted-foreground outline-none focus:border-orange-500/50 transition-colors"
                />
                <button
                  type="submit"
                  disabled={busy}
                  className="px-3 h-9 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-bold shrink-0 transition-colors"
                >
                  Ask
                </button>
              </div>
              {askResult && (
                <div className="p-2.5 rounded-xl bg-secondary/70 text-xs space-y-1 max-h-28 overflow-y-auto border border-border/60">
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

          {/* Right Pane: Spacious Markdown Reader / Editor */}
          <div className="lg:col-span-8 xl:col-span-9 card-surface p-5 flex flex-col gap-3 h-[500px] lg:h-[calc(100vh-14.5rem)] lg:min-h-[480px]">
            {activeNote ? (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-border shrink-0">
                  <div className="min-w-0">
                    <span className="text-xs font-bold font-mono text-indigo-500 dark:text-indigo-400 truncate block">
                      {activeNote.id ? activeNote.file_path : 'New Cloud Note'}
                    </span>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <button
                      type="button"
                      onClick={() => setWorkspaceTab('graph')}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-secondary hover:bg-secondary/80 text-xs font-semibold transition-colors"
                    >
                      <Network className="w-3.5 h-3.5 text-orange-500" /> View on Graph
                    </button>
                    <button
                      type="button"
                      onClick={() => setEditMode((v) => !v)}
                      className="px-3 py-1.5 rounded-xl bg-secondary hover:bg-secondary/80 text-xs font-semibold transition-colors"
                    >
                      {editMode ? 'Preview' : 'Edit Note'}
                    </button>
                    {activeNote.id && (
                      <button
                        type="button"
                        onClick={handleDeleteNote}
                        className="p-1.5 text-destructive hover:bg-destructive/10 rounded-xl transition-colors"
                        title="Delete note"
                        aria-label="Delete note"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    )}
                  </div>
                </div>

                {editMode ? (
                  <div className="flex-1 min-h-0 flex flex-col gap-3">
                    <div>
                      <label htmlFor="vault-note-path" className="sr-only">Note file path</label>
                      <input
                        id="vault-note-path"
                        name="vault-note-path"
                        value={draftPath}
                        onChange={(e) => setDraftPath(e.target.value)}
                        placeholder="Folder/Note.md"
                        className="w-full h-10 px-3.5 rounded-xl border border-border bg-secondary/40 text-xs font-mono text-foreground outline-none focus:border-orange-500/50 transition-colors"
                      />
                    </div>
                    <div className="flex-1 min-h-0 flex flex-col">
                      <label htmlFor="vault-note-editor" className="sr-only">Markdown note content</label>
                      <textarea
                        id="vault-note-editor"
                        name="vault-note-editor"
                        value={draftContent}
                        onChange={(e) => setDraftContent(e.target.value)}
                        className="flex-1 min-h-[280px] w-full p-4 rounded-2xl border border-border bg-secondary/25 text-sm font-mono leading-relaxed text-foreground resize-none outline-none focus:border-orange-500/50 transition-colors"
                      />
                    </div>
                    <div className="flex items-center justify-between gap-2 shrink-0">
                      <span className="text-[11px] text-muted-foreground">Tip: Press Ctrl + S to save</span>
                      <button
                        type="button"
                        onClick={handleSaveNote}
                        disabled={busy}
                        className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-bold transition-all shadow-xs"
                      >
                        <Save className="w-3.5 h-3.5" /> Save Note
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="flex-1 min-h-0 flex flex-col gap-3">
                    {activeNote.tags?.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 shrink-0">
                        {activeNote.tags.map((tag) => (
                          <span key={tag} className="px-2.5 py-0.5 rounded-full bg-secondary text-[11px] font-semibold text-muted-foreground border border-border">
                            #{tag}
                          </span>
                        ))}
                      </div>
                    )}

                    <div className="flex-1 min-h-0 overflow-y-auto border border-border rounded-2xl p-5 bg-secondary/15">
                      <div className="vault-markdown max-w-3xl">
                        <ReactMarkdown remarkPlugins={[remarkGfm]}>{renderedMarkdown}</ReactMarkdown>
                      </div>
                    </div>

                    {activeNote.backlinks?.length > 0 && (
                      <div className="text-xs space-y-1.5 shrink-0">
                        <span className="font-bold text-muted-foreground flex items-center gap-1">
                          <Link2 className="w-3 h-3" /> Backlinks
                        </span>
                        <div className="flex flex-wrap gap-1.5">
                          {activeNote.backlinks.map((b) => (
                            <button
                              key={b.id}
                              type="button"
                              onClick={() => openNoteById(b.id, false)}
                              className="px-2.5 py-1 rounded-lg bg-secondary text-foreground hover:text-orange-500 transition-colors"
                            >
                              [[{b.title}]]
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-border shrink-0">
                      <button
                        type="button"
                        onClick={handleExtractTasks}
                        className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-secondary hover:bg-secondary/80 text-xs font-semibold transition-colors"
                      >
                        <ListTodo className="w-3.5 h-3.5 text-orange-500" /> Extract Tasks
                      </button>
                      <button
                        type="button"
                        onClick={handleQuizFromNote}
                        disabled={busy}
                        className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-bold transition-all shadow-xs"
                      >
                        <Sparkles className="w-3.5 h-3.5" /> Quiz Me
                      </button>
                    </div>

                    {quizResult?.questions?.length > 0 && (
                      <div className="p-3.5 rounded-xl bg-secondary/60 text-xs space-y-1.5 shrink-0 border border-border/60">
                        <p className="font-bold text-foreground">Quick Check ({quizResult.topic})</p>
                        <p>{quizResult.questions[0].q}</p>
                      </div>
                    )}
                  </div>
                )}
              </>
            ) : (
              <div className="flex-1 flex flex-col items-center justify-center text-center text-xs text-muted-foreground space-y-2 p-6">
                <FileText className="w-8 h-8 text-orange-500/70" />
                <p className="text-sm font-semibold text-foreground">Select or Create a Note</p>
                <p className="max-w-sm leading-relaxed">
                  Pick any note from the left list or click <strong>New Note</strong> to write markdown notes with [[wikilinks]].
                </p>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

export default KnowledgeGraphPanel
