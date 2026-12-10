import React, { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { Award, ExternalLink } from 'lucide-react'
import { Card, CardContent, CardHeader, CardTitle } from '../components/ui/card'
import { v1Api } from '../services/v1Api'

const PublicPortfolio = () => {
  const { username } = useParams()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!username) return
    v1Api
      .getPublicPortfolio(username)
      .then(setData)
      .catch(() => setError('Public portfolio not found.'))
  }, [username])

  if (error) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background p-6">
        <p className="text-muted-foreground">{error}</p>
      </div>
    )
  }

  if (!data) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background p-6">
        <p className="text-muted-foreground">Loading portfolio...</p>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-background py-10 px-4">
      <div className="max-w-4xl mx-auto space-y-6">
        <div className="flex items-center gap-3">
          <Award className="w-7 h-7 text-orange-500" />
          <div>
            <h1 className="text-3xl font-bold">{data.name}</h1>
            <p className="text-sm text-muted-foreground">
              @{data.username} {data.target_role ? `• ${data.target_role}` : ''} • {data.completed_skills}/{data.total_skills} skills completed
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {data.projects.map((p) => (
            <Card key={p.id}>
              <CardHeader>
                <CardTitle className="text-base flex items-center justify-between">
                  <span>{p.title}</span>
                  {p.repo_url && (
                    <a href={p.repo_url} target="_blank" rel="noreferrer" className="text-orange-500">
                      <ExternalLink className="w-4 h-4" />
                    </a>
                  )}
                </CardTitle>
              </CardHeader>
              <CardContent>
                <p className="text-sm text-muted-foreground">{p.summary || 'Verified proof-of-work project.'}</p>
              </CardContent>
            </Card>
          ))}
        </div>
      </div>
    </div>
  )
}

export default PublicPortfolio
