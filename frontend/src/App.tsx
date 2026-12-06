import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth'
import Layout from './components/Layout'
import LoginPage from './pages/LoginPage'
import DashboardPage from './pages/DashboardPage'
import ScriptPage from './pages/ScriptPage'
import BoardPage from './pages/BoardPage'
import TakesPage from './pages/TakesPage'
import ExceptionsPage from './pages/ExceptionsPage'
import ReviewPage from './pages/ReviewPage'
import SimulationPage from './pages/SimulationPage'
import AdrPage from './pages/AdrPage'
import type { ReactNode } from 'react'

function RequireAuth({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  if (!user) return <Navigate to="/login" replace />
  return <>{children}</>
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        element={(
          <RequireAuth>
            <Layout />
          </RequireAuth>
        )}
      >
        <Route path="/" element={<DashboardPage />} />
        <Route path="/script" element={<ScriptPage />} />
        <Route path="/board" element={<BoardPage />} />
        <Route path="/takes" element={<TakesPage />} />
        <Route path="/exceptions" element={<ExceptionsPage />} />
        <Route path="/review" element={<ReviewPage />} />
        <Route path="/adr" element={<AdrPage />} />
        <Route path="/simulation" element={<SimulationPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
