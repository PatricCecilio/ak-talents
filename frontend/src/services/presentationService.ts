import type { ResumeLink } from '../types/user'
import { apiRequest } from './api'

export { OTHER_REASON, decisionProblem } from './presentationFormat'

// Presentation link for the client company (no login). The token is the only key: never sent anywhere else.

export interface PresentationOpinion {
  recommendation_label: string | null
  strengths: string | null
  concerns: string | null
  availability: string | null
  salary_expectation: string | null
  comment: string | null
}

export interface PresentationCandidate {
  application_id: number
  name: string
  summary: string | null
  opinion: PresentationOpinion | null
  resume: { type: string; name: string } | null
  status: 'pending' | 'approved' | 'rejected'
  decided_at: string | null
  decision_reason: string | null
  decided_on_link: boolean
}

export interface Presentation {
  job_title: string
  company_name: string
  expires_at: string
  candidates: PresentationCandidate[]
  approve_reasons: string[]
  reject_reasons: string[]
}

export interface DecisionPayload {
  decision: 'approve' | 'reject'
  reason?: string
  comment?: string
}

const base = (token: string) => `/public/presentations/${encodeURIComponent(token)}`

export function getPresentation(token: string): Promise<Presentation> {
  return apiRequest<Presentation>(base(token), { auth: false })
}

export function getPresentationResume(token: string, applicationId: number): Promise<ResumeLink> {
  return apiRequest<ResumeLink>(`${base(token)}/applications/${applicationId}/resume/link`, { auth: false })
}

export function decideOnPresentation(token: string, applicationId: number, payload: DecisionPayload): Promise<PresentationCandidate> {
  return apiRequest<PresentationCandidate>(`${base(token)}/applications/${applicationId}/decision`, { method: 'POST', body: payload, auth: false })
}
