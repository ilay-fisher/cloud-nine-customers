// Features: F01 Cognito Auth, F02 RBAC Scope, F03 Create, F05 List, F06 Reports, F07 Delete
import type { JobRequest, Report, PersonaId } from '../types'
import { HttpError, pollForReports } from './polling'
import { createExpiry } from './session'

const API_URL = (import.meta.env.VITE_API_URL || 'https://0yr75qeir3.execute-api.us-east-1.amazonaws.com').replace(/\/$/, '')
const REGION = import.meta.env.VITE_AWS_REGION || 'us-east-1'
const CLIENT_ID = import.meta.env.VITE_USER_POOL_CLIENT_ID || ''
const COGNITO_ENDPOINT = `https://cognito-idp.${REGION}.amazonaws.com/`

const TOKEN_KEY = 'c9_id_token'
const EMAIL_KEY = 'c9_user_email'

export interface AuthSession {
  email: string
  idToken: string
}

export interface JobSummary {
  jobId: string
  userId?: string
  url: string
  goal?: string
  viewport?: string
  personas?: PersonaId[]
  status: string
  createdAt?: string
  overallUxScore?: number
  uxScore?: number
}

export interface JobsListResponse {
  jobs: JobSummary[]
  role: 'admin' | 'user'
  isAdmin: boolean
}

export function getSavedSession(): AuthSession | null {
  const idToken = localStorage.getItem(TOKEN_KEY)
  const email = localStorage.getItem(EMAIL_KEY)
  if (!idToken || !email) return null
  return { email, idToken }
}

export function signOut(): void {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(EMAIL_KEY)
}

async function cognitoCall(target: string, body: Record<string, unknown>) {
  const res = await fetch(COGNITO_ENDPOINT, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/x-amz-json-1.1',
      'X-Amz-Target': `AWSCognitoIdentityProviderService.${target}`,
    },
    body: JSON.stringify(body),
  })
  const data = await res.json()
  if (!res.ok) {
    throw new Error(data.message || data.__type || 'Cognito request failed')
  }
  return data
}

export async function signUp(email: string, password: string): Promise<void> {
  await cognitoCall('SignUp', {
    ClientId: CLIENT_ID,
    Username: email,
    Password: password,
    UserAttributes: [{ Name: 'email', Value: email }],
  })
}

export async function confirmSignUp(email: string, code: string): Promise<void> {
  await cognitoCall('ConfirmSignUp', {
    ClientId: CLIENT_ID,
    Username: email,
    ConfirmationCode: code.trim(),
  })
}

export async function signIn(email: string, password: string): Promise<AuthSession> {
  const data = await cognitoCall('InitiateAuth', {
    AuthFlow: 'USER_PASSWORD_AUTH',
    ClientId: CLIENT_ID,
    AuthParameters: {
      USERNAME: email,
      PASSWORD: password,
    },
  })
  const idToken: string | undefined = data?.AuthenticationResult?.IdToken
  if (!idToken) {
    throw new Error('Authentication did not return an ID token')
  }
  localStorage.setItem(TOKEN_KEY, idToken)
  localStorage.setItem(EMAIL_KEY, email)
  return { email, idToken }
}

function authHeaders(): Record<string, string> {
  const session = getSavedSession()
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (session?.idToken) {
    headers['Authorization'] = `Bearer ${session.idToken}`
  }
  return headers
}

const expired = createExpiry(() => authHeaders().Authorization, signOut)

export async function listJobs(scope: 'mine' | 'all' = 'mine'): Promise<JobsListResponse> {
  const qs = scope === 'all' ? '?scope=all' : '?scope=mine'
  const headers = authHeaders()
  const res = await fetch(`${API_URL}/jobs${qs}`, {
    method: 'GET',
    headers,
  })
  if (res.status === 401) throw expired(headers.Authorization)
  const data = await res.json()
  if (!res.ok) {
    throw new Error(data.error || `Failed to load history (${res.status})`)
  }
  return {
    jobs: Array.isArray(data.jobs) ? data.jobs : [],
    role: data.role === 'admin' ? 'admin' : 'user',
    isAdmin: Boolean(data.isAdmin),
  }
}

export async function getJobReports(jobId: string): Promise<Report[]> {
  const headers = authHeaders()
  const res = await fetch(`${API_URL}/jobs/${encodeURIComponent(jobId)}`, {
    method: 'GET',
    headers,
  })
  if (res.status === 401) throw expired(headers.Authorization)
  const data = await res.json().catch(() => null)
  if (!res.ok || !data) {
    throw new Error(data?.error || `Failed to load report (${res.status})`)
  }
  return Array.isArray(data.reports) ? data.reports : []
}

export async function submitJob(req: JobRequest): Promise<{ jobId: string }> {
  const headers = authHeaders()
  const res = await fetch(`${API_URL}/jobs`, {
    method: 'POST',
    headers,
    body: JSON.stringify(req),
  })
  if (res.status === 401) throw expired(headers.Authorization)
  const data = await res.json()
  if (!res.ok) {
    throw new Error(data.error || `Failed to create job (${res.status})`)
  }
  return { jobId: data.jobId }
}

export async function pollReports(
  jobId: string,
  personas: PersonaId[],
  isCancelled?: () => boolean,
): Promise<Report[]> {
  return pollForReports(async () => {
    const headers = authHeaders()
    const res = await fetch(`${API_URL}/jobs/${encodeURIComponent(jobId)}`, {
      method: 'GET',
      headers,
    })
    if (res.status === 401) throw expired(headers.Authorization)
    if (!res.ok) {
      const data = await res.json().catch(() => null)
      throw new HttpError(res.status, data?.error || data?.message || `Failed to load report (${res.status})`)
    }
    const data = await res.json()
    return { status: data.status, reports: Array.isArray(data.reports) ? data.reports : [] }
  }, personas.length, undefined, isCancelled)
}

export async function getReport(jobId: string, personaId: PersonaId): Promise<Report> {
  const reports = await getJobReports(jobId)
  const found = reports.find((r: Report) => r.personaId === personaId)
  if (!found) {
    throw new Error(`Report for ${personaId} not found`)
  }
  return found
}

export async function deleteJob(
  jobId: string,
): Promise<{ deleted: boolean; deletedDbItems: number; deletedS3Objects: number }> {
  const headers = authHeaders()
  const res = await fetch(`${API_URL}/jobs/${encodeURIComponent(jobId)}`, {
    method: 'DELETE',
    headers,
  })
  if (res.status === 401) throw expired(headers.Authorization)
  const data = await res.json()
  if (!res.ok) {
    throw new Error(data.error || `Failed to delete job (${res.status})`)
  }
  return data
}