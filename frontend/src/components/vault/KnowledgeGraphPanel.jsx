import React, { useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Download, FileText, FolderUp, MoreVertical, Network, Plus } from 'lucide-react'
import { v1Api } from '../../services/v1Api'
import { resolveAssetUrl } from '../../services/httpClient'
import { useToast } from '../../contexts/ToastContext'
import { useTasks } from '../../contexts/TaskContext'
import { useTheme } from '../../contexts/ThemeContext'
import VaultGraphCanvas from './VaultGraphCanvas'
import VaultNoteWorkspace from './VaultNoteWorkspace'

const GRAPH_MODES = [
  { id: 'all', label: 'All Knowledge' },
  { id: 'skills', label: 'Skills & Roadmap' },
  { id: 'vault', label: 'Vault Notes' },
]

const NOTE_TEMPLATES = [
  {
    id: 'dsa',
    label: 'DSA Problem',
    defaultPath: (ts) => `DSA/Problem_${ts}.md`,
    content: `---\ntags: [dsa, leetcode]\n---\n# Problem Title\n\n- **Pattern:** \n- **Time / Space:** \`O(n)\` / \`O(1)\`\n\n## Intuition\n\n- [ ] Re-solve without hints in 3 days\n`,
  },
  {
    id: 'system',
    label: 'System Design',
    defaultPath: (ts) => `Systems/Design_${ts}.md`,
    content: `---\ntags: [system-design]\n---\n# System Name\n\n## Requirements & Architecture\n\n- [ ] Sketch architecture diagram & paste here\n`,
  },
  {
    id: 'study',
    label: 'Study Log',
    defaultPath: () => `Study/Log_${new Date().toISOString().slice(0, 10)}.md`,
    content: `---\ntags: [study-log]\n---\n# Study Session — ${new Date().toISOString().slice(0, 10)}\n\n## Key Takeaways\n- \n`,
  },
]

const stripFrontmatter = (raw = '') =>
  String(raw).replace(/^---\s*\r?\n[\s\S]*?\r?\n---\s*\r?\n?/, '')

const linkifyWikiLinks = (raw = '') =>
  stripFrontmatter(raw).replace(/\[\[([^\]]+)\]\]/g, (_m, target) => {
    const clean = target.trim()
    return `[ [[${clean}]] ](#vault-wiki:${encodeURIComponent(clean)})`
  })

