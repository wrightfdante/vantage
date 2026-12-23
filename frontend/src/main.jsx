import React, { Suspense } from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter, Routes, Route, Navigate, useNavigate } from 'react-router-dom'
import { AuthProvider, useAuth } from './AuthContext'
import App from './App'
import LoginPage from './pages/Login'

const CountryPage = React.lazy(() => import('./pages/Country'))
const ActorsPage = React.lazy(() => import('./pages/Actors'))
const LeaderPage = React.lazy(() => import('./pages/Leader'))
const ConflictsPage = React.lazy(() => import('./pages/Conflicts'))
const CyberPage = React.lazy(() => import('./pages/Cyber'))
const IntelPage = React.lazy(() => import('./pages/Intel'))
const ExplorePage = React.lazy(() => import('./pages/Explore'))
const AnalysisPage = React.lazy(() => import('./pages/Analysis'))
const MarketsPage = React.lazy(() => import('./pages/Markets'))
const SettingsPage = React.lazy(() => import('./pages/Settings'))

function RequireAuth({ children }) {
  const { user, loading } = useAuth()
  if (loading) return null
  if (!user) return <Navigate to="/login" replace />
  return children
}

class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false, error: null }
  }
  static getDerivedStateFromError(error) {
    return { hasError: true, error }
  }
  render() {
    if (this.state.hasError) {
      return React.createElement(ErrorFallback, {
        error: this.state.error,
        onReset: () => this.setState({ hasError: false, error: null }),
      })
    }
    return this.props.children
  }
}

function ErrorFallback({ error, onReset }) {
  const navigate = useNavigate()
  return (
    <div style={{ padding: '60px 40px', fontFamily: "'Inter', sans-serif", color: '#4a5568', maxWidth: '600px', margin: '0 auto' }}>
      <div style={{ fontSize: '12px', fontWeight: '700', color: '#c53030', textTransform: 'uppercase', letterSpacing: '2px', marginBottom: '12px' }}>
        PAGE ERROR
      </div>
      <div style={{ fontSize: '14px', marginBottom: '20px', lineHeight: '1.5' }}>
        Something went wrong rendering this page.
      </div>
      <pre style={{ background: '#f7fafc', border: '1px solid #e2e8f0', borderRadius: '4px', padding: '12px', fontSize: '11px', overflow: 'auto', marginBottom: '20px', color: '#c53030' }}>
        {error?.message || 'Unknown error'}
      </pre>
      <div style={{ display: 'flex', gap: '8px' }}>
        <button onClick={() => { onReset(); navigate('/') }} style={{
          background: '#2b6cb0', color: '#fff', border: 'none', padding: '8px 16px',
          borderRadius: '4px', cursor: 'pointer', fontSize: '12px', fontWeight: '600',
        }}>DASHBOARD</button>
        <button onClick={() => { onReset(); window.location.reload() }} style={{
          background: '#f7fafc', color: '#4a5568', border: '1px solid #e2e8f0', padding: '8px 16px',
          borderRadius: '4px', cursor: 'pointer', fontSize: '12px', fontWeight: '600',
        }}>RELOAD PAGE</button>
      </div>
    </div>
  )
}

ReactDOM.createRoot(document.getElementById('root')).render(
  <BrowserRouter>
    <AuthProvider>
      <ErrorBoundary>
        <Suspense fallback={<div style={{ padding: '60px 40px', fontFamily: "'Inter', sans-serif", color: '#718096', fontSize: '13px' }}>Loading…</div>}>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/" element={<RequireAuth><App /></RequireAuth>} />
            <Route path="/country/:code" element={<RequireAuth><CountryPage /></RequireAuth>} />
            <Route path="/actors" element={<RequireAuth><ActorsPage /></RequireAuth>} />
            <Route path="/leader/:id" element={<RequireAuth><LeaderPage /></RequireAuth>} />
            <Route path="/conflicts" element={<RequireAuth><ConflictsPage /></RequireAuth>} />
            <Route path="/cyber" element={<RequireAuth><CyberPage /></RequireAuth>} />
            <Route path="/intel" element={<RequireAuth><IntelPage /></RequireAuth>} />
            <Route path="/explore" element={<RequireAuth><ExplorePage /></RequireAuth>} />
            <Route path="/markets" element={<RequireAuth><MarketsPage /></RequireAuth>} />
            <Route path="/analysis" element={<RequireAuth><AnalysisPage /></RequireAuth>} />
            <Route path="/settings" element={<RequireAuth><SettingsPage /></RequireAuth>} />
          </Routes>
        </Suspense>
      </ErrorBoundary>
    </AuthProvider>
  </BrowserRouter>
)
