import type { ClientLinkCreated, ClientLinkState, ClientResumeState, NotificationsResponse } from '../types/pipeline'
import { apiRequest } from './api'
import { uploadClientResume } from './resumeService'

export { whatsappShareLink } from './clientLinkFormat'

// Presentation link for the client (panel side) and the notices it creates.

export function getClientLink(jobId: number): Promise<ClientLinkState> {
  return apiRequest<ClientLinkState>(`/recruiter/jobs/${jobId}/client-link`)
}

/** A new link (the previous one stops working). The full address comes only in this answer. */
export function createClientLink(jobId: number, days: number): Promise<ClientLinkCreated> {
  return apiRequest<ClientLinkCreated>(`/recruiter/jobs/${jobId}/client-link`, { method: 'POST', body: { days } })
}

export function revokeClientLink(jobId: number): Promise<ClientLinkState> {
  return apiRequest<ClientLinkState>(`/recruiter/jobs/${jobId}/client-link`, { method: 'DELETE' })
}

export function showOriginalToClient(applicationId: number): Promise<ClientResumeState> {
  return apiRequest<ClientResumeState>(`/recruiter/applications/${applicationId}/client-resume/original`, { method: 'POST' })
}

export function hideResumeFromClient(applicationId: number): Promise<ClientResumeState> {
  return apiRequest<ClientResumeState>(`/recruiter/applications/${applicationId}/client-resume`, { method: 'DELETE' })
}

export function uploadRedactedResume(applicationId: number, file: File): Promise<ClientResumeState> {
  return uploadClientResume<ClientResumeState>(applicationId, file)
}

export function getNotifications(): Promise<NotificationsResponse> {
  return apiRequest<NotificationsResponse>('/panel/notifications')
}

export function readNotification(id: number): Promise<NotificationsResponse> {
  return apiRequest<NotificationsResponse>(`/panel/notifications/${id}/read`, { method: 'POST' })
}

export function readAllNotifications(): Promise<NotificationsResponse> {
  return apiRequest<NotificationsResponse>('/panel/notifications/read-all', { method: 'POST' })
}
