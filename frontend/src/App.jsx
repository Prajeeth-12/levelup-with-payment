import { Routes, Route, Navigate } from 'react-router-dom'
import { useState, useEffect, lazy, Suspense } from 'react'
import { onAuthStateChanged } from 'firebase/auth'
import { auth, isAuthBypassed, DEV_BYPASS_USER } from './firebase'

const SignIn = lazy(() => import('./components/ui/SignIn'))
const SignUp = lazy(() => import('./components/ui/SignUp'))
const Dashboard = lazy(() => import('./pages/Dashboard'))
const Profile = lazy(() => import('./pages/Profile'))
const ProfileSetup = lazy(() => import('./components/ProfileSetup'))
const SkillDetail = lazy(() => import('./pages/SkillDetail'))
const Portfolio = lazy(() => import('./pages/Portfolio'))
const Tasks = lazy(() => import('./pages/Tasks'))
const PublicPortfolio = lazy(() => import('./pages/PublicPortfolio'))
const Planner = lazy(() => import('./pages/Planner'))
const KnowledgeGraph = lazy(() => import('./pages/KnowledgeGraph'))

function App() {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (isAuthBypassed) {
      setUser(DEV_BYPASS_USER)
      setLoading(false)
      return
    }

    const unsubscribe = onAuthStateChanged(auth, (currentUser) => {
      setUser(currentUser)
      setLoading(false)
    })

    return () => unsubscribe()
  }, [])

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background">
        <div className="flex flex-col items-center gap-4">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div>
          <p className="text-muted-foreground font-medium">Loading...</p>
        </div>
      </div>
    )
  }

  return (
    <Suspense fallback={
      <div className="min-h-screen flex items-center justify-center bg-background">
        <div className="flex flex-col items-center gap-4">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div>
        </div>
      </div>
    }>
      <Routes>
        <Route
          path="/login"
          element={user ? <Navigate to="/dashboard" /> : <SignIn />}
        />
        <Route
          path="/signup"
          element={user ? <Navigate to="/dashboard" /> : <SignUp />}
        />
        <Route
          path="/profile-setup"
          element={user ? <ProfileSetup /> : <Navigate to="/login" />}
        />
        <Route
          path="/profile"
          element={user ? <Profile /> : <Navigate to="/login" />}
        />
        <Route
          path="/dashboard"
          element={user ? <Dashboard /> : <Navigate to="/login" />}
        />
        <Route
          path="/skills"
          element={user ? <Navigate to="/portfolio?tab=skills" replace /> : <Navigate to="/login" />}
        />
        <Route
          path="/skills/:id"
          element={user ? <SkillDetail /> : <Navigate to="/login" />}
        />
        <Route
          path="/graph"
          element={user ? <KnowledgeGraph /> : <Navigate to="/login" />}
        />
        <Route
          path="/portfolio"
          element={user ? <Portfolio /> : <Navigate to="/login" />}
        />
        <Route
          path="/tasks"
          element={user ? <Tasks /> : <Navigate to="/login" />}
        />
        <Route
          path="/planner"
          element={user ? <Planner /> : <Navigate to="/login" />}
        />
        <Route
          path="/goals"
          element={<Navigate to="/skills" replace />}
        />
        <Route
          path="/analytics"
          element={<Navigate to="/dashboard" replace />}
        />
        <Route
          path="/settings"
          element={<Navigate to="/profile?tab=account" replace />}
        />
        <Route
          path="/skill-gap"
          element={<Navigate to="/planner" replace />}
        />
        <Route
          path="/learning-path"
          element={<Navigate to="/planner?tab=path" replace />}
        />
        <Route
          path="/recommend"
          element={<Navigate to="/planner?tab=path" replace />}
        />
        <Route
          path="/recommender"
          element={<Navigate to="/planner?tab=path" replace />}
        />
        <Route
          path="/pricing"
          element={<Navigate to="/dashboard" replace />}
        />
        <Route
          path="/u/:username"
          element={<PublicPortfolio />}
        />
        <Route
          path="/"
          element={<Navigate to={user ? "/dashboard" : "/login"} />}
        />
        <Route
          path="*"
          element={<Navigate to={user ? "/dashboard" : "/login"} replace />}
        />
      </Routes>
    </Suspense>
  )
}

export default App