export const KnowledgeGraphPanel = ({ onOpenSkill }) => {
  const toast = useToast()
  const { tasks = [], refreshTasks } = useTasks()
  const [searchParams, setSearchParams] = useSearchParams()
  const { theme } = useTheme()
  const containerRef = useRef(null)
  const fgRef = useRef(null)
  const fileInputRef = useRef(null)
  const imageUploadRef = useRef(null)
  const editorRef = useRef(null)
  const moreRef = useRef(null)

  const [workspaceTab, setWorkspaceTab] = useState('graph')
  const [graphMode, setGraphMode] = useState('all')
  const [graphData, setGraphData] = useState({ nodes: [], links: [] })
  const [notes, setNotes] = useState([])
  const [search, setSearch] = useState('')
  const [selectedNode, setSelectedNode] = useState(null)
  const [hoveredNodeId, setHoveredNodeId] = useState(null)
  const [activeNote, setActiveNote] = useState(null)
  const [editorView, setEditorView] = useState('preview')
  const [draftPath, setDraftPath] = useState('')
  const [draftContent, setDraftContent] = useState('')
  const [busy, setBusy] = useState(false)
  const [moreOpen, setMoreOpen] = useState(false)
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

  useEffect(() => {
    if (!moreOpen) return
    const onDown = (e) => {
      if (moreRef.current && !moreRef.current.contains(e.target)) setMoreOpen(false)
    }
    document.addEventListener('mousedown', onDown)
    return () => document.removeEventListener('mousedown', onDown)
  }, [moreOpen])

  const openNoteById = async (noteId, switchToNotes = false) => {
    try {
      const detail = await v1Api.getVaultNote(noteId)
      setActiveNote(detail)
      setDraftPath(detail.file_path)
      setDraftContent(detail.content || '')
      setEditorView('preview')
      if (switchToNotes) setWorkspaceTab('notes')
    } catch {
      toast?.error?.('Failed to load note')
    }
  }

  const startNewNoteInFolder = (folderPath, topicTitle = '') => {
    const cleanFolder = (folderPath || 'Study').replace(/^\/+|\/+$/g, '')
    const count = notes.filter((n) => (n.file_path || '').startsWith(`${cleanFolder}/`)).length + 1
    const baseTitle = topicTitle ? `${topicTitle} — Note ${count}` : `Note ${count}`
    setWorkspaceTab('notes')
    setActiveNote({ id: null, title: baseTitle, backlinks: [], tags: [] })
    setDraftPath(`${cleanFolder}/note-${count}.md`)
    setDraftContent(`# ${baseTitle}\n\nPaste study notes, code snippets, or screenshots here...\n`)
    setEditorView('split')
  }

  useEffect(() => {
    const folderParam = searchParams.get('folder')
    const taskIdParam = searchParams.get('taskId')
    if (!folderParam) return
    setWorkspaceTab('notes')
    const cleanFolder = folderParam.replace(/^\/+|\/+$/g, '')
    const match = notes.find((n) => (n.file_path || '').startsWith(`${cleanFolder}/`))
    if (match) {
      openNoteById(match.id, true)
    } else {
      const taskObj = tasks.find((t) => t.id === taskIdParam || t.vault_folder === cleanFolder)
      startNewNoteInFolder(cleanFolder, taskObj?.title)
    }
    setSearchParams({}, { replace: true })
  }, [searchParams, notes.length])

  const fitGraph = () => {
    const fg = fgRef.current
    if (!fg) return
    fg.zoomToFit?.(250, 96)
    setTimeout(() => {
      const currentZoom = fg.zoom?.()
      if (typeof currentZoom === 'number' && currentZoom > 2.0) fg.zoom(2.0, 200)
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

  const handleSaveNote = async () => {
    if (!draftPath.trim()) return
    setBusy(true)
    try {
      const saved = await v1Api.saveVaultNote(draftPath.trim(), draftContent)
      toast?.success?.('Note saved to cloud vault')
      await loadData(graphMode)
      if (saved?.id) await openNoteById(saved.id, true)
      if (editorView === 'edit') setEditorView('preview')
    } catch (err) {
      toast?.error?.(err?.response?.data?.detail || 'Save failed')
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    if (workspaceTab !== 'notes' || editorView === 'preview') return
    const onKeyDown = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault()
        handleSaveNote()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [workspaceTab, editorView, draftPath, draftContent])

  const insertAtCursor = (snippet) => {
    const el = editorRef.current
    if (!el) {
      setDraftContent((prev) => `${prev}${prev.endsWith('\n') || !prev ? '' : '\n'}${snippet}\n`)
      return
    }
    const start = el.selectionStart ?? draftContent.length
    const end = el.selectionEnd ?? draftContent.length
    const next = draftContent.slice(0, start) + snippet + draftContent.slice(end)
    setDraftContent(next)
    requestAnimationFrame(() => {
      el.focus()
      el.setSelectionRange(start + snippet.length, start + snippet.length)
    })
  }

  const handleImageUpload = async (file) => {
    if (!file || !file.type?.startsWith('image/')) return
    setBusy(true)
    try {
      const res = await v1Api.uploadVaultAsset(file)
      insertAtCursor(`![${file.name?.replace(/\.[^.]+$/, '') || 'diagram'}](${res.url})`)
      toast?.success?.('Image uploaded to Cloud Vault')
    } catch (err) {
      toast?.error?.(err?.response?.data?.detail || 'Image upload failed')
    } finally {
      setBusy(false)
    }
  }

  const handleEditorPaste = (e) => {
    const imgItem = Array.from(e.clipboardData?.items || []).find((it) => it.type?.startsWith('image/'))
    if (imgItem) {
      const file = imgItem.getAsFile()
      if (file) {
        e.preventDefault()
        handleImageUpload(file)
      }
    }
  }

  const handleWikiClick = (targetName) => {
    const needle = targetName.trim().toLowerCase()
    const match = notes.find((n) =>
      n.title?.toLowerCase() === needle ||
      n.file_path?.toLowerCase() === needle ||
      n.file_path?.toLowerCase().endsWith(`/${needle}.md`) ||
      n.file_path?.toLowerCase() === `${needle}.md`
    )
    if (match) {
      openNoteById(match.id, true)
      return
    }
    setWorkspaceTab('notes')
    setActiveNote({ id: null, title: targetName, backlinks: [], tags: [] })
    setDraftPath(`Notes/${targetName.replace(/[^a-zA-Z0-9/_-]+/g, '_')}.md`)
    setDraftContent(`# ${targetName}\n\nCreated from wikilink.\n\n- [ ] Write key notes\n`)
    setEditorView('split')
  }

  const handleFolderUpload = async (e) => {
    const files = Array.from(e.target.files || []).filter((f) => f.name.endsWith('.md'))
    if (!files.length) return
    setBusy(true)
    try {
      const payload = await Promise.all(
        files.map(async (f) => ({ file_path: f.webkitRelativePath || f.name, content: await f.text() }))
      )
      const res = await v1Api.syncVaultFiles(payload, false)
      toast?.success?.(`Synced vault: +${res.added} added, ${res.updated} updated`)
      await loadData(graphMode)
    } catch (err) {
      toast?.error?.(err?.response?.data?.detail || 'Vault sync failed')
    } finally {
      setBusy(false)
      e.target.value = ''
    }
  }

  const handleLinkRelated = async () => {
    if (!activeNote?.id) return
    setBusy(true)
    try {
      const res = await v1Api.linkRelatedNotes(activeNote.id)
      const count = res?.added_links?.length || 0
      if (count > 0) {
        toast?.success?.(`Linked ${count} related note${count > 1 ? 's' : ''}: ${res.added_links.join(', ')}`)
        await Promise.all([loadData(graphMode), openNoteById(activeNote.id, true)])
      } else {
        toast?.info?.('No additional related notes found yet')
      }
    } catch {
      toast?.error?.('Could not link related notes')
    } finally {
      setBusy(false)
    }
  }

  const handleExtractTasks = async () => {
    if (!activeNote?.id) return
    try {
      const res = await v1Api.extractNoteTasks(activeNote.id)
      toast?.success?.(`Added ${res.created_count} task(s) to Kanban`)
      if (refreshTasks) await refreshTasks()
    } catch {
      toast?.error?.('Failed to extract tasks')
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
      toast?.success?.('Exported full Knowledge Base (.zip)')
    } catch {
      toast?.error?.('Export failed')
    }
  }

  const handleExportGraphJson = async () => {
    try {
      const fullGraph = await v1Api.getGraph('all')
      const blob = new Blob([JSON.stringify(fullGraph, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'levelup-knowledge-graph.json'
      a.click()
      URL.revokeObjectURL(url)
      toast?.success?.('Exported graph data (.json)')
    } catch {
      toast?.error?.('Graph export failed')
    }
  }

  const handleDeleteNote = async () => {
    if (!activeNote?.id) return
    await v1Api.deleteVaultNote(activeNote.id)
    setActiveNote(null)
    setSelectedNode(null)
    toast?.success?.('Note deleted')
    await loadData(graphMode)
  }

  const startNewNote = (template = null) => {
    const ts = new Date().toISOString().slice(0, 10)
    setWorkspaceTab('notes')
    if (template) {
      setActiveNote({ id: null, title: template.label, backlinks: [], tags: [] })
      setDraftPath(template.defaultPath(ts))
      setDraftContent(template.content)
    } else {
      setActiveNote({ id: null, title: 'New Note', backlinks: [], tags: [] })
      setDraftPath('Study/New_Note.md')
      setDraftContent('# New Study Note\n\nLink concepts with [[SQLAlchemy]] #backend\n- [ ] Practice exercises\n')
    }
    setEditorView('split')
  }

  const handleZoomBy = (factor) => {
    const fg = fgRef.current
    if (!fg) return
    fg.zoom(Math.max(0.4, Math.min(2.5, (fg.zoom?.() || 1) * factor)), 200)
  }

  const groupedNotes = useMemo(() => {
    const groups = {}
    const labelMap = {}
    for (const t of tasks) {
      if (!t.vault_folder) continue
      const folder = t.vault_folder.replace(/^\/+|\/+$/g, '')
      if (!groups[folder]) groups[folder] = []
      labelMap[folder] = t.estimated_minutes ? `${t.title} (${t.estimated_minutes}m)` : t.title
    }
    for (const n of notes) {
      if (!`${n.title} ${n.file_path} ${(n.tags || []).join(' ')}`.toLowerCase().includes(search.toLowerCase())) continue
      const norm = (n.file_path || '').replace(/^\/+/, '')
      const idx = norm.lastIndexOf('/')
      const folder = idx > 0 ? norm.slice(0, idx) : 'General'
      if (!groups[folder]) groups[folder] = []
      groups[folder].push(n)
    }
    return Object.entries(groups)
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([folder, items]) => ({ folder, label: labelMap[folder] || folder, items }))
  }, [notes, search, tasks])

  const renderedMarkdown = useMemo(() => {
    const source = editorView === 'preview' ? (activeNote?.content || activeNote?.excerpt || '') : draftContent
    return linkifyWikiLinks(source)
  }, [activeNote, editorView, draftContent])

  const markdownComponents = useMemo(() => ({
    a: ({ href = '', children, ...props }) => {
      if (href.startsWith('#vault-wiki:')) {
        const target = decodeURIComponent(href.slice('#vault-wiki:'.length))
        return (
          <button
            type="button"
            onClick={() => handleWikiClick(target)}
            className="text-orange-600 dark:text-orange-400 font-semibold underline decoration-dashed underline-offset-2 hover:text-orange-500 cursor-pointer"
          >
            {children}
          </button>
        )
      }
      return <a href={href} target="_blank" rel="noopener noreferrer" {...props}>{children}</a>
    },
    img: ({ src = '', alt = '', ...props }) => (
      <img src={resolveAssetUrl(src)} alt={alt} className="max-w-full rounded-xl border border-border my-2 shadow-2xs" {...props} />
    ),
  }), [notes])

  return (
    <div className="space-y-4">
      <div className="relative z-30 flex flex-wrap items-center justify-between gap-3 card-surface px-3.5 py-2.5">
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="inline-flex p-1 rounded-2xl bg-secondary/90 border border-border gap-1">
            <button
              type="button"
              onClick={() => setWorkspaceTab('graph')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
                workspaceTab === 'graph' ? 'bg-card text-foreground shadow-xs border border-border/60' : 'text-muted-foreground hover:text-foreground'
              }`}
            >
              <Network className="w-3.5 h-3.5 text-orange-500" /> Graph
            </button>
            <button
              type="button"
              onClick={() => {
                setWorkspaceTab('notes')
                if (!activeNote && notes.length > 0) openNoteById(notes[0].id, false)
              }}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
                workspaceTab === 'notes' ? 'bg-card text-foreground shadow-xs border border-border/60' : 'text-muted-foreground hover:text-foreground'
              }`}
            >
              <FileText className="w-3.5 h-3.5 text-indigo-500" /> Notes ({notes.length})
            </button>
          </div>

          {workspaceTab === 'graph' && (
            <select
              aria-label="Filter graph layer"
              value={graphMode}
              onChange={(e) => setGraphMode(e.target.value)}
              className="h-8 px-2.5 rounded-xl text-xs font-semibold bg-secondary/70 border border-border text-foreground outline-none focus:border-orange-500/50 cursor-pointer"
            >
              {GRAPH_MODES.map((m) => (
                <option key={m.id} value={m.id}>{m.label}</option>
              ))}
            </select>
          )}
        </div>

        <div className="flex items-center gap-2">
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
            onClick={() => startNewNote()}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-bold bg-orange-600 hover:bg-orange-700 text-white transition-all shadow-xs active:scale-[0.98]"
          >
            <Plus className="w-3.5 h-3.5" /> New Note
          </button>

          <button
            type="button"
            onClick={handleExportZip}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-secondary/70 hover:bg-secondary border border-border text-foreground transition-colors"
            title="Export whole Knowledge Base (notes, assets, skills, tasks & graph JSON)"
          >
            <Download className="w-3.5 h-3.5 text-orange-500" /> Export
          </button>

          <div className="relative" ref={moreRef}>
            <button
              type="button"
              onClick={() => setMoreOpen((v) => !v)}
              className="p-2 rounded-xl bg-secondary/70 hover:bg-secondary border border-border text-muted-foreground hover:text-foreground transition-colors"
              title="Templates, import & export"
              aria-label="More vault actions"
            >
              <MoreVertical className="w-4 h-4" />
            </button>

            {moreOpen && (
              <div className="absolute right-0 mt-1.5 w-56 rounded-2xl bg-card border border-border shadow-xl p-1.5 z-50 space-y-0.5 text-xs">
                <div className="px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider text-muted-foreground">
                  Quick Templates
                </div>
                {NOTE_TEMPLATES.map((tpl) => (
                  <button
                    key={tpl.id}
                    type="button"
                    onClick={() => { setMoreOpen(false); startNewNote(tpl) }}
                    className="w-full text-left px-2.5 py-1.5 rounded-xl hover:bg-secondary font-medium text-foreground transition-colors"
                  >
                    + {tpl.label}
                  </button>
                ))}
                <div className="h-px bg-border my-1" />
                <div className="px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider text-muted-foreground">
                  Import &amp; Export
                </div>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => { setMoreOpen(false); fileInputRef.current?.click() }}
                  className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-xl hover:bg-secondary font-medium text-foreground transition-colors"
                >
                  <FolderUp className="w-3.5 h-3.5 text-orange-500" /> Import .md Folder
                </button>
                <button
                  type="button"
                  onClick={() => { setMoreOpen(false); handleExportZip() }}
                  className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-xl hover:bg-secondary font-medium text-foreground transition-colors"
                >
                  <Download className="w-3.5 h-3.5 text-indigo-500" /> Export Whole Base (.zip)
                </button>
                <button
                  type="button"
                  onClick={() => { setMoreOpen(false); handleExportGraphJson() }}
                  className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-xl hover:bg-secondary font-medium text-foreground transition-colors"
                >
                  <Download className="w-3.5 h-3.5 text-muted-foreground" /> Export Graph (.json)
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      {workspaceTab === 'graph' ? (
        <VaultGraphCanvas
          containerRef={containerRef}
          fgRef={fgRef}
          dims={dims}
          graphData={graphData}
          isDark={theme === 'dark'}
          selectedNode={selectedNode}
          hoveredNodeId={hoveredNodeId}
          activeNote={activeNote}
          onNodeClick={async (node) => {
            setSelectedNode(node)
            if (node.type === 'note' && node.entity_id) await openNoteById(node.entity_id, false)
            else setActiveNote(null)
          }}
          onNodeHover={(node) => setHoveredNodeId(node?.id || null)}
          onCloseSelected={() => { setSelectedNode(null); setActiveNote(null) }}
          onZoomBy={handleZoomBy}
          onFitGraph={fitGraph}
          onOpenNoteEditor={() => setWorkspaceTab('notes')}
          onOpenBacklink={(id) => openNoteById(id, true)}
          onOpenSkill={onOpenSkill}
          onOpenTaskFolder={(node) => {
            const clean = node.vault_folder.replace(/^\/+|\/+$/g, '')
            const match = notes.find((n) => (n.file_path || '').startsWith(`${clean}/`))
            if (match) openNoteById(match.id, true)
            else startNewNoteInFolder(clean, node.label)
          }}
        />
      ) : (
        <VaultNoteWorkspace
          search={search}
          onSearchChange={setSearch}
          groupedNotes={groupedNotes}
          activeNote={activeNote}
          editorView={editorView}
          onEditorViewChange={setEditorView}
          draftPath={draftPath}
          onDraftPathChange={setDraftPath}
          draftContent={draftContent}
          onDraftContentChange={setDraftContent}
          renderedMarkdown={renderedMarkdown}
          markdownComponents={markdownComponents}
          editorRef={editorRef}
          imageUploadRef={imageUploadRef}
          busy={busy}
          onOpenNote={(id) => openNoteById(id, false)}
          onStartNewInFolder={startNewNoteInFolder}
          onSaveNote={handleSaveNote}
          onDeleteNote={handleDeleteNote}
          onImageUpload={handleImageUpload}
          onEditorPaste={handleEditorPaste}
          onLinkRelated={handleLinkRelated}
          onExtractTasks={handleExtractTasks}
        />
      )}
    </div>
  )
}

export default KnowledgeGraphPanel
