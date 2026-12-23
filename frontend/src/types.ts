export type Status = 'COMPLETED' | 'FAILED'

export type ActionType =
  | 'click'
  | 'type'
  | 'select'
  | 'scroll'
  | 'back'
  | 'done'
  | 'give_up'

export interface Action {
  type: ActionType
  elementId: number | null
  value?: string | number
}

export interface Step {
  stepNumber: number
  screenshotKey: string
  /** Presigned, short-lived; added by GET /jobs/{id}. */
  screenshotUrl?: string
  thought: string
  action: Action
  frictionSeverity: 'HIGH' | 'MEDIUM' | 'LOW'
  issueDescription: string
  recommendation: string
}

export interface Report {
  jobId: string
  personaId: string
  status: Status
  uxScore: number
  videoKey: string | null
  /** Presigned, short-lived; added by GET /jobs/{id}. */
  videoUrl?: string
  summary: string
  steps: Step[]
}

export type PersonaId =
  | 'non_tech_user'
  | 'impatient_mobile_shopper'
  | 'skeptical_buyer'

export interface JobRequest {
  url: string
  goal: string
  viewport: 'desktop' | 'mobile'
  personas: PersonaId[]
}

export interface PersonaInfo {
  id: PersonaId
  name: string
  description: string
}

export const PERSONAS: PersonaInfo[] = [
  { id: 'non_tech_user', name: 'Non-Tech User', description: 'Struggles with complex UI and jargon.' },
  { id: 'impatient_mobile_shopper', name: 'Impatient Mobile Shopper', description: 'Wants fast checkout on mobile; abandons slow flows.' },
  { id: 'skeptical_buyer', name: 'Skeptical Buyer', description: 'Questions trust signals, pricing, and guarantees.' },
]
