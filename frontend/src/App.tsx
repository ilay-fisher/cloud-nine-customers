// Features: F01 Auth, F02 RBAC, F03 Create & Validation, F05 History, F06 Report & Media, F07 Delete, F08 Admin Panel
import { useState, useEffect, useLayoutEffect, useRef, type ReactNode, type FormEvent } from 'react'
import type { Report, PersonaId, JobRequest } from './types'
import { PERSONAS } from './types'
import * as api from './api/jobsApi'
import { averageScore, failedPersonas, initialReport, isAuditFailed, jobScore } from './report/outcome'
import { missingPersonas, noReportsMessage } from './api/polling'
import { createSessionLife } from './api/session'
import { applyResume, captureResume, type ResumePoint } from './media/resume'
import { createMediaRefresher, mediaView, mergeReports, type MediaSnapshot } from './media/mediaRefresh'
import { createImagePreloader, screenshotUrls } from './media/preload'
import { ScreenshotImage } from './media/ScreenshotImage'

type Screen = 'new' | 'status' | 'report' | 'admin'
type AuthMode = 'signin' | 'signup' | 'confirm'

const DEMO_URL = import.meta.env.VITE_DEMO_URL || 'http://cloud-nine-demo-tti-2026.s3-website-us-east-1.amazonaws.com'
const DEMO_GOAL = 'Find wireless headphones, add to cart, and complete checkout'

const Ico = {
  test: (
    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
    </svg>
  ),
  status: (
    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
    </svg>
  ),
  report: (
    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
    </svg>
  ),
  shield: (
    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 3l7 4v5c0 5-3.5 8.5-7 9-3.5-.5-7-4-7-9V7l7-4z" />
    </svg>
  ),
  bulb: (
    <svg className="w-4 h-4 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
    </svg>
  ),
  play: (
    <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 24 24">
      <path d="M8 5v14l11-7z" />
    </svg>
  ),
  pause: (
    <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 24 24">
      <path d="M6 19h4V5H6v14zm8-14v14h4V5h-4z" />
    </svg>
  ),
}

const SCREENS: { id: Exclude<Screen, 'admin'>; label: string; icon: ReactNode }[] = [
  { id: 'new', label: 'New Test', icon: Ico.test },
  { id: 'status', label: 'Status & History', icon: Ico.status },
  { id: 'report', label: 'Friction Report', icon: Ico.report },
]

const DEFAULT_PERSONAS: PersonaId[] = [
  'non_tech_user',
  'impatient_mobile_shopper',
  'skeptical_buyer',
]

/** Stand-in for a screenshot or video that is reloading or cannot be loaded. */
function MediaFallback({
  label,
  loading,
  error,
  onRetry,
}: {
  label: string
  loading: boolean
  error?: string
  onRetry: () => void
}) {
  return (
    <div className="p-8 text-center text-sm text-slate-300" role="status">
      <p className="mb-3">{loading ? `Reloading ${label.toLowerCase()}…` : `${label} unavailable`}</p>
      {!loading && error && <p className="mb-3 text-xs text-slate-400">Could not refresh the link: {error}</p>}
      {!loading && (
        <button
          type="button"
          onClick={onRetry}
          className="text-xs text-white px-3 py-1.5 rounded bg-slate-700 hover:bg-slate-600 cursor-pointer"
        >
          Retry
        </button>
      )}
    </div>
  )
}

function validateAuditInput(url: string, goal: string, personas: PersonaId[]): string | null {
  const trimmedUrl = url.trim()
  if (!trimmedUrl) return 'Target URL is required.'
  let parsed: URL
  try {
    parsed = new URL(trimmedUrl)
  } catch {
    return 'Please enter a valid URL starting with http:// or https://'
  }
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    return 'Target URL must use http:// or https://'
  }
  const host = parsed.hostname.toLowerCase()
  if (
    host === 'localhost' ||
    host === '127.0.0.1' ||
    host === '0.0.0.0' ||
    host === '::1' ||
    host.startsWith('169.254.') ||
    host.startsWith('10.') ||
    host.startsWith('192.168.')
  ) {
    return 'Private or local network addresses are not allowed.'
  }

  const trimmedGoal = goal.trim()
  if (trimmedGoal.length < 5) return 'Test goal must be at least 5 characters.'
  if (trimmedGoal.length > 500) return 'Test goal cannot exceed 500 characters.'
  if (personas.length === 0) return 'Please select at least one persona.'
  return null
}

const personaName = (id: string) => PERSONAS.find((p) => p.id === id)?.name ?? id

/**
 * Remounts the dashboard whenever a session ends, so no state, timer or late
 * response of one user can reach the next one on the same tab.
 */
export default function App() {
  const [ended, setEnded] = useState({ count: 0, notice: '' })
  return (
    <Dashboard
      key={ended.count}
      notice={ended.notice}
      onSessionEnd={(notice) => setEnded((prev) => ({ count: prev.count + 1, notice }))}
    />
  )
}

