import React from 'react'
import { useSearchParams } from 'react-router-dom'
import { Compass, Zap } from 'lucide-react'
import { AppShell } from '../components/layout/AppShell'
import SkillGapAnalyzer from './SkillGapAnalyzer'
import LearningRecommender from './LearningRecommender'

const Planner = () => {
  const [searchParams, setSearchParams] = useSearchParams()
  const activeTab = searchParams.get('tab') === 'path' ? 'path' : 'gap'

  const setTab = (tab) => {
    const next = new URLSearchParams(searchParams)
    if (tab === 'path') {
      next.set('tab', 'path')
    } else {
      next.delete('tab')
    }
    setSearchParams(next, { replace: true })
  }

  return (
    <AppShell>
      <div className="page-container !pb-0 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div className="inline-flex p-1 rounded-2xl bg-secondary/80 border border-border gap-1 w-fit">
          <button
            type="button"
            onClick={() => setTab('gap')}
            className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-bold transition-all ${
              activeTab === 'gap'
                ? 'bg-card text-foreground shadow-2xs border border-border'
                : 'text-muted-foreground hover:text-foreground'
            }`}
          >
            <Zap className="w-3.5 h-3.5 text-orange-500" />
            <span>JD Skill Gap Analyzer</span>
          </button>
          <button
            type="button"
            onClick={() => setTab('path')}
            className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-bold transition-all ${
              activeTab === 'path'
                ? 'bg-card text-foreground shadow-2xs border border-border'
                : 'text-muted-foreground hover:text-foreground'
            }`}
          >
            <Compass className="w-3.5 h-3.5 text-orange-500" />
            <span>AI Study Path & Drills</span>
          </button>
        </div>
      </div>

      {activeTab === 'path' ? <LearningRecommender embedded /> : <SkillGapAnalyzer embedded />}
    </AppShell>
  )
}

export default Planner
