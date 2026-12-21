import React, { Suspense, lazy } from 'react'
import { useNavigate } from 'react-router-dom'
import { AppShell } from '../components/layout/AppShell'

const KnowledgeGraphPanel = lazy(() => import('../components/vault/KnowledgeGraphPanel'))

const KnowledgeGraph = () => {
  const navigate = useNavigate()

  return (
    <AppShell>
      <div className="flex-1 px-4 sm:px-6 lg:px-8 py-4 sm:py-5 max-w-[1600px] mx-auto w-full animate-fade-slide-in space-y-4">
        <header className="space-y-1">
          <p className="text-[10px] font-bold tracking-[0.24em] uppercase text-muted-foreground">
            LEVELUP • CLOUD SECOND BRAIN
          </p>
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-foreground">
              Knowledge <span className="layrs-editorial text-orange-600 dark:text-orange-400">Graph</span> &amp; Vault
            </h1>
            <p className="text-xs sm:text-sm text-muted-foreground">
              Linked skills, roadmaps, and markdown notes—with zero congestion.
            </p>
          </div>
        </header>

        <Suspense
          fallback={
            <div className="h-[calc(100vh-14.5rem)] min-h-[460px] skeleton rounded-3xl" />
          }
        >
          <KnowledgeGraphPanel onOpenSkill={(skillId) => navigate(`/skills/${skillId}`)} />
        </Suspense>
      </div>
    </AppShell>
  )
}

export default KnowledgeGraph
