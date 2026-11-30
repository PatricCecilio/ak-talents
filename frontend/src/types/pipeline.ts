import type { ResumeFile } from './user'

export type StageValue =
  | 'new'
  | 'screening'
  | 'ak_interview'
  | 'finalist'
  | 'client_approved'
  | 'client_rejected'
  | 'hired'
  | 'rejected'
  | 'withdrawn'

export interface StageOption {
  value: StageValue
  label: string
}

export interface RecruiterJobSummary {
  id: number
  title: string
  company_name: string
  location: string | null
  status: string
  is_active: boolean
  recruiter_id: number | null
  recruiter_name: string | null
  stage_counts: Record<StageValue, number>
  active_count: number
  finalists_waiting: number
  openings?: number | null
}

export interface RecruiterJobsResponse {
  finalist_alert_days: number
  jobs: RecruiterJobSummary[]
}

export interface ApplicationCard {
  id: number
  candidate_name: string
  city: string | null
  neighborhood: string | null
  experience_years?: number | null
  stage: StageValue
  stage_label: string
  stage_updated_at: string
  screening_status: string
  screening_score: number | null
  created_at: string
  waiting_client_too_long: boolean
  /** Another application of the same job has the same phone or e-mail (warning only). */
  possible_duplicate?: boolean
  is_hidden?: boolean
  allowed_next_stages: StageOption[]
}

export interface JobPipelineResponse {
  finalist_alert_days: number
  /** Admin only: applications of this job that were hidden. */
  hidden_count?: number
  job: RecruiterJobSummary
  applications: ApplicationCard[]
}

export interface StageHistoryEntry {
  from_stage: StageValue | null
  from_stage_label: string | null
  to_stage: StageValue
  to_stage_label: string
  changed_by_name: string | null
  changed_by_role: string
  note: string | null
  created_at: string
}

export interface ApplicationNote {
  id: number
  body: string
  author_name: string | null
  created_at: string
  kind?: string
  kind_label?: string
}

export interface ApplicationDetail {
  id: number
  job_id: number
  job_title: string
  company_name: string
  created_at: string
  stage: StageValue
  stage_label: string
  stage_updated_at: string
  finalist_summary: string | null
  /** AK opinion after the interview (current version and the earlier ones). */
  opinion: OpinionState
  /** Summary for the client, drafted by AI and approved by the team. */
  ai_summary: AISummaryState
  /** What the client sees of the résumé on the presentation link. */
  client_resume: ClientResumeState
  /** "Versão AK Talent" of the résumé (AI draft, edited and approved by the team). */
  ai_resume: AIResumeState
  cover_letter: string | null
  is_hidden: boolean
  candidate: {
    name: string
    email: string | null
    phone: string | null
    city: string | null
    neighborhood: string | null
    desired_role: string | null
    experience_years: number | null
    /** From the candidate's profile; suggested in the opinion form. */
    salary_expectation?: number | null
    skills: string | null
    linkedin_url: string | null
    portfolio_url: string | null
    resume_url?: string | null
    /** Uploaded résumé file (open it with "Ver currículo"). */
    resume_file?: ResumeFile | null
    has_account: boolean
  }
  screening: {
    status: string
    score: number | null
    summary: string | null
    completed_at: string | null
    answers: Array<{ question: string; answer: string }>
  }
  history: StageHistoryEntry[]
  notes: ApplicationNote[]
  allowed_next_stages: StageOption[]
  other_active_count: number
  job_openings?: number | null
  possible_duplicate?: boolean
}

export interface StageMovePayload {
  to_stage: StageValue
  note?: string
  /** Needed to send to the client an opinion that says "Não recomendo". */
  confirm_not_recommended?: boolean
  close_other_active?: boolean
  close_job?: boolean
}

export interface StageMoveResponse {
  application_id: number
  stage: StageValue
  stage_label: string
  stage_updated_at: string
  allowed_next_stages: StageOption[]
  closed_others_count: number
  job_closed?: boolean
}

export type Recommendation = 'recommend' | 'recommend_with_reservations' | 'not_recommend'

