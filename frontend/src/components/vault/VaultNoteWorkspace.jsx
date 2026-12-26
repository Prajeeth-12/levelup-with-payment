import React from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import {
  Columns2, ExternalLink, FileText, ImagePlus, Link2, ListTodo, Plus, Save, Search, Sparkles, Trash2,
} from 'lucide-react'

const formatSourceHost = (url) => {
  if (!url || typeof url !== 'string') return null
  try {
    const parsed = new URL(url.trim())
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return null
    return parsed.hostname.replace(/^www\./, '')
  } catch {
    return null
  }
}

export const VaultNoteWorkspace = ({
  search,
  onSearchChange,
  groupedNotes,
  activeNote,
  editorView,
  onEditorViewChange,
  draftPath,
  onDraftPathChange,
  draftSourceUrl,
  onDraftSourceUrlChange,
  draftContent,
  onDraftContentChange,
  renderedMarkdown,
  markdownComponents,
  editorRef,
  imageUploadRef,
  busy,
  onOpenNote,
  onStartNewInFolder,
  onSaveNote,
  onDeleteNote,
  onImageUpload,
  onEditorPaste,
  onLinkRelated,
  onExtractTasks,
}) => (
  <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
    {/* Left Pane: Clean Folder & Note Tree */}
    <div className="lg:col-span-4 xl:col-span-3 card-surface p-4 flex flex-col gap-3 h-[420px] lg:h-[calc(100vh-13.5rem)] lg:min-h-[480px]">
      <div className="relative shrink-0">
        <Search className="w-3.5 h-3.5 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
        <input
          id="vault-note-search"
          name="vault-note-search"
          aria-label="Filter vault notes"
          value={search}
          onChange={(e) => onSearchChange(e.target.value)}
          placeholder="Filter folders & notes..."
          className="w-full h-9 pl-8 pr-3 rounded-xl border border-border bg-secondary/40 text-xs text-foreground placeholder:text-muted-foreground outline-none focus:border-orange-500/50 transition-colors"
        />
      </div>

      <div className="flex-1 min-h-0 overflow-y-auto space-y-3 pr-1">
        {groupedNotes.length === 0 ? (
          <p className="text-xs text-muted-foreground py-8 text-center">
            No notes yet. Click <strong>New Note</strong> or <strong>+</strong> beside any study folder.
          </p>
        ) : (
          groupedNotes.map(({ folder, label, items }) => (
            <div key={folder} className="space-y-1">
              <div className="px-2 flex items-center justify-between gap-1 text-[10px] font-bold uppercase tracking-wider text-muted-foreground">
                <span className="truncate" title={folder}>{label} ({items.length})</span>
                <button
                  type="button"
                  onClick={() => onStartNewInFolder(folder, label !== folder ? label : '')}
                  className="p-0.5 rounded hover:bg-secondary text-orange-600 dark:text-orange-400 shrink-0"
                  title={`Add note in ${folder}`}
                  aria-label={`Add note in ${folder}`}
                >
                  <Plus className="w-3 h-3" />
                </button>
              </div>
              {items.map((n) => (
                <button
                  key={n.id}
                  type="button"
                  onClick={() => onOpenNote(n.id)}
                  className={`w-full text-left px-3 py-2 rounded-xl text-xs flex items-center gap-2 transition-all ${
                    activeNote?.id === n.id
                      ? 'bg-orange-500/12 text-orange-600 dark:text-orange-400 font-bold border border-orange-500/20 shadow-2xs'
                      : 'hover:bg-secondary/80 text-foreground'
                  }`}
                >
                  <FileText className="w-3.5 h-3.5 shrink-0 opacity-75" />
                  <span className="truncate">{n.title}</span>
                </button>
              ))}
            </div>
          ))
        )}
      </div>
    </div>

    {/* Right Pane: Spacious Markdown Reader / Split / Editor */}
    <div className="lg:col-span-8 xl:col-span-9 card-surface p-5 flex flex-col gap-3 h-[500px] lg:h-[calc(100vh-13.5rem)] lg:min-h-[480px]">
      {activeNote ? (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-border shrink-0">
            <div className="min-w-0">
              <span className="text-xs font-bold font-mono text-indigo-500 dark:text-indigo-400 truncate block">
                {activeNote.id ? activeNote.file_path : 'New Cloud Note'}
              </span>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <div className="inline-flex p-0.5 rounded-xl bg-secondary border border-border">
                {[
                  { id: 'preview', label: 'Read' },
                  { id: 'split', label: 'Split', icon: Columns2 },
                  { id: 'edit', label: 'Edit' },
                ].map((mode) => (
                  <button
                    key={mode.id}
                    type="button"
                    onClick={() => onEditorViewChange(mode.id)}
                    className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-bold transition-colors ${
                      editorView === mode.id
                        ? 'bg-card text-foreground shadow-2xs'
                        : 'text-muted-foreground hover:text-foreground'
                    }`}
                  >
                    {mode.icon && <mode.icon className="w-3 h-3" />}
                    {mode.label}
                  </button>
                ))}
              </div>
              {activeNote.id && (
                <button
                  type="button"
                  onClick={onDeleteNote}
                  className="p-1.5 text-destructive hover:bg-destructive/10 rounded-xl transition-colors"
                  title="Delete note"
                  aria-label="Delete note"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              )}
            </div>
          </div>

          {editorView !== 'preview' ? (
            <div className="flex-1 min-h-0 flex flex-col gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <label htmlFor="vault-note-path" className="sr-only">Note file path</label>
                <input
                  id="vault-note-path"
                  name="vault-note-path"
                  value={draftPath}
                  onChange={(e) => onDraftPathChange(e.target.value)}
                  placeholder="Folder/Note.md"
                  className="flex-1 min-w-[200px] h-9 px-3.5 rounded-xl border border-border bg-secondary/40 text-xs font-mono text-foreground outline-none focus:border-orange-500/50 transition-colors"
                />
                <label htmlFor="vault-note-source-url" className="sr-only">Source URL</label>
                <input
                  id="vault-note-source-url"
                  name="vault-note-source-url"
                  type="url"
                  value={draftSourceUrl || ''}
                  onChange={(e) => onDraftSourceUrlChange?.(e.target.value)}
                  placeholder="Source URL (https://... optional)"
                  className="flex-1 min-w-[200px] h-9 px-3.5 rounded-xl border border-border bg-secondary/40 text-xs text-foreground outline-none focus:border-orange-500/50 transition-colors"
                />
                <input
                  ref={imageUploadRef}
                  id="vault-image-upload"
                  name="vault-image-upload"
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={(e) => {
                    if (e.target.files?.[0]) onImageUpload(e.target.files[0])
                    e.target.value = ''
                  }}
                />
                <button
                  type="button"
                  onClick={() => imageUploadRef.current?.click()}
                  disabled={busy}
                  className="inline-flex items-center gap-1.5 px-3 h-9 rounded-xl bg-secondary hover:bg-secondary/80 border border-border text-xs font-semibold transition-colors"
                  title="Upload or paste diagram (Ctrl+V in editor)"
                >
                  <ImagePlus className="w-3.5 h-3.5 text-orange-500" /> Image
                </button>
              </div>

              <div className={`flex-1 min-h-0 grid gap-3 ${editorView === 'split' ? 'grid-cols-1 xl:grid-cols-2' : 'grid-cols-1'}`}>
                <div className="min-h-0 flex flex-col">
                  <label htmlFor="vault-note-editor" className="sr-only">Markdown note content</label>
                  <textarea
                    ref={editorRef}
                    id="vault-note-editor"
                    name="vault-note-editor"
                    value={draftContent}
                    onChange={(e) => onDraftContentChange(e.target.value)}
                    onPaste={onEditorPaste}
                    placeholder="Paste study notes, code snippets, [[WikiLinks]], or screenshots (Ctrl+V)..."
                    className="flex-1 min-h-[260px] w-full p-4 rounded-2xl border border-border bg-secondary/25 text-sm font-mono leading-relaxed text-foreground resize-none outline-none focus:border-orange-500/50 transition-colors"
                  />
                </div>
                {editorView === 'split' && (
                  <div className="min-h-[260px] overflow-y-auto border border-border rounded-2xl p-4 bg-secondary/15">
                    <div className="vault-markdown max-w-3xl">
                      <ReactMarkdown remarkPlugins={[remarkGfm]} components={markdownComponents}>
                        {renderedMarkdown || '*Live preview appears here...*'}
                      </ReactMarkdown>
                    </div>
                  </div>
                )}
              </div>

              <div className="flex items-center justify-between gap-2 shrink-0">
                <span className="text-[11px] text-muted-foreground">
                  Ctrl+S saves note • Ctrl+V pastes images
                </span>
                <button
                  type="button"
                  onClick={onSaveNote}
                  disabled={busy}
                  className="inline-flex items-center gap-1.5 px-5 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-bold transition-all shadow-xs"
                >
                  <Save className="w-3.5 h-3.5" /> Save Note
                </button>
              </div>
            </div>
          ) : (
            <div className="flex-1 min-h-0 flex flex-col gap-3">
              {(formatSourceHost(activeNote.source_url) || activeNote.tags?.length > 0) && (
                <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                  {formatSourceHost(activeNote.source_url) && (
                    <a
                      href={activeNote.source_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      title={activeNote.source_url}
                      className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-indigo-500/10 text-[11px] font-semibold text-indigo-600 dark:text-indigo-400 border border-indigo-500/20 hover:bg-indigo-500/20 transition-colors"
                    >
                      <ExternalLink className="w-3 h-3 shrink-0" />
                      <span>Source: {formatSourceHost(activeNote.source_url)}</span>
                    </a>
                  )}
                  {activeNote.tags?.map((tag) => (
                    <span key={tag} className="px-2.5 py-0.5 rounded-full bg-secondary text-[11px] font-semibold text-muted-foreground border border-border">
                      #{tag}
                    </span>
                  ))}
                </div>
              )}

              <div className="flex-1 min-h-0 overflow-y-auto border border-border rounded-2xl p-5 bg-secondary/15">
                <div className="vault-markdown max-w-3xl">
                  <ReactMarkdown remarkPlugins={[remarkGfm]} components={markdownComponents}>
                    {renderedMarkdown}
                  </ReactMarkdown>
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
                        onClick={() => onOpenNote(b.id)}
                        className="px-2.5 py-1 rounded-lg bg-secondary text-foreground hover:text-orange-500 transition-colors"
                      >
                        [[{b.title}]]
                      </button>
                    ))}
                  </div>
                </div>
              )}

              <div className="flex items-center justify-between gap-2 pt-2 border-t border-border shrink-0">
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={onLinkRelated}
                    disabled={busy || !activeNote.id}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg hover:bg-secondary text-xs font-semibold text-muted-foreground hover:text-foreground transition-colors"
                    title="Find and link related notes across your Vault"
                  >
                    <Sparkles className="w-3.5 h-3.5 text-indigo-500" /> Link Related
                  </button>
                  <button
                    type="button"
                    onClick={onExtractTasks}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg hover:bg-secondary text-xs font-semibold text-muted-foreground hover:text-foreground transition-colors"
                  >
                    <ListTodo className="w-3.5 h-3.5 text-orange-500" /> Extract Tasks
                  </button>
                </div>
              </div>
            </div>
          )}
        </>
      ) : (
        <div className="flex-1 flex flex-col items-center justify-center text-center text-xs text-muted-foreground space-y-2 p-6">
          <FileText className="w-8 h-8 text-orange-500/70" />
          <p className="text-sm font-semibold text-foreground">Select or Create a Note</p>
          <p className="max-w-sm leading-relaxed">
            Pick any study folder on the left or click <strong>New Note</strong> to paste notes with [[wikilinks]].
          </p>
        </div>
      )}
    </div>
  </div>
)

export default VaultNoteWorkspace
