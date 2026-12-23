import { useState, useEffect, useRef, type ReactNode } from 'react'
import type { Report, PersonaId, JobRequest } from './types'
import { PERSONAS } from './types'
import * as api from './api/jobsApi'

type Screen = 'new' | 'status' | 'report'

const Ico = {
  test: <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" /></svg>,
  status: <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" /></svg>,
  report: <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" /></svg>,
  bulb: <svg className="w-4 h-4 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" /></svg>,
  play: <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 24 24"><path d="M8 5v14l11-7z" /></svg>,
  pause: <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 24 24"><path d="M6 19h4V5H6v14zm8-14v14h4V5h-4z" /></svg>,
}

const SCREENS: { id: Screen; label: string; icon: ReactNode }[] = [
  { id: 'new', label: 'New Test', icon: Ico.test },
  { id: 'status', label: 'Status & History', icon: Ico.status },
  { id: 'report', label: 'Friction Report', icon: Ico.report },
]

const DEFAULT_PERSONAS: PersonaId[] = [
  'non_tech_user',
  'impatient_mobile_shopper',
  'skeptical_buyer',
  'bargain_hunter',
]

export default function App() {
  const [screen, setScreen] = useState<Screen>('new')
  const [url, setUrl] = useState('https://cloudshop-demo.vercel.app')
  const [goal, setGoal] = useState('מצא מוצר מתחת ל-100 ש"ח והגע למסך התשלום')
  const [viewport, setViewport] = useState<'desktop' | 'mobile'>('desktop')
  const [selected, setSelected] = useState<PersonaId[]>(['non_tech_user'])
  const [reports, setReports] = useState<Report[]>([])
  const [activePersona, setActivePersona] = useState<PersonaId>('non_tech_user')
  const [polling, setPolling] = useState(false)
  const [progress, setProgress] = useState(0)
  const [severityFilter, setSeverityFilter] = useState<'ALL' | 'HIGH' | 'MEDIUM' | 'LOW'>('ALL')
  const [playing, setPlaying] = useState(false)
  const [replayIndex, setReplayIndex] = useState(0)
  const timerRef = useRef<number | null>(null)

  useEffect(() => {
    let cancelled = false
    api
      .pollReports('demo1', DEFAULT_PERSONAS)
      .then((initial) => {
        if (!cancelled) {
          setReports((prev) => (prev.length === 0 ? initial : prev))
        }
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [])

  const severityPill = (s: string) =>
    s === 'HIGH'
      ? 'bg-red-100 text-red-700'
      : s === 'MEDIUM'
      ? 'bg-amber-100 text-amber-700'
      : 'bg-slate-100 text-slate-700'

  const toggle = (id: PersonaId) =>
    setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]))

  const loadDemo = () => {
    setUrl('https://cloudshop-demo.vercel.app')
    setGoal('מצא מוצר מתחת ל-100 ש"ח והגע למסך התשלום')
    setViewport('desktop')
    setSelected(DEFAULT_PERSONAS)
  }

  const submit = async () => {
    if (selected.length === 0 || polling) return
    const req: JobRequest = { url, goal, viewport, personas: selected }
    await api.submitJob(req)
    setScreen('status')
    setPolling(true)
    setProgress(0)
    const t = window.setInterval(() => setProgress((p) => Math.min(p + 5, 95)), 150)
    const r = await api.pollReports('demo1', selected)
    window.clearInterval(t)
    setProgress(100)
    setReports(r)
    setPolling(false)
    setActivePersona(selected[0])
    setReplayIndex(0)
    setScreen('report')
  }

  const statusBadge = (s: string) =>
    s === 'COMPLETED'
      ? 'bg-emerald-100 text-emerald-700'
      : s === 'FAILED'
      ? 'bg-rose-100 text-rose-700'
      : 'bg-amber-100 text-amber-700'

  const activeReport =
    reports.find((r) => r.personaId === activePersona) ?? reports[0]

  const activeSummary =
    activeReport &&
    'summary' in activeReport &&
    typeof (activeReport as { summary?: unknown }).summary === 'string'
      ? (activeReport as { summary?: string }).summary
      : undefined

  const replayStep = activeReport?.steps[replayIndex]
  const severityCounts = activeReport
    ? activeReport.steps.reduce<Record<string, number>>((acc, st) => {
        acc[st.frictionSeverity] = (acc[st.frictionSeverity] || 0) + 1
        return acc
      }, {})
    : {}

  const score = activeReport?.uxScore ?? 0
  const circumference = 2 * Math.PI * 42
  const offset = circumference - (score / 100) * circumference

  const filteredSteps = activeReport
    ? severityFilter === 'ALL'
      ? activeReport.steps
      : activeReport.steps.filter((s) => s.frictionSeverity === severityFilter)
    : []

  useEffect(() => {
    setReplayIndex(0)
    setPlaying(false)
  }, [activePersona])

  useEffect(() => {
    if (playing && activeReport && activeReport.steps.length > 0) {
      timerRef.current = window.setInterval(() => {
        setReplayIndex((i) => (i + 1) % activeReport.steps.length)
      }, 1500)
    }
    return () => {
      if (timerRef.current) window.clearInterval(timerRef.current)
    }
  }, [playing, activeReport])

  const totalAudits = reports.length
  const avgScore = reports.length
    ? Math.round(reports.reduce((a, r) => a + r.uxScore, 0) / reports.length)
    : 0
  const frictionIssues = reports.reduce((a, r) => a + r.steps.length, 0)
  const activeAgents = polling ? selected.length : 0

  const availablePersonas: PersonaId[] =
    reports.length > 0
      ? reports.map((r) => r.personaId as PersonaId)
      : DEFAULT_PERSONAS

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="sticky top-0 z-10 bg-white/90 backdrop-blur-md border-b border-slate-200/80">
        <div className="max-w-6xl mx-auto px-6 py-4 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 whitespace-nowrap">
            <div className="w-9 h-9 rounded-lg bg-indigo-600 text-white flex items-center justify-center font-bold">C9</div>
            <div>
              <div className="font-semibold text-slate-900">CloudNine UX</div>
              <div className="text-xs text-slate-500">AI Usability Lab</div>
            </div>
          </div>
          <nav className="flex gap-1 whitespace-nowrap">
            {SCREENS.map((s) => (
              <button
                key={s.id}
                onClick={() => setScreen(s.id)}
                className={`px-4 py-2 rounded-lg text-sm font-medium flex items-center gap-2 whitespace-nowrap ${
                  screen === s.id ? 'bg-indigo-50 text-indigo-700' : 'text-slate-600 hover:bg-slate-100'
                }`}
              >
                {s.icon} {s.label}
              </button>
            ))}
          </nav>
          <div className="flex gap-2 whitespace-nowrap">
            <span className="text-xs px-3 py-1 rounded-full bg-slate-100 text-slate-600 border border-slate-200">Workspace: Demo</span>
            <span className="text-xs px-3 py-1 rounded-full bg-slate-100 text-slate-600 border border-slate-200">Mock Data Mode</span>
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-6 py-8">
        {screen === 'new' && (
          <div className="grid lg:grid-cols-12 gap-6">
            <div className="lg:col-span-7 bg-white rounded-2xl border border-slate-200/80 shadow-sm p-8">
              <div className="flex items-center justify-between mb-6">
                <div>
                  <h1 className="text-2xl font-bold text-slate-900">New Test</h1>
                  <p className="text-sm text-slate-500">Configure a usability run</p>
                </div>
                <button
                  onClick={loadDemo}
                  className="px-3 py-1.5 text-sm bg-indigo-50 text-indigo-700 rounded-lg border border-indigo-200 hover:bg-indigo-100"
                >
                  Load CloudShop Demo
                </button>
              </div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Target URL</label>
              <input
                className="w-full border border-slate-300 rounded-lg p-3 mb-2 focus:ring-2 focus:ring-indigo-500 focus:outline-none"
                placeholder="https://example.com"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
              />
              <p className="text-xs text-slate-400 mb-4">The site personas will browse.</p>
              <label className="block text-sm font-medium text-slate-700 mb-1">Test Goal</label>
              <textarea
                dir="auto"
                className="w-full border border-slate-300 rounded-lg p-3 mb-2 focus:ring-2 focus:ring-indigo-500 focus:outline-none"
                placeholder="e.g. find product under 100 and reach checkout"
                value={goal}
                onChange={(e) => setGoal(e.target.value)}
              />
              <p className="text-xs text-slate-400 mb-4">Describe the task for personas.</p>

              <label className="block text-sm font-medium text-slate-700 mb-2">Viewport</label>
              <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-1 mb-4">
                {(['desktop', 'mobile'] as const).map((v) => (
                  <button
                    key={v}
                    onClick={() => setViewport(v)}
                    className={`px-4 py-1.5 rounded-md text-sm font-medium capitalize ${
                      viewport === v ? 'bg-white shadow-sm text-indigo-700' : 'text-slate-600'
                    }`}
                  >
                    {v}
                  </button>
                ))}
              </div>

              <label className="block text-sm font-medium text-slate-700 mb-2">Personas</label>
              <div className="grid gap-3 mb-6">
                {PERSONAS.map((p) => (
                  <button
                    key={p.id}
                    onClick={() => toggle(p.id)}
                    className={`text-left border rounded-xl p-4 transition ${
                      selected.includes(p.id)
                        ? 'border-indigo-600 bg-indigo-50/40 ring-1 ring-indigo-600'
                        : 'border-slate-200 hover:border-slate-300'
                    }`}
                  >
                    <div className="flex items-center gap-3">
                      <div className="w-10 h-10 rounded-full bg-indigo-100 text-indigo-700 flex items-center justify-center font-bold">
                        {p.name[0]}
                      </div>
                      <div>
                        <div className="font-semibold text-slate-900">{p.name}</div>
                        <div className="text-sm text-slate-500">{p.description}</div>
                      </div>
                    </div>
                    <div className="mt-2 flex gap-2">
                      <span className="text-xs px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">behavioral</span>
                    </div>
                  </button>
                ))}
              </div>

              <button
                onClick={submit}
                disabled={selected.length === 0 || polling}
                className="w-full py-3 bg-indigo-600 text-white rounded-xl font-semibold hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {polling ? 'Running Audit...' : 'Run Test'}
              </button>
            </div>

            <div className="lg:col-span-5 bg-white rounded-2xl border border-slate-200/80 shadow-sm p-8 h-fit">
              <h2 className="text-lg font-bold text-slate-900 mb-4">Run Blueprint & Persona Roster</h2>
              <div className="space-y-3 text-sm">
                <div>
                  <div className="text-slate-500">URL</div>
                  <div className="font-medium text-slate-800 break-all" dir="auto">{url || '—'}</div>
                </div>
                <div>
                  <div className="text-slate-500">Viewport</div>
                  <div className="font-medium text-slate-800 capitalize">{viewport}</div>
                </div>
                <div>
                  <div className="text-slate-500 mb-1">Selected Personas</div>
                  <div className="flex flex-wrap gap-2">
                    {selected.map((p) => (
                      <span key={p} className="text-xs px-2 py-1 rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200">
                        {p}
                      </span>
                    ))}
                    {selected.length === 0 && <span className="text-slate-400">None</span>}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Goal</div>
                  <div className="font-medium text-slate-800" dir="auto">{goal || '—'}</div>
                </div>
              </div>
            </div>
          </div>
        )}

        {screen === 'status' && (
          <div>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
              {[
                { label: 'Total Audits', value: totalAudits },
                { label: 'Avg UX Score', value: avgScore },
                { label: 'Friction Issues', value: frictionIssues },
                { label: 'Active Agents', value: activeAgents },
              ].map((k) => (
                <div key={k.label} className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-4">
                  <div className="text-xs text-slate-500 uppercase">{k.label}</div>
                  <div className="text-2xl font-bold text-slate-900">{k.value}</div>
                </div>
              ))}
            </div>
            <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-8">
              <h1 className="text-2xl font-bold text-slate-900 mb-4">Status & History</h1>
              {polling && (
                <div className="mb-6">
                  <div className="flex justify-between text-sm mb-2">
                    <span className="font-medium text-slate-700">Running personas…</span>
                    <span className="text-slate-500">{progress}%</span>
                  </div>
                  <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
                    <div className="h-full bg-indigo-600 transition-all" style={{ width: `${progress}%` }} />
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3 mt-4">
                    {selected.map((p) => (
                      <div key={p} className="border border-slate-200 rounded-xl p-4">
                        <div className="font-medium text-slate-800">{p}</div>
                        <div className="text-xs text-amber-600 mt-1 whitespace-nowrap">RUNNING</div>
                        <div className="mt-2 h-1.5 bg-slate-100 rounded-full overflow-hidden">
                          <div className="h-full bg-amber-500 transition-all" style={{ width: `${progress}%` }} />
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead>
                    <tr className="text-left text-xs text-slate-500 uppercase border-b border-slate-200">
                      <th className="py-2">Job ID</th>
                      <th className="py-2">Persona</th>
                      <th className="py-2">Target URL</th>
                      <th className="py-2">Viewport</th>
                      <th className="py-2">UX Score</th>
                      <th className="py-2">Status</th>
                      <th className="py-2">Timestamp</th>
                      <th className="py-2"></th>
                    </tr>
                  </thead>
                  <tbody>
                    {reports.map((r) => (
                      <tr key={`${r.jobId}-${r.personaId}`} className="border-b border-slate-100 hover:bg-slate-50">
                        <td className="py-3 font-mono text-sm text-slate-700">{r.jobId}</td>
                        <td className="py-3 text-slate-800">{r.personaId}</td>
                        <td className="py-3 text-slate-600 text-sm truncate max-w-[180px]">{url || '—'}</td>
                        <td className="py-3 text-slate-600 capitalize">{viewport}</td>
                        <td className="py-3 font-bold text-indigo-600">{r.uxScore}</td>
                        <td className="py-3">
                          <span className={`text-xs px-2 py-1 rounded-full font-medium whitespace-nowrap ${statusBadge(r.status)}`}>
                            {r.status}
                          </span>
                        </td>
                        <td className="py-3 text-slate-500 text-xs">{new Date().toLocaleString()}</td>
                        <td className="py-3 text-right">
                          <button
                            onClick={() => {
                              setActivePersona(r.personaId as PersonaId)
                              setScreen('report')
                            }}
                            className="text-indigo-600 text-sm font-medium hover:underline whitespace-nowrap"
                          >
                            Inspect Report
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {screen === 'report' && (
          <div>
            <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6 mb-6">
              <div className="flex items-center justify-between flex-wrap gap-4">
                <div className="flex items-center gap-4">
                  <svg width="100" height="100" viewBox="0 0 100 100">
                    <circle cx="50" cy="50" r="42" stroke="#e2e8f0" strokeWidth="8" fill="none" />
                    <circle
                      cx="50"
                      cy="50"
                      r="42"
                      stroke="#4f46e5"
                      strokeWidth="8"
                      fill="none"
                      strokeDasharray={circumference}
                      strokeDashoffset={offset}
                      strokeLinecap="round"
                      transform="rotate(-90 50 50)"
                    />
                    <text x="50" y="54" textAnchor="middle" className="text-xl font-bold" fill="#1e293b">
                      {score}
                    </text>
                  </svg>
                  <div>
                    <div className="text-sm text-slate-500">Weighted UX Score</div>
                    <div className={`text-lg font-bold ${score >= 70 ? 'text-emerald-600' : score >= 40 ? 'text-amber-600' : 'text-rose-600'}`}>
                      {score >= 70 ? 'Good' : score >= 40 ? 'Needs Work' : 'Poor'}
                    </div>
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  {(['ALL', 'HIGH', 'MEDIUM', 'LOW'] as const).map((sev) => (
                    <button
                      key={sev}
                      onClick={() => setSeverityFilter(sev)}
                      className={`text-xs px-3 py-1.5 rounded-full font-medium border whitespace-nowrap ${
                        severityFilter === sev
                          ? 'bg-indigo-600 text-white border-indigo-600'
                          : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                      }`}
                    >
                      {sev} {sev !== 'ALL' ? severityCounts[sev] || 0 : activeReport?.steps.length || 0}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {activeSummary && (
              <div className="bg-indigo-50 border border-indigo-100 rounded-2xl p-4 mb-6 text-slate-800" dir="auto">
                <div className="text-xs font-semibold text-indigo-700 mb-1">AI Executive Summary</div>
                {activeSummary}
              </div>
            )}

            <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6 mb-6">
              <div className="inline-flex flex-wrap rounded-lg border border-slate-200 bg-slate-100 p-1 mb-4">
                {availablePersonas.map((p) => (
                  <button
                    key={p}
                    onClick={() => setActivePersona(p)}
                    className={`px-4 py-1.5 rounded-md text-sm font-medium whitespace-nowrap ${
                      activePersona === p ? 'bg-white shadow-sm text-indigo-700' : 'text-slate-600'
                    }`}
                  >
                    {p}
                  </button>
                ))}
              </div>

              {/* Replay player */}
              <div className="bg-slate-900 rounded-xl overflow-hidden mb-6">
                <div className="flex items-center gap-2 px-3 py-2 bg-slate-800">
                  <div className="w-3 h-3 rounded-full bg-red-500" />
                  <div className="w-3 h-3 rounded-full bg-yellow-500" />
                  <div className="w-3 h-3 rounded-full bg-green-500" />
                  <div className="flex-1 mx-3 bg-slate-700 rounded px-3 py-1 text-xs text-slate-300 truncate">
                    {url || 'https://cloudshop-demo.vercel.app'}
                  </div>
                </div>
                <div className="aspect-video relative overflow-hidden bg-slate-900">
                  <div className="absolute inset-0 p-4 flex flex-col">
                    <div className="flex-1 relative bg-slate-800 rounded-lg overflow-hidden">
                      <div className="absolute inset-0 grid grid-cols-3 gap-1 p-2">
                        <div className="bg-slate-700 rounded" />
                        <div className="bg-slate-700 rounded col-span-2" />
                        <div className="bg-slate-700 rounded" />
                        <div className="bg-slate-700 rounded" />
                        <div className="bg-slate-700 rounded" />
                      </div>
                      <div
                        className="absolute border-2 border-red-500 bg-red-500/10 rounded transition-all"
                        style={{
                          left: `${10 + (replayIndex % 3) * 28}%`,
                          top: `${18 + (replayIndex % 2) * 35}%`,
                          width: '30%',
                          height: '25%',
                        }}
                      />
                      {replayStep && (
                        <span className="absolute top-2 right-2 text-[10px] bg-black/60 text-white px-1.5 py-0.5 rounded">
                          {replayStep.screenshotKey}
                        </span>
                      )}
                      {replayStep && (
                        <span className="absolute top-2 left-2 text-[10px] bg-indigo-600 text-white px-1.5 py-0.5 rounded">
                          {replayStep.action.type}{' '}
                          {replayStep.action.elementId != null ? `#${replayStep.action.elementId}` : ''}
                        </span>
                      )}
                    </div>
                    {replayStep && (
                      <div className="mt-2 bg-black/50 text-white text-xs px-3 py-2 rounded" dir="auto">
                        {replayStep.thought}
                      </div>
                    )}
                  </div>
                </div>
                <div className="px-3 py-2 bg-slate-800 flex items-center gap-3">
                  <button
                    onClick={() => setPlaying((p) => !p)}
                    className="text-white hover:text-indigo-300"
                  >
                    {playing ? Ico.pause : Ico.play}
                  </button>
                  <div className="flex-1 h-1.5 bg-slate-700 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-indigo-500 transition-all"
                      style={{ width: `${(replayIndex + 1) * 100 / (reports.length > 0 ? reports.length : 3)}%` }}
                    />
                  </div>
                </div>
              </div>
            </div>

            <div className="space-y-4">
              <h2 className="text-lg font-bold text-slate-900">Step-by-Step Friction Breakdown</h2>
              {filteredSteps.map((st) => (
                <div key={st.stepNumber} className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6">
                  <div className="flex items-center justify-between mb-3">
                    <div className="flex items-center gap-3">
                      <span className="w-8 h-8 rounded-full bg-indigo-50 text-indigo-700 flex items-center justify-center font-bold text-sm">
                        {st.stepNumber}
                      </span>
                      <span className="font-semibold text-slate-900">Step {st.stepNumber} ({st.screenshotKey})</span>
                    </div>
                    <span className={`text-xs px-2.5 py-1 rounded-full font-medium ${severityPill(st.frictionSeverity)}`}>
                      {st.frictionSeverity}
                    </span>
                  </div>
                  <div className="grid md:grid-cols-2 gap-4 text-sm mb-3">
                    <div className="bg-slate-50 p-3 rounded-xl border border-slate-200/60">
                      <div className="text-xs text-slate-500 font-semibold mb-1">Thought Process</div>
                      <p className="text-slate-700" dir="auto">{st.thought}</p>
                    </div>
                    <div className="bg-slate-50 p-3 rounded-xl border border-slate-200/60">
                      <div className="text-xs text-slate-500 font-semibold mb-1">Action Taken</div>
                      <div className="text-slate-700 font-mono text-xs">
                        {st.action.type} {st.action.elementId !== null ? `#${st.action.elementId}` : ''} {st.action.value ? `(${st.action.value})` : ''}
                      </div>
                    </div>
                  </div>
                  <div className="space-y-2 text-sm">
                    <div>
                      <span className="font-semibold text-slate-800">Issue: </span>
                      <span className="text-slate-600" dir="auto">{st.issueDescription}</span>
                    </div>
                    <div>
                      <span className="font-semibold text-indigo-700">Recommendation: </span>
                      <span className="text-slate-700" dir="auto">{st.recommendation}</span>
                    </div>
                  </div>
                </div>
              ))}
              {filteredSteps.length === 0 && (
                <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-8 text-center text-slate-500">
                  No friction steps found for filter "{severityFilter}".
                </div>
              )}
            </div>
          </div>
        )}
      </main>
    </div>
  )
}