function Dashboard({ notice, onSessionEnd }: { notice: string; onSessionEnd: (notice: string) => void }) {
  const [session, setSession] = useState<api.AuthSession | null>(() => api.getSavedSession())
  const [authMode, setAuthMode] = useState<AuthMode>('signin')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmCode, setConfirmCode] = useState('')
  const [authLoading, setAuthLoading] = useState(false)
  const [authError, setAuthError] = useState(notice)
  const [authInfo, setAuthInfo] = useState('')

  const [screen, setScreen] = useState<Screen>('new')
  const [url, setUrl] = useState(DEMO_URL)
  const [goal, setGoal] = useState(DEMO_GOAL)
  const [viewport, setViewport] = useState<'desktop' | 'mobile'>('desktop')
  const [selected, setSelected] = useState<PersonaId[]>(['non_tech_user'])
  const [formError, setFormError] = useState('')

  const [history, setHistory] = useState<api.JobSummary[]>([])
  const [historyLoading, setHistoryLoading] = useState(false)
  const [loadingJobId, setLoadingJobId] = useState<string | null>(null)
  const [deletingJobId, setDeletingJobId] = useState<string | null>(null)

  const [isAdmin, setIsAdmin] = useState(false)
  const [adminJobs, setAdminJobs] = useState<api.JobSummary[]>([])
  const [adminLoading, setAdminLoading] = useState(false)

  const [reports, setReports] = useState<Report[]>([])
  const [activeJobMeta, setActiveJobMeta] = useState<{
    jobId: string
    url: string
    viewport?: string
    goal?: string
    personas?: string[]
  } | null>(null)
  const [activePersona, setActivePersona] = useState<PersonaId>('non_tech_user')
  const [polling, setPolling] = useState(false)
  const [progress, setProgress] = useState(0)
  const [errorMsg, setErrorMsg] = useState('')
  const [severityFilter, setSeverityFilter] = useState<'ALL' | 'HIGH' | 'MEDIUM' | 'LOW'>('ALL')
  const [playing, setPlaying] = useState(false)
  const [replayIndex, setReplayIndex] = useState(0)
  const timerRef = useRef<number | null>(null)
  const [mediaStates, setMediaStates] = useState<MediaSnapshot>({})
  // The single way a session ends: sign-out and every expiry path.
  const [life] = useState(() => createSessionLife(onSessionEnd, () => api.getSavedSession() !== null))
  useEffect(() => life.mount(), [life])

  // A different screen, or another job's report, opens at the top. A layout
  // effect runs before paint, so the old scroll position is never shown.
  const view = !session ? 'auth' : screen === 'report' ? `report:${activeJobMeta?.jobId ?? ''}` : screen
  useLayoutEffect(() => {
    window.scrollTo(0, 0)
  }, [view])

  const [media] = useState(() =>
    createMediaRefresher({
      fetchReports: api.getJobReports,
      apply: (fresh, failed) => setReports((prev) => mergeReports(prev, fresh, failed)),
      onChange: setMediaStates,
      onError: life.endIfSignedOut,
    }),
  )
  const resumeRef = useRef<ResumePoint | null>(null)

  const loadHistory = async () => {
    setHistoryLoading(true)
    try {
      const res = await api.listJobs('mine')
      setHistory(res.jobs)
      setIsAdmin(res.isAdmin)
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to load job history')
      life.endIfSignedOut()
    } finally {
      setHistoryLoading(false)
    }
  }

  const loadAdminJobs = async () => {
    setAdminLoading(true)
    try {
      const res = await api.listJobs('all')
      setAdminJobs(res.jobs)
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to load system audits')
      life.endIfSignedOut()
    } finally {
      setAdminLoading(false)
    }
  }

  useEffect(() => {
    if (session) {
      void loadHistory()
    }
    // oxlint-disable-next-line react-hooks/exhaustive-deps -- load once per session
  }, [session])

  const handleSignOut = () => {
    api.signOut()
    life.end()
  }

  const handleAuthSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setAuthError('')
    setAuthInfo('')

    const cleanEmail = email.trim()
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cleanEmail)) {
      setAuthError('Please enter a valid email address.')
      return
    }
    if (authMode !== 'confirm' && password.length < 8) {
      setAuthError('Password must be at least 8 characters long.')
      return
    }
    if (authMode === 'confirm' && !/^\d{6}$/.test(confirmCode.trim())) {
      setAuthError('Please enter the 6-digit verification code sent to your email.')
      return
    }

    setAuthLoading(true)
    try {
      if (authMode === 'signin') {
        const s = await api.signIn(cleanEmail, password)
        setSession(s)
        setPassword('')
      } else if (authMode === 'signup') {
        await api.signUp(cleanEmail, password)
        setAuthMode('confirm')
        setAuthInfo('Account created! Enter the verification code sent to your email.')
      } else {
        await api.confirmSignUp(cleanEmail, confirmCode)
        setAuthMode('signin')
        setConfirmCode('')
        setAuthInfo('Email confirmed! You can sign in now.')
      }
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : 'Authentication failed')
    } finally {
      setAuthLoading(false)
    }
  }

  const handleDeleteJob = async (jobId: string) => {
    if (!window.confirm(`Delete audit ${jobId} permanently from DynamoDB and S3?`)) return
    setDeletingJobId(jobId)
    setErrorMsg('')
    try {
      await api.deleteJob(jobId)
      setHistory((prev) => prev.filter((item) => item.jobId !== jobId))
      setAdminJobs((prev) => prev.filter((item) => item.jobId !== jobId))
      if (activeJobMeta?.jobId === jobId) {
        setActiveJobMeta(null)
        setReports([])
        media.reset()
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to delete job')
      life.endIfSignedOut()
    } finally {
      setDeletingJobId(null)
    }
  }

  const inspectHistoryJob = async (job: api.JobSummary) => {
    setLoadingJobId(job.jobId)
    setErrorMsg('')
    try {
      const fetched = await api.getJobReports(job.jobId)
      if (fetched.length === 0) {
        setErrorMsg(noReportsMessage(job.status, job.jobId, (job.personas ?? []).map(personaName)))
        return
      }
      media.reset()
      setReports(fetched)
      setActiveJobMeta({
        jobId: job.jobId,
        url: job.url,
        viewport: job.viewport,
        goal: job.goal,
        personas: job.personas,
      })
      setActivePersona(initialReport(fetched)?.personaId as PersonaId)
      setSeverityFilter('ALL')
      setReplayIndex(0)
      setPlaying(false)
      setScreen('report')
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to load job report')
      life.endIfSignedOut()
    } finally {
      setLoadingJobId(null)
    }
  }

  const toggle = (id: PersonaId) => {
    setFormError('')
    setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]))
  }

  const loadDemo = () => {
    setFormError('')
    setUrl(DEMO_URL)
    setGoal(DEMO_GOAL)
    setViewport('desktop')
    setSelected(DEFAULT_PERSONAS)
  }

  const submit = async () => {
    if (polling) return
    const validationError = validateAuditInput(url, goal, selected)
    if (validationError) {
      setFormError(validationError)
      return
    }
    setFormError('')
    setErrorMsg('')

    const cleanUrl = url.trim()
    const cleanGoal = goal.trim()
    const req: JobRequest = { url: cleanUrl, goal: cleanGoal, viewport, personas: selected }

    setPolling(true)
    setProgress(5)
    let progressTimer: number | null = null
    try {
      const { jobId } = await api.submitJob(req)
      setScreen('status')
      void loadHistory()
      progressTimer = window.setInterval(() => {
        setProgress((p) => (p < 92 ? p + 2 : p))
      }, 3000)

      const fetched = await api.pollReports(jobId, selected, life.isOver)
      if (progressTimer) window.clearInterval(progressTimer)
      setProgress(100)
      media.reset()
      setReports(fetched)
      setActiveJobMeta({ jobId, url: cleanUrl, viewport, goal: cleanGoal, personas: req.personas })
      setActivePersona((initialReport(fetched)?.personaId as PersonaId) || selected[0])
      setSeverityFilter('ALL')
      setReplayIndex(0)
      setPlaying(false)
      await loadHistory()
      if (isAdmin) void loadAdminJobs()
      setScreen('report')
    } catch (err) {
      if (progressTimer) window.clearInterval(progressTimer)
      setErrorMsg(err instanceof Error ? err.message : 'Failed to run UX audit')
      life.endIfSignedOut()
    } finally {
      setPolling(false)
    }
  }

  const severityPill = (s: string) =>
    s === 'HIGH'
      ? 'bg-red-100 text-red-700'
      : s === 'MEDIUM'
      ? 'bg-amber-100 text-amber-700'
      : 'bg-slate-100 text-slate-700'

  const statusBadge = (s: string) =>
    s === 'COMPLETED'
      ? 'bg-emerald-100 text-emerald-700'
      : s === 'FAILED'
      ? 'bg-rose-100 text-rose-700'
      : 'bg-amber-100 text-amber-700'

  const activeReport = reports.find((r) => r.personaId === activePersona) ?? reports[0]
  const activeSummary =
    activeReport && typeof activeReport.summary === 'string' && activeReport.summary.trim()
      ? activeReport.summary
      : undefined
  const activeVideoKey =
    activeReport && typeof activeReport.videoKey === 'string' && activeReport.videoKey.trim()
      ? activeReport.videoKey
      : undefined

  const replayStep = activeReport?.steps[replayIndex]
  const shotState = replayStep ? mediaStates[replayStep.screenshotKey] : undefined
  const shotView = mediaView(replayStep?.screenshotUrl, shotState)
  const videoState = activeVideoKey ? mediaStates[activeVideoKey] : undefined
  const videoView = mediaView(activeReport?.videoUrl, videoState)
  // Fetch the replay screenshots before they are asked for, while the report is open.
  const [preloader] = useState(() => createImagePreloader(() => new Image()))
  useEffect(() => {
    if (screen !== 'report') return
    preloader.load(screenshotUrls(reports, activeReport?.personaId))
    return preloader.stop
  }, [preloader, screen, reports, activeReport?.personaId])

  const missing = missingPersonas(activeJobMeta?.personas, reports)
  const auditFailed = activeJobMeta !== null && isAuditFailed(reports)
  const failed = failedPersonas(reports)
  const activeFailed = activeReport?.status === 'FAILED'
  // A failed persona usually has nothing to replay or break down.
  const hasNoSteps = activeFailed && activeReport.steps.length === 0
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
  }, [activePersona, activeJobMeta?.jobId])

  useEffect(() => {
    if (playing && activeReport && activeReport.steps.length > 0) {
      timerRef.current = window.setInterval(() => {
        setReplayIndex((i) => (i + 1) % activeReport.steps.length)
      }, 2000)
    }
    return () => {
      if (timerRef.current) window.clearInterval(timerRef.current)
    }
  }, [playing, activeReport])

  const totalAudits = history.length
  const completedAudits = history.filter((j) => j.status === 'COMPLETED').length
  const historyAverage = averageScore(history)
  const avgScore = historyAverage === null ? '—' : Math.round(historyAverage)
  const adminAverage = averageScore(adminJobs)
  const activeAgents = polling ? selected.length : 0

  const availablePersonas: PersonaId[] =
    reports.length > 0 ? reports.map((r) => r.personaId as PersonaId) : DEFAULT_PERSONAS

  if (!session) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
        <div className="w-full max-w-md bg-white rounded-2xl border border-slate-200/80 shadow-sm p-8">
          <div className="flex items-center gap-3 mb-6">
            <div className="w-10 h-10 rounded-xl bg-indigo-600 text-white flex items-center justify-center font-bold">
              C9
            </div>
            <div>
              <h1 className="text-xl font-bold text-slate-900">CloudNine UX</h1>
              <p className="text-xs text-slate-500">AI Usability Lab · AWS Cognito Auth</p>
            </div>
          </div>

          <div className="flex rounded-lg border border-slate-200 bg-slate-100 p-1 mb-6">
            {(
              [
                ['signin', 'Sign In'],
                ['signup', 'Sign Up'],
                ['confirm', 'Verify Email'],
              ] as const
            ).map(([mode, label]) => (
              <button
                key={mode}
                type="button"
                onClick={() => {
                  setAuthMode(mode)
                  setAuthError('')
                  setAuthInfo('')
                }}
                className={`flex-1 py-1.5 rounded-md text-xs font-semibold transition-colors cursor-pointer ${
                  authMode === mode ? 'bg-white text-indigo-700 shadow-sm' : 'text-slate-600'
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {authError && (
            <div className="mb-4 p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700">
              {authError}
            </div>
          )}
          {authInfo && (
            <div className="mb-4 p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-xs text-emerald-700">
              {authInfo}
            </div>
          )}

          <form onSubmit={(e) => void handleAuthSubmit(e)} className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full border border-slate-300 rounded-lg px-3 py-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
              />
            </div>

            {authMode !== 'confirm' && (
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Password</label>
                <input
                  type="password"
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Minimum 8 characters"
                  className="w-full border border-slate-300 rounded-lg px-3 py-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
                />
              </div>
            )}

            {authMode === 'confirm' && (
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Verification Code</label>
                <input
                  type="text"
                  required
                  value={confirmCode}
                  onChange={(e) => setConfirmCode(e.target.value)}
                  placeholder="6-digit code"
                  className="w-full border border-slate-300 rounded-lg px-3 py-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
                />
              </div>
            )}

            <button
              type="submit"
              disabled={authLoading}
              className="w-full py-2.5 bg-indigo-600 text-white rounded-xl text-sm font-semibold hover:bg-indigo-700 transition-colors cursor-pointer disabled:opacity-50"
            >
              {authLoading
                ? 'Please wait...'
                : authMode === 'signin'
                ? 'Sign In'
                : authMode === 'signup'
                ? 'Create Account'
                : 'Confirm Account'}
            </button>
          </form>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="md:sticky md:top-0 z-10 bg-white/90 backdrop-blur-md border-b border-slate-200/80">
        <div className="max-w-6xl mx-auto px-6 py-3 sm:py-4 flex items-center justify-between gap-3 sm:gap-4 flex-wrap">
          <div className="flex items-center gap-3 whitespace-nowrap">
            <div className="w-9 h-9 rounded-lg bg-indigo-600 text-white flex items-center justify-center font-bold">
              C9
            </div>
            <div>
              <div className="font-semibold text-slate-900">CloudNine UX</div>
              <div className="text-xs text-slate-500">AI Usability Lab</div>
            </div>
          </div>

          <nav className="flex flex-wrap sm:flex-nowrap w-full sm:w-auto gap-1 whitespace-nowrap">
            {SCREENS.map((s) => (
              <button
                key={s.id}
                onClick={() => setScreen(s.id)}
                className={`grow sm:grow-0 justify-center px-2 sm:px-4 py-2 rounded-xl text-sm font-medium flex items-center gap-2 whitespace-nowrap transition-colors cursor-pointer ${
                  screen === s.id
                    ? 'bg-indigo-50 text-indigo-700 border border-indigo-200 shadow-sm'
                    : 'text-slate-600 hover:bg-slate-100'
                }`}
              >
                {s.icon} {s.label}
              </button>
            ))}
            {isAdmin && (
              <button
                onClick={() => {
                  setScreen('admin')
                  void loadAdminJobs()
                }}
                className={`grow sm:grow-0 justify-center px-2 sm:px-4 py-2 rounded-xl text-sm font-medium flex items-center gap-2 whitespace-nowrap transition-colors cursor-pointer ${
                  screen === 'admin'
                    ? 'bg-amber-50 text-amber-800 border border-amber-300 shadow-sm'
                    : 'text-slate-600 hover:bg-slate-100'
                }`}
              >
                {Ico.shield} Admin Panel
              </button>
            )}
          </nav>

          <div className="flex flex-wrap sm:flex-nowrap items-center gap-2 max-w-full whitespace-nowrap">
            <span className="text-xs px-3 py-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
              AWS Cloud Live
            </span>
            <span
              className={`text-xs px-2.5 py-1 rounded-full font-semibold border ${
                isAdmin
                  ? 'bg-amber-50 text-amber-800 border-amber-200'
                  : 'bg-indigo-50 text-indigo-700 border-indigo-200'
              }`}
            >
              {isAdmin ? 'Admin' : 'User'}
            </span>
            <span
              title={session.email}
              className="min-w-0 max-w-[calc(100%-6rem)] sm:max-w-full truncate text-xs px-3 py-1 rounded-full bg-slate-100 text-slate-600 border border-slate-200"
            >
              {session.email}
            </span>
            <button
              onClick={handleSignOut}
              className="text-xs px-3 py-1 rounded-full bg-rose-50 text-rose-700 border border-rose-200 hover:bg-rose-100 cursor-pointer"
            >
              Sign Out
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-6 py-8">
        {errorMsg && (
          <div className="mb-6 flex items-center justify-between gap-4 rounded-xl bg-rose-50 border border-rose-200 px-4 py-3 text-sm text-rose-700">
            <span className="min-w-0 wrap-anywhere">{errorMsg}</span>
            <button
              onClick={() => setErrorMsg('')}
              className="text-xs font-semibold text-rose-800 hover:underline cursor-pointer"
            >
              Dismiss
            </button>
          </div>
        )}

        {screen === 'new' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            <div className="lg:col-span-7 bg-white rounded-2xl border border-slate-200/80 shadow-sm p-8">
              <div className="flex items-center justify-between mb-6">
                <div>
                  <h1 className="text-2xl font-bold text-slate-900">New Test</h1>
                  <p className="text-sm text-slate-500">Configure a usability run</p>
                </div>
                <button
                  onClick={loadDemo}
                  className="px-3 py-1.5 text-sm bg-indigo-50 text-indigo-700 rounded-lg border border-indigo-200 hover:bg-indigo-100 cursor-pointer"
                >
                  Load CloudShop Demo
                </button>
              </div>

              {formError && (
                <div className="mb-4 rounded-lg bg-rose-50 border border-rose-200 px-3.5 py-2.5 text-sm text-rose-700">
                  {formError}
                </div>
              )}

              <label className="block text-sm font-medium text-slate-700 mb-1">Target URL</label>
              <input
                type="url"
                className="w-full border border-slate-300 rounded-lg p-3 mb-2 focus:ring-2 focus:ring-indigo-500 focus:outline-none"
                placeholder="https://example.com"
                value={url}
                onChange={(e) => {
                  setUrl(e.target.value)
                  if (formError) setFormError('')
                }}
              />
              <p className="text-xs text-slate-400 mb-4">Public http:// or https:// website for personas to browse.</p>

              <div className="flex items-center justify-between mb-1">
                <label className="block text-sm font-medium text-slate-700">Test Goal</label>
                <span className={`text-xs ${goal.trim().length > 500 ? 'text-rose-600 font-semibold' : 'text-slate-400'}`}>
                  {goal.trim().length}/500
                </span>
              </div>
              <textarea
                dir="auto"
                rows={3}
                maxLength={500}
                className="w-full border border-slate-300 rounded-lg p-3 mb-2 focus:ring-2 focus:ring-indigo-500 focus:outline-none"
                placeholder="e.g. Find wireless headphones, add to cart, and complete checkout"
                value={goal}
                onChange={(e) => {
                  setGoal(e.target.value)
                  if (formError) setFormError('')
                }}
              />
              <p className="text-xs text-slate-400 mb-4">Describe the task for personas (5–500 characters).</p>

              <label className="block text-sm font-medium text-slate-700 mb-2">Viewport</label>
              <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-1 mb-4">
                {(['desktop', 'mobile'] as const).map((v) => (
                  <button
                    key={v}
                    type="button"
                    onClick={() => setViewport(v)}
                    className={`px-4 py-1.5 rounded-md text-sm font-medium capitalize cursor-pointer ${
                      viewport === v ? 'bg-white shadow-sm text-indigo-700' : 'text-slate-600'
                    }`}
                  >
                    {v}
                  </button>
                ))}
              </div>

              <label className="block text-sm font-medium text-slate-700 mb-2">
                Personas ({selected.length} selected)
              </label>
              <div className="grid gap-3 mb-6">
                {PERSONAS.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => toggle(p.id)}
                    className={`text-left border rounded-xl p-4 transition cursor-pointer ${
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
                  </button>
                ))}
              </div>

              <button
                onClick={() => void submit()}
                disabled={polling}
                className="w-full py-3 bg-indigo-600 text-white rounded-xl font-semibold hover:bg-indigo-700 transition-colors cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {polling ? 'Running Audit...' : 'Run Test'}
              </button>
            </div>

            <div className="lg:col-span-5 bg-white rounded-2xl border border-slate-200/80 shadow-sm p-8 h-fit">
              <h2 className="text-lg font-bold text-slate-900 mb-4">Run Blueprint &amp; Persona Roster</h2>
              <div className="space-y-3 text-sm">
                <div>
                  <div className="text-slate-500">URL</div>
                  <div className="font-medium text-slate-800 break-all" dir="auto">
                    {url || '—'}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Viewport</div>
                  <div className="font-medium text-slate-800 capitalize">{viewport}</div>
                </div>
                <div>
                  <div className="text-slate-500 mb-1">Selected Personas</div>
                  <div className="flex flex-wrap gap-2">
                    {selected.map((p) => (
                      <span
                        key={p}
                        className="text-xs px-2 py-1 rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200"
                      >
                        {p}
                      </span>
                    ))}
                    {selected.length === 0 && <span className="text-slate-400">None</span>}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Goal</div>
                  <div className="font-medium text-slate-800 wrap-anywhere" dir="auto">
                    {goal || '—'}
                  </div>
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
                { label: 'Completed', value: completedAudits },
                { label: 'Avg UX Score', value: avgScore },
                { label: 'Active Agents', value: activeAgents },
              ].map((k) => (
                <div key={k.label} className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-5">
                  <div className="text-xs text-slate-500 uppercase">{k.label}</div>
                  <div className="text-2xl font-bold text-slate-900 mt-1">{k.value}</div>
                </div>
              ))}
            </div>

            <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-8">
              <div className="flex items-center justify-between gap-4 mb-5">
                <div>
                  <h1 className="text-2xl font-bold text-slate-900">Status &amp; History</h1>
                  <p className="text-xs text-slate-500 wrap-anywhere">Personal audit history for {session.email}</p>
                </div>
                <button
                  onClick={() => void loadHistory()}
                  disabled={historyLoading}
                  className="px-3.5 py-2 rounded-lg border border-slate-200 bg-slate-50 text-sm font-medium text-slate-700 hover:bg-slate-100 cursor-pointer disabled:opacity-50"
                >
                  {historyLoading ? 'Refreshing...' : 'Refresh History'}
                </button>
              </div>

              {polling && (
                <div className="mb-6">
                  <div className="flex justify-between text-sm mb-2">
                    <span className="font-medium text-slate-700">Running Fargate persona workers in parallel…</span>
                    <span className="text-slate-500">{progress}%</span>
                  </div>
                  <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
                    <div className="h-full bg-indigo-600 transition-all" style={{ width: `${progress}%` }} />
                  </div>
                </div>
              )}

              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead>
                    <tr className="text-left text-xs text-slate-500 uppercase border-b border-slate-200">
                      <th className="py-2 pr-3">Job ID</th>
                      <th className="py-2 px-2">Personas</th>
                      <th className="py-2 px-2">Target URL</th>
                      <th className="py-2 px-2">Viewport</th>
                      <th className="py-2 px-2">UX Score</th>
                      <th className="py-2 px-2">Status</th>
                      <th className="py-2 px-2">Date</th>
                      <th className="py-2 pl-4 text-right"></th>
                    </tr>
                  </thead>
                  <tbody>
                    {history.map((job) => {
                      const score = jobScore(job)
                      return (
                        <tr key={job.jobId} className="border-b border-slate-100 hover:bg-slate-50/70">
                          <td className="py-3 pr-3 font-mono text-xs text-slate-700">{job.jobId}</td>
                          <td className="py-3 px-2">
                            <div className="flex flex-wrap gap-1 max-w-[230px]">
                              {(job.personas || []).map((p) => (
                                <span
                                  key={p}
                                  className="text-[11px] px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700"
                                >
                                  {p}
                                </span>
                              ))}
                            </div>
                          </td>
                          <td className="py-3 px-2 text-slate-600 text-xs truncate max-w-[180px]" title={job.url}>
                            {job.url || '—'}
                          </td>
                          <td className="py-3 px-2 text-slate-600 text-xs capitalize">{job.viewport || 'desktop'}</td>
                          <td className="py-3 px-2 font-bold text-indigo-600">{score ?? '—'}</td>
                          <td className="py-3 px-2">
                            <span
                              className={`text-xs px-2.5 py-1 rounded-full font-medium whitespace-nowrap ${statusBadge(
                                job.status,
                              )}`}
                            >
                              {job.status}
                            </span>
                          </td>
                          <td className="py-3 px-2 text-slate-500 text-xs whitespace-nowrap">
                            {job.createdAt ? new Date(job.createdAt).toLocaleString() : '-'}
                          </td>
                          <td className="py-3 pl-4 text-right whitespace-nowrap">
                            <button
                              onClick={() => void inspectHistoryJob(job)}
                              disabled={loadingJobId === job.jobId || job.status === 'RUNNING'}
                              className="inline-flex items-center px-3 py-1.5 rounded-lg bg-indigo-600 text-white text-xs font-semibold shadow-sm hover:bg-indigo-700 transition-colors cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
                            >
                              {loadingJobId === job.jobId ? 'Loading...' : 'Inspect Report'}
                            </button>
                            <button
                              onClick={() => void handleDeleteJob(job.jobId)}
                              disabled={deletingJobId === job.jobId || job.status === 'RUNNING'}
                              className="ml-2 inline-flex items-center px-3 py-1.5 rounded-lg bg-rose-50 text-rose-700 border border-rose-200 text-xs font-semibold hover:bg-rose-600 hover:text-white hover:border-rose-600 transition-colors cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
                            >
                              {deletingJobId === job.jobId ? 'Deleting...' : 'Delete'}
                            </button>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
                {history.length === 0 && !historyLoading && (
                  <div className="py-10 text-center text-sm text-slate-500">
                    No audits recorded yet for this account. Run a test from New Test to see it here.
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {screen === 'report' && auditFailed && (
          <div className="bg-white rounded-2xl border border-rose-200 shadow-sm p-8 wrap-anywhere" role="alert">
            <h1 className="text-2xl font-bold text-rose-700 mb-2">Audit failed</h1>
            <p className="text-sm text-slate-600">
              {reports.length === 0 ? 'No persona produced a report' : 'No persona completed the audit'}
              {failed.length + missing.length > 0 ? `: ${[...failed, ...missing].map(personaName).join(', ')}` : ''}.
            </p>
            {reports.map((r) => (
              <p key={r.personaId} className="text-sm text-slate-600 mt-3" dir="auto">
                <span className="font-semibold text-slate-800">{personaName(r.personaId)} failed. </span>
                {r.summary}
              </p>
            ))}
            <div className="text-xs text-slate-400 mt-2 font-mono">
              {activeJobMeta.jobId} · {activeJobMeta.viewport || 'desktop'}
            </div>
          </div>
        )}

        {screen === 'report' && !auditFailed && (
          <div>
            <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6 mb-6">
              <div className="flex items-center justify-between flex-wrap gap-4">
                <div className="flex items-center gap-4">
                  {!activeFailed && (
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
                  )}
                  <div>
                    {activeFailed ? (
                      <div className="text-lg font-bold text-rose-600">{personaName(activeReport.personaId)} failed</div>
                    ) : (
                      <>
                        <div className="text-sm text-slate-500">Weighted UX Score</div>
                        <div
                          className={`text-lg font-bold ${
                            score >= 70 ? 'text-emerald-600' : score >= 40 ? 'text-amber-600' : 'text-rose-600'
                          }`}
                        >
                          {score >= 70 ? 'Good' : score >= 40 ? 'Needs Work' : 'Poor'}
                        </div>
                      </>
                    )}
                    {activeJobMeta && (
                      <div className="text-xs text-slate-400 mt-0.5 font-mono">
                        {activeJobMeta.jobId} · {activeJobMeta.viewport || 'desktop'}
                      </div>
                    )}
                  </div>
                </div>

                {!hasNoSteps && (
                  <div className="flex flex-wrap gap-2">
                    {(['ALL', 'HIGH', 'MEDIUM', 'LOW'] as const).map((sev) => (
                      <button
                        key={sev}
                        onClick={() => setSeverityFilter(sev)}
                        className={`text-xs px-3 py-1.5 rounded-full font-medium border whitespace-nowrap cursor-pointer ${
                          severityFilter === sev
                            ? 'bg-indigo-600 text-white border-indigo-600'
                            : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                        }`}
                      >
                        {sev} {sev !== 'ALL' ? severityCounts[sev] || 0 : activeReport?.steps.length || 0}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>

            {missing.length + failed.length > 0 && (
              <div className="bg-amber-50 border border-amber-200 rounded-2xl p-4 mb-6 text-sm text-amber-800" role="alert">
                <span className="font-semibold">Partial results:</span>{' '}
                {failed.length > 0 && `${failed.map(personaName).join(', ')} failed. `}
                {missing.length > 0 && `${failed.length > 0 ? 'No' : 'no'} report from ${missing.map(personaName).join(', ')}. `}
                {reports.length - failed.length} of {activeJobMeta?.personas?.length ?? reports.length} personas{' '}
                {failed.length > 0 ? 'completed' : 'reported'}.
              </div>
            )}

            {activeSummary && (
              <div className="bg-indigo-50 border border-indigo-100 rounded-2xl p-4 mb-6 text-slate-800 wrap-anywhere" dir="auto">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-indigo-700 mb-1">
                  {Ico.bulb} AI Executive Summary
                </div>
                {activeSummary}
              </div>
            )}

            <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6 mb-6">
              <div className="inline-flex flex-wrap rounded-lg border border-slate-200 bg-slate-100 p-1 mb-4">
                {availablePersonas.map((p) => (
                  <button
                    key={p}
                    onClick={() => setActivePersona(p)}
                    className={`px-4 py-1.5 rounded-md text-sm font-medium whitespace-nowrap cursor-pointer ${
                      activePersona === p ? 'bg-white shadow-sm text-indigo-700' : 'text-slate-600'
                    }`}
                  >
                    {p}
                    {failed.includes(p) && <span className="text-rose-600"> · failed</span>}
                  </button>
                ))}
              </div>

              {replayStep?.screenshotKey ? (
                <div className="bg-slate-900 rounded-xl overflow-hidden mb-6">
                  <div className="flex items-center gap-2 px-3 py-2 bg-slate-800">
                    <div className="w-3 h-3 rounded-full bg-red-500" />
                    <div className="w-3 h-3 rounded-full bg-yellow-500" />
                    <div className="w-3 h-3 rounded-full bg-green-500" />
                    <div className="flex-1 mx-3 bg-slate-700 rounded px-3 py-1 text-xs text-slate-300 truncate">
                      {activeJobMeta?.url || url}
                    </div>
                    <span className="text-[11px] text-slate-400">
                      Step {replayStep.stepNumber} / {activeReport?.steps.length ?? 0}
                    </span>
                  </div>

                  <div className="relative bg-slate-950 flex items-center justify-center min-h-[320px]">
                    <ScreenshotImage
                      key={activeJobMeta?.jobId}
                      screenshotKey={replayStep.screenshotKey}
                      attempt={shotState?.attempt}
                      viewport={activeJobMeta?.viewport}
                      src={replayStep.screenshotUrl}
                      alt={`Step ${replayStep.stepNumber}`}
                      onError={() => activeJobMeta && media.fail(activeJobMeta.jobId, replayStep.screenshotKey)}
                      fallback={
                        shotView !== 'media' && (
                          <MediaFallback
                            label="Screenshot"
                            loading={shotView === 'refreshing'}
                            error={shotState?.error}
                            onRetry={() => activeJobMeta && media.retry(activeJobMeta.jobId, replayStep.screenshotKey)}
                          />
                        )
                      }
                    />
                    <span className="absolute top-3 left-3 text-xs bg-indigo-600/90 text-white px-2.5 py-1 rounded-md font-mono">
                      {replayStep.action.type}{' '}
                      {replayStep.action.elementId != null ? `#${replayStep.action.elementId}` : ''}
                    </span>
                  </div>

                  <div className="px-4 py-2.5 bg-slate-900 border-t border-slate-800 text-xs text-slate-200 wrap-anywhere" dir="auto">
                    {replayStep.thought}
                  </div>

                  <div className="px-3 py-2 bg-slate-800 flex items-center gap-3">
                    <button
                      onClick={() => setPlaying((p) => !p)}
                      className="text-white hover:text-indigo-300 cursor-pointer"
                      aria-label={playing ? 'Pause replay' : 'Play replay'}
                    >
                      {playing ? Ico.pause : Ico.play}
                    </button>
                    <button
                      onClick={() =>
                        setReplayIndex((i) =>
                          activeReport && activeReport.steps.length > 0
                            ? (i - 1 + activeReport.steps.length) % activeReport.steps.length
                            : 0,
                        )
                      }
                      className="text-xs text-slate-300 hover:text-white px-2 py-0.5 rounded bg-slate-700 cursor-pointer"
                    >
                      Prev
                    </button>
                    <button
                      onClick={() =>
                        setReplayIndex((i) =>
                          activeReport && activeReport.steps.length > 0
                            ? (i + 1) % activeReport.steps.length
                            : 0,
                        )
                      }
                      className="text-xs text-slate-300 hover:text-white px-2 py-0.5 rounded bg-slate-700 cursor-pointer"
                    >
                      Next
                    </button>
                    <div className="flex-1 h-1.5 bg-slate-700 rounded-full overflow-hidden">
                      <div
                        className="h-full bg-indigo-500 transition-all"
                        style={{
                          width: `${
                            activeReport && activeReport.steps.length > 0
                              ? ((replayIndex + 1) * 100) / activeReport.steps.length
                              : 0
                          }%`,
                        }}
                      />
                    </div>
                  </div>
                </div>
              ) : hasNoSteps ? null : (
                <div className="bg-slate-100 rounded-xl p-8 text-center text-slate-500 text-sm mb-6">
                  Select a completed audit from Status &amp; History or run a new test to view screenshots and video.
                </div>
              )}

              {activeVideoKey && (
                <div className="mb-2">
                  <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">
                    Full Session Video Recording
                  </div>
                  {videoView === 'media' ? (
                    <video
                      key={`${activeVideoKey}:${videoState?.attempt ?? 0}`}
                      controls
                      src={activeReport?.videoUrl}
                      className="w-full max-h-[480px] rounded-xl bg-black"
                      onError={(e) => {
                        resumeRef.current = captureResume(activeVideoKey, e.currentTarget) ?? resumeRef.current
                        if (activeJobMeta) media.fail(activeJobMeta.jobId, activeVideoKey)
                      }}
                      onLoadedMetadata={(e) => {
                        applyResume(resumeRef.current, activeVideoKey, e.currentTarget)
                        if (resumeRef.current?.key === activeVideoKey) resumeRef.current = null
                      }}
                    />
                  ) : (
                    <div className="rounded-xl bg-slate-900">
                      <MediaFallback
                        label="Video"
                        loading={videoView === 'refreshing'}
                        error={videoState?.error}
                        onRetry={() => activeJobMeta && media.retry(activeJobMeta.jobId, activeVideoKey)}
                      />
                    </div>
                  )}
                </div>
              )}
            </div>

            {!hasNoSteps && (
              <div className="space-y-4">
                <h2 className="text-lg font-bold text-slate-900">Step-by-Step Friction Breakdown</h2>
                {filteredSteps.map((st) => (
                  <div key={st.stepNumber} className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6 wrap-anywhere">
                    <div className="flex items-center justify-between mb-3">
                      <div className="flex items-center gap-3">
                        <span className="w-8 h-8 rounded-full bg-indigo-50 text-indigo-700 flex items-center justify-center font-bold text-sm">
                          {st.stepNumber}
                        </span>
                        <span className="font-semibold text-slate-900">Step {st.stepNumber}</span>
                      </div>
                      <span className={`text-xs px-2.5 py-1 rounded-full font-medium ${severityPill(st.frictionSeverity)}`}>
                        {st.frictionSeverity}
                      </span>
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm mb-3">
                      <div className="bg-slate-50 p-3 rounded-xl border border-slate-200/60">
                        <div className="text-xs text-slate-500 font-semibold mb-1">Thought Process</div>
                        <p className="text-slate-700" dir="auto">
                          {st.thought}
                        </p>
                      </div>
                      <div className="bg-slate-50 p-3 rounded-xl border border-slate-200/60">
                        <div className="text-xs text-slate-500 font-semibold mb-1">Action Taken</div>
                        <div className="text-slate-700 font-mono text-xs">
                          {st.action.type} {st.action.elementId !== null ? `#${st.action.elementId}` : ''}{' '}
                          {st.action.value ? `(${st.action.value})` : ''}
                        </div>
                      </div>
                    </div>

                    <div className="space-y-2 text-sm">
                      <div>
                        <span className="font-semibold text-slate-800">Issue: </span>
                        <span className="text-slate-600" dir="auto">
                          {st.issueDescription}
                        </span>
                      </div>
                      <div>
                        <span className="font-semibold text-indigo-700">Recommendation: </span>
                        <span className="text-slate-700" dir="auto">
                          {st.recommendation}
                        </span>
                      </div>
                    </div>
                  </div>
                ))}
                {filteredSteps.length === 0 && (
                  <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-8 text-center text-slate-500">
                    No friction steps found for filter &quot;{severityFilter}&quot;.
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {screen === 'admin' && isAdmin && (
          <div className="space-y-6">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-5">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Total System Audits</p>
                <p className="mt-2 text-2xl font-bold text-slate-900">{adminJobs.length}</p>
              </div>
              <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-5">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Unique Users</p>
                <p className="mt-2 text-2xl font-bold text-slate-900">
                  {new Set(adminJobs.map((j) => j.userId).filter(Boolean)).size}
                </p>
              </div>
              <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-5">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Global Avg UX Score</p>
                <p className="mt-2 text-2xl font-bold text-indigo-700">
                  {adminAverage === null ? '-' : adminAverage.toFixed(1)}
                </p>
              </div>
              <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-5">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Completed Audits</p>
                <p className="mt-2 text-2xl font-bold text-emerald-700">
                  {adminJobs.filter((j) => j.status === 'COMPLETED').length}
                </p>
              </div>
            </div>

            <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-8">
              <div className="flex items-center justify-between gap-4 mb-5">
                <div>
                  <h1 className="text-2xl font-bold text-slate-900">Admin Panel — All Users Audits</h1>
                  <p className="text-xs text-slate-500">
                    Cross-tenant audit monitoring and deletion (Cognito Admins group)
                  </p>
                </div>
                <button
                  onClick={() => void loadAdminJobs()}
                  disabled={adminLoading}
                  className="px-3.5 py-2 rounded-lg border border-slate-300 text-sm font-medium text-slate-700 hover:bg-slate-50 cursor-pointer disabled:opacity-50"
                >
                  {adminLoading ? 'Refreshing...' : 'Refresh All'}
                </button>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                      <th className="py-2.5 pr-3">Job ID</th>
                      <th className="py-2.5 px-3">Owner (userId)</th>
                      <th className="py-2.5 px-3">Target URL</th>
                      <th className="py-2.5 px-3">UX Score</th>
                      <th className="py-2.5 px-3">Status</th>
                      <th className="py-2.5 px-3">Date</th>
                      <th className="py-2.5 pl-4 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {adminJobs.map((job) => (
                      <tr key={job.jobId} className="border-b border-slate-100 hover:bg-slate-50/70">
                        <td className="py-3 pr-3 font-mono text-xs text-slate-700">{job.jobId}</td>
                        <td className="py-3 px-3 font-mono text-xs text-slate-500" title={job.userId || ''}>
                          {job.userId ? `${job.userId.slice(0, 8)}...` : '-'}
                        </td>
                        <td className="py-3 px-3 max-w-56 truncate text-slate-700" title={job.url}>
                          {job.url}
                        </td>
                        <td className="py-3 px-3 font-semibold text-indigo-700">
                          {jobScore(job) ?? '-'}
                        </td>
                        <td className="py-3 px-3">
                          <span
                            className={`inline-flex px-2.5 py-0.5 rounded-full text-xs font-medium ${statusBadge(
                              job.status,
                            )}`}
                          >
                            {job.status}
                          </span>
                        </td>
                        <td className="py-3 px-3 text-xs text-slate-500 whitespace-nowrap">
                          {job.createdAt ? new Date(job.createdAt).toLocaleString() : '-'}
                        </td>
                        <td className="py-3 pl-4 text-right whitespace-nowrap">
                          <button
                            onClick={() => void inspectHistoryJob(job)}
                            disabled={loadingJobId === job.jobId || job.status === 'RUNNING'}
                            className="inline-flex items-center px-3 py-1.5 rounded-lg bg-indigo-600 text-white text-xs font-semibold shadow-sm hover:bg-indigo-700 transition-colors cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
                          >
                            {loadingJobId === job.jobId ? 'Loading...' : 'Inspect Report'}
                          </button>
                          <button
                            onClick={() => void handleDeleteJob(job.jobId)}
                            disabled={deletingJobId === job.jobId || job.status === 'RUNNING'}
                            className="ml-2 inline-flex items-center px-3 py-1.5 rounded-lg bg-rose-50 text-rose-700 border border-rose-200 text-xs font-semibold hover:bg-rose-600 hover:text-white hover:border-rose-600 transition-colors cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
                          >
                            {deletingJobId === job.jobId ? 'Deleting...' : 'Delete'}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {adminJobs.length === 0 && !adminLoading && (
                  <div className="py-10 text-center text-sm text-slate-500">
                    No audits recorded across the system yet.
                  </div>
                )}
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  )
}