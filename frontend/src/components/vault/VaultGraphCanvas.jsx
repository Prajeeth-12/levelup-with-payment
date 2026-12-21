import React from 'react'
import ForceGraph2D from 'react-force-graph-2d'
import { ArrowRight, BookOpen, Link2, Maximize2, X, ZoomIn, ZoomOut } from 'lucide-react'

const stripFrontmatter = (raw = '') =>
  String(raw).replace(/^---\s*\r?\n[\s\S]*?\r?\n---\s*\r?\n?/, '')

export const VaultGraphCanvas = ({
  containerRef,
  fgRef,
  dims,
  graphData,
  isDark,
  selectedNode,
  hoveredNodeId,
  activeNote,
  onNodeClick,
  onNodeHover,
  onCloseSelected,
  onZoomBy,
  onFitGraph,
  onOpenNoteEditor,
  onOpenBacklink,
  onOpenSkill,
  onOpenTaskFolder,
}) => (
  <div
    ref={containerRef}
    className="card-surface vault-canvas-bg overflow-hidden relative w-full min-w-0 h-[calc(100vh-13.5rem)] min-h-[480px]"
  >
    <div className="absolute top-3.5 left-3.5 z-10 flex flex-wrap items-center gap-3 px-3 py-1.5 rounded-full bg-card/85 backdrop-blur-md border border-border shadow-xs text-[11px] font-semibold text-muted-foreground pointer-events-none">
      <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-indigo-500" /> Notes</span>
      <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-amber-500" /> Tasks</span>
      <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-emerald-500" /> Mastered</span>
      <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-orange-500" /> In Progress</span>
    </div>

    {graphData.nodes.length > 0 && (
      <div className="absolute bottom-3.5 left-3.5 z-10 inline-flex items-center gap-1 p-1 rounded-2xl bg-card/85 backdrop-blur-md border border-border shadow-sm">
        <button
          type="button"
          onClick={() => onZoomBy(1.25)}
          className="p-1.5 rounded-xl text-muted-foreground hover:text-foreground hover:bg-secondary transition-colors"
          title="Zoom in"
          aria-label="Zoom in"
        >
          <ZoomIn className="w-3.5 h-3.5" />
        </button>
        <button
          type="button"
          onClick={() => onZoomBy(0.8)}
          className="p-1.5 rounded-xl text-muted-foreground hover:text-foreground hover:bg-secondary transition-colors"
          title="Zoom out"
          aria-label="Zoom out"
        >
          <ZoomOut className="w-3.5 h-3.5" />
        </button>
        <button
          type="button"
          onClick={onFitGraph}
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
          Add a skill, adopt a roadmap, or switch to Notes to create your first markdown note.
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
          onEngineStop={onFitGraph}
          nodeLabel={(n) => `${n.label} (${n.type}${n.progress != null ? ` • ${n.progress}%` : ''})`}
          linkColor={() => (isDark ? 'rgba(148,163,184,0.32)' : 'rgba(100,116,139,0.32)')}
          linkDirectionalArrowLength={4}
          linkDirectionalArrowRelPos={1}
          onNodeClick={onNodeClick}
          onNodeHover={onNodeHover}
          nodeCanvasObject={(node, ctx, globalScale) => {
            const isFocus = node.id === hoveredNodeId || node.id === selectedNode?.id
            const radius = Math.sqrt(Math.max(1, node.val || 5)) * 4.5
            const fill = isFocus ? '#ea580c' : node.color || '#6366f1'

            if (isFocus) {
              ctx.beginPath()
              ctx.arc(node.x, node.y, radius + 4 / globalScale, 0, 2 * Math.PI)
              ctx.fillStyle = 'rgba(234, 88, 12, 0.18)'
              ctx.fill()
            }

            ctx.beginPath()
            ctx.arc(node.x, node.y, radius, 0, 2 * Math.PI)
            ctx.fillStyle = fill
            ctx.fill()
            ctx.lineWidth = 1.5 / globalScale
            ctx.strokeStyle = isDark ? 'rgba(15,23,42,0.8)' : 'rgba(255,255,255,0.9)'
            ctx.stroke()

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

    {selectedNode && (
      <div className="absolute top-3.5 right-3.5 bottom-3.5 w-80 max-w-[calc(100%-1.75rem)] z-20 card-surface p-4 flex flex-col gap-3 shadow-xl bg-card/92 backdrop-blur-xl">
        <div className="flex items-center justify-between pb-2 border-b border-border shrink-0">
          <span className="text-[10px] font-bold uppercase tracking-[0.18em] text-orange-500">
            {selectedNode.type}
          </span>
          <button
            type="button"
            onClick={onCloseSelected}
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
                        onClick={() => onOpenBacklink(b.id)}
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
              onClick={onOpenNoteEditor}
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
          {selectedNode.type === 'task' && selectedNode.vault_folder && (
            <button
              type="button"
              onClick={() => onOpenTaskFolder(selectedNode)}
              className="flex-1 inline-flex items-center justify-center gap-1.5 py-2.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-bold transition-all shadow-xs"
            >
              <span>Open Study Folder</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>
    )}
  </div>
)

export default VaultGraphCanvas
