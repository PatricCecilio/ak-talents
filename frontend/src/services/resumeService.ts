import type { ResumeFile, ResumeLink, ResumeUploadTicket } from '../types/user'
import { ApiError, apiRequest } from './api'
import { UPLOAD_NETWORK_ERROR, resumeFileError } from './resumeFile'

// The file goes straight to the private bucket (the API only signs the upload and then checks what arrived).
async function sendToBucket(ticket: ResumeUploadTicket, file: File): Promise<void> {
  let response: Response
  try {
    response = await fetch(ticket.upload_url, { method: ticket.method, headers: ticket.headers, body: file })
  } catch {
    throw new ApiError(0, UPLOAD_NETWORK_ERROR)
  }
  if (!response.ok) throw new ApiError(response.status, UPLOAD_NETWORK_ERROR)
}

async function upload<T = ResumeFile>(basePath: string, file: File, auth: boolean): Promise<T> {
  const problem = resumeFileError(file)
  if (problem) throw new ApiError(422, problem)
  const ticket = await apiRequest<ResumeUploadTicket>(`${basePath}/upload`, {
    method: 'POST',
    body: { file_name: file.name, size: file.size },
    auth,
  })
  await sendToBucket(ticket, file)
  return apiRequest<T>(`${basePath}/confirm`, { method: 'POST', body: { upload_id: ticket.upload_id }, auth })
}

/** "Meu perfil": attach or replace the signed-in candidate's file (the previous one is deleted). */
export function uploadOwnResume(file: File): Promise<ResumeFile> {
  return upload('/candidates/me/resume', file, true)
}

export function removeOwnResume(): Promise<void> {
  return apiRequest<void>('/candidates/me/resume', { method: 'DELETE' })
}

export function getOwnResumeLink(): Promise<ResumeLink> {
  return apiRequest<ResumeLink>('/candidates/me/resume/link')
}

/** Public application form: the token from the form's answer allows one file, within one hour. */
export function uploadPublicResume(token: string, file: File): Promise<ResumeFile> {
  return upload(`/public/applications/${token}/resume`, file, false)
}

/** Opens (downloads) a file from a short-lived link without leaving the page. */
export function openResumeLink(link: ResumeLink): void {
  window.location.assign(link.url)
}

// --- panel (AK team): the same access rule as the page it is on, the application or the candidate profile ---------

export type PanelResumeSource = { kind: 'application'; id: number } | { kind: 'candidate'; id: number }

function panelResumePath(source: PanelResumeSource): string {
  return source.kind === 'application' ? `/panel/applications/${source.id}/resume` : `/panel/candidates/${source.id}/resume`
}

/** A fresh 5-minute link. inline: PDF and photos shown in the page; Word files always download. */
export function getPanelResumeLink(source: PanelResumeSource, view: 'inline' | 'download'): Promise<ResumeLink> {
  return apiRequest<ResumeLink>(`${panelResumePath(source)}/link?view=${view}`)
}

/** Attach or replace the candidate's file (same checks as the candidate's own upload; records who attached it). */
export function uploadPanelResume(source: PanelResumeSource, file: File): Promise<ResumeFile> {
  return upload(panelResumePath(source), file, true)
}

export function removePanelResume(source: PanelResumeSource): Promise<void> {
  return apiRequest<void>(panelResumePath(source), { method: 'DELETE' })
}

/** Opens the file in a new tab (full screen). Falls back to this tab when the browser blocks new tabs. */
export function openResumeInNewTab(link: ResumeLink): void {
  const opened = window.open(link.url, '_blank')
  if (opened) opened.opener = null
  else window.location.assign(link.url)
}

/** Version without contacts for the client link (its own file: the candidate's file is not touched). */
export function uploadClientResume<T>(applicationId: number, file: File): Promise<T> {
  return upload<T>(`/recruiter/applications/${applicationId}/client-resume`, file, true)
}
