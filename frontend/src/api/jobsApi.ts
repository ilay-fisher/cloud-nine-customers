import type { JobRequest, Report, PersonaId } from '../types'
import sample from '../../../worker/docs/sample-report.json'

// Mock data source: load sample report
const baseReport = sample as unknown as Report

export async function submitJob(_req: JobRequest): Promise<{ jobId: string }> {
  return { jobId: 'demo1' }
}

export async function pollReports(_jobId: string, personas: PersonaId[]): Promise<Report[]> {
  // Simulated 3s polling: returns mock reports per persona
  await new Promise((r) => setTimeout(r, 3000))
  return personas.map((p) => ({
    ...baseReport,
    personaId: p,
    videoKey: p === 'impatient_mobile_shopper' ? null : baseReport.videoKey,
  }))
}

export async function getReport(_jobId: string, personaId: PersonaId): Promise<Report> {
  return { ...baseReport, personaId, videoKey: personaId === 'impatient_mobile_shopper' ? null : baseReport.videoKey }
}
