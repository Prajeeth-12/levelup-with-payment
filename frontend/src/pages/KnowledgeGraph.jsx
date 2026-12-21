import React, { Suspense, lazy } from 'react'
import { useNavigate } from 'react-router-dom'
import { AppShell } from '../components/layout/AppShell'
import { PageHeader } from '../components/ui/PageHeader'

const KnowledgeGraphPanel = lazy(() => import('../components/vault/KnowledgeGraphPanel'))

const KnowledgeGraph = () => {
  const navigate = useNavigate()

  return (
    <AppShell>
      <div className="page-container animate-fade-slide-in space-y-6">
        <PageHeader
          eyebrow="LEVELUP • KNOWLEDGE GRAPH"
          title="Knowledge Graph & Cloud Vault"
          subtitle="Explore your linked skills, roadmaps, and markdown notes, extract Kanban tasks, and quiz from your vault."
        />

        <Suspense
          fallback={
            <div className="py-20 text-center text-xs text-muted-foreground">
              Loading Knowledge Graph...
            </div>
          }
        >
          <KnowledgeGraphPanel onOpenSkill={(skillId) => navigate(`/skills/${skillId}`)} />
        </Suspense>
      </div>
    </AppShell>
  )
}

export default KnowledgeGraph
