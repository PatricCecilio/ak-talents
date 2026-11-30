import type {
  AISummaryState,
  ApplicationDetail,
  ApplicationNote,
  JobPipelineResponse,
  OpinionPayload,
  OpinionState,
  RecruiterJobsResponse,
  StageMovePayload,
  StageMoveResponse,
} from '../types/pipeline'
import { apiRequest } from './api'

export function getRecruiterJobs(): Promise<RecruiterJobsResponse> {
  return apiRequest<RecruiterJobsResponse>('/recruiter/jobs')
}

/** includeHidden: the admin also gets the applications they hid (the API ignores it for recruiters). */
export function getJobPipeline(jobId: number, includeHidden = false): Promise<JobPipelineResponse> {
  return apiRequest<JobPipelineResponse>(`/recruiter/jobs/${jobId}/applications${includeHidden ? '?include_hidden=true' : ''}`)
}

export function getApplicationDetail(applicationId: number): Promise<ApplicationDetail> {
  return apiRequest<ApplicationDetail>(`/recruiter/applications/${applicationId}`)
}

export function moveApplication(applicationId: number, payload: StageMovePayload): Promise<StageMoveResponse> {
  return apiRequest<StageMoveResponse>(`/recruiter/applications/${applicationId}/stage`, {
    method: 'POST',
    body: payload,
  })
}

export function addApplicationNote(applicationId: number, body: string, kind = 'anotacao'): Promise<ApplicationNote> {
  return apiRequest<ApplicationNote>(`/recruiter/applications/${applicationId}/notes`, {
    method: 'POST',
    body: { body, kind },
  })
}

/** Writes the opinion or edits it: every save is a new version (the earlier ones stay in the history). */
export function saveOpinion(applicationId: number, payload: OpinionPayload): Promise<OpinionState> {
  return apiRequest<OpinionState>(`/recruiter/applications/${applicationId}/opinion`, {
    method: 'POST',
    body: payload,
  })
}

/** A new draft written by AI (only professional data is sent; the team reviews and approves it). */
export function generateAISummary(applicationId: number, useResume = true): Promise<AISummaryState> {
  return apiRequest<AISummaryState>(`/recruiter/applications/${applicationId}/ai-summary/generate`, { method: 'POST', body: { use_resume: useResume } })
}

export function editAISummary(applicationId: number, body: string, basedOnVersion: number): Promise<AISummaryState> {
  return apiRequest<AISummaryState>(`/recruiter/applications/${applicationId}/ai-summary`, {
    method: 'PUT',
    body: { body, based_on_version: basedOnVersion },
  })
}

export function approveAISummary(applicationId: number, basedOnVersion: number): Promise<AISummaryState> {
  return apiRequest<AISummaryState>(`/recruiter/applications/${applicationId}/ai-summary/approve`, {
    method: 'POST',
    body: { based_on_version: basedOnVersion },
  })
}
