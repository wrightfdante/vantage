import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter, Routes, Route, useNavigate } from 'react-router-dom'
import App from './App'
import CountryPage from './pages/Country'
import ActorsPage from './pages/Actors'
import LeaderPage from './pages/Leader'
import ConflictsPage from './pages/Conflicts'
import CyberPage from './pages/Cyber'
import IntelPage from './pages/Intel'
import ExplorePage from './pages/Explore'
import AnalysisPage from './pages/Analysis'
import MarketsPage from './pages/Markets'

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
    <ErrorBoundary>
      <Routes>
        <Route path="/" element={<App />} />
        <Route path="/country/:code" element={<CountryPage />} />
        <Route path="/actors" element={<ActorsPage />} />
        <Route path="/leader/:id" element={<LeaderPage />} />
        <Route path="/conflicts" element={<ConflictsPage />} />
        <Route path="/cyber" element={<CyberPage />} />
        <Route path="/intel" element={<IntelPage />} />
        <Route path="/explore" element={<ExplorePage />} />
        <Route path="/markets" element={<MarketsPage />} />
        <Route path="/analysis" element={<AnalysisPage />} />
      </Routes>
    </ErrorBoundary>
  </BrowserRouter>
)
