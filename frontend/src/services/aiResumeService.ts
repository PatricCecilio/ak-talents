import type { AIResumeState, ResumeContent } from '../types/pipeline'
import { apiFileRequest, apiRequest } from './api'

// "Versão AK Talent" of the résumé (panel).

const base = (applicationId: number) => `/recruiter/applications/${applicationId}/ai-resume`

/** text: from the cleaned résumé text. image: the full image goes to OpenAI (only after the team confirms). */
export function generateAIResume(applicationId: number, source: 'text' | 'image', confirmImageUpload = false): Promise<AIResumeState> {
  return apiRequest<AIResumeState>(`${base(applicationId)}/generate`, { method: 'POST', body: { source, confirm_image_upload: confirmImageUpload } })
}

export function editAIResume(applicationId: number, content: ResumeContent, basedOnVersion: number): Promise<AIResumeState> {
  return apiRequest<AIResumeState>(base(applicationId), { method: 'PUT', body: { content, based_on_version: basedOnVersion } })
}

export function approveAIResume(applicationId: number, basedOnVersion: number): Promise<AIResumeState> {
  return apiRequest<AIResumeState>(`${base(applicationId)}/approve`, { method: 'POST', body: { based_on_version: basedOnVersion } })
}

/** The PDF of the content being edited (nothing saved): a blob URL for the viewer and its number of pages. */
export async function previewAIResume(applicationId: number, content: ResumeContent): Promise<{ url: string; pages: number }> {
  const { blob, headers } = await apiFileRequest(`${base(applicationId)}/preview`, { method: 'POST', body: { content } })
  return { url: URL.createObjectURL(blob), pages: Number(headers.get('X-Page-Count') ?? '0') }
}
