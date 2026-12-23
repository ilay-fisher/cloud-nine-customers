import type { JobRequest, Report, PersonaId } from '../types'
import sample from '../../../worker/docs/sample-report.json'
import bargainHunter from './bargainHunterReport.json'

const baseReport = sample as unknown as Report
const bargainHunterReport = bargainHunter as unknown as Report

function mockReport(personaId: PersonaId): Report {
  if (personaId === 'bargain_hunter') {
    return { ...bargainHunterReport, personaId, steps: bargainHunterReport.steps.map((step) => ({ ...step, action: { ...step.action } })) }
  }
  return {
    ...baseReport,
    personaId,
    videoKey: personaId === 'impatient_mobile_shopper' ? null : baseReport.videoKey,
    steps: baseReport.steps.map((step) => ({ ...step, action: { ...step.action } })),
  }
}

export async function submitJob(_req: JobRequest): Promise<{ jobId: string }> {
  return { jobId: 'demo1' }
}

export async function pollReports(_jobId: string, personas: PersonaId[]): Promise<Report[]> {
  await new Promise((r) => setTimeout(r, 3000))
  return personas.map((p) => mockReport(p))
}

export async function getReport(_jobId: string, personaId: PersonaId): Promise<Report> {
  return mockReport(personaId)
}