export interface Opinion {
  version: number
  strengths: string | null
  concerns: string | null
  availability: string | null
  salary_expectation: string | null
  recommendation: Recommendation | null
  recommendation_label: string | null
  comment: string | null
  author_name: string | null
  created_at: string
  /** Version 1 brought from the old free-text opinion: no recommendation yet. */
  imported: boolean
}

export interface OpinionState {
  opinion: Opinion | null
  /** Earlier versions, newest first. */
  history: Opinion[]
  can_edit: boolean
}

export interface OpinionPayload {
  strengths: string
  concerns?: string
  availability?: string
  salary_expectation?: string
  recommendation: Recommendation
  comment?: string
  based_on_version: number | null
}

export interface AISummary {
  version: number
  body: string
  status: 'draft' | 'approved'
  /** ai (generated) or edit (written from an approved version). */
  origin: 'ai' | 'edit'
  opinion_version: number | null
  resume_use: string | null
  /** Why the résumé was not sent to the AI (null when its text was used). */
  resume_note: string | null
  model: string | null
  input_tokens: number | null
  output_tokens: number | null
  created_by_name: string | null
  created_at: string
  edited_by_name: string | null
  edited_at: string | null
  approved_by_name: string | null
  approved_at: string | null
}

export interface AISummaryState {
  /** Latest version (draft or approved). */
  current: AISummary | null
  /** Latest approved version: what the client sees. */
  approved: AISummary | null
  available: boolean
  can_generate: boolean
  blocker: string | null
  /** The opinion changed after the approved summary was written. */
  opinion_changed: boolean
  versions: number
}

export interface ClientResume {
  /** original (checked file), redacted (attached version without contacts) or ak ("versão AK Talent"). */
  mode: 'original' | 'redacted' | 'ak'
  name: string | null
  type: string | null
  size: number | null
  set_by_name: string | null
  set_at: string | null
  /** False when the candidate sent another file after the check. */
  valid: boolean
}

export interface ClientResumeState {
  current: ClientResume | null
  original_available: boolean
}

export interface ClientLinkInfo {
  created_at: string
  expires_at: string
  created_by_name: string | null
  view_count: number
  last_viewed_at: string | null
}

export interface FinalistReadiness {
  application_id: number
  name: string
  stage: StageValue
  stage_label: string
  opinion_ready: boolean
  summary_approved: boolean
  resume: 'original' | 'redacted' | 'none' | 'outdated'
}

export interface LinkEvent {
  kind: string
  label: string
  candidate_name: string | null
  detail: string | null
  is_bot: boolean
  at: string
}

export interface ClientLinkState {
  active: ClientLinkInfo | null
  default_days: number
  finalists: FinalistReadiness[]
  events: LinkEvent[]
}

export interface ClientLinkCreated {
  /** Shown only now: the API keeps just a hash of the token. */
  url: string
  state: ClientLinkState
}

export interface PanelNotification {
  id: number
  kind: string
  message: string
  job_id: number | null
  application_id: number | null
  created_at: string
  read: boolean
}

export interface NotificationsResponse {
  unread: number
  items: PanelNotification[]
}

export interface ResumeExperience {
  role: string
  company: string
  period: string
  location: string
  highlights: string[]
}

export interface ResumeContent {
  summary: string
  experiences: ResumeExperience[]
  education: Array<{ course: string; institution: string; period: string }>
  courses: string[]
  skills: string[]
  languages: Array<{ language: string; level: string }>
}

export interface AIResume {
  version: number
  content: ResumeContent
  status: 'draft' | 'approved'
  /** text (cleaned text), image (full image sent), edit (new draft from an approved one). */
  source: 'text' | 'image' | 'edit'
  image_sent: boolean
  page_count: number | null
  /** Contact data found in the text: approval is blocked while any. */
  contacts_found: string[]
  model: string | null
  input_tokens: number | null
  output_tokens: number | null
  created_by_name: string | null
  created_at: string
  edited_by_name: string | null
  edited_at: string | null
  approved_by_name: string | null
  approved_at: string | null
}

export interface AIResumeState {
  current: AIResume | null
  approved: AIResume | null
  available: boolean
  resume_kind: 'text' | 'image' | 'doc' | 'none'
  blocker: string | null
  max_pages: number
}
