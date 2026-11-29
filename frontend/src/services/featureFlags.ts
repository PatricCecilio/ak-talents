// Optional features that depend on outside services (Resend, Cloudflare R2). The API says which are on
// (GET /public/features). Pure helpers: no runtime imports, so the tests load this file directly.

export interface PublicFeatures {
  /** "Esqueci minha senha" (needs RESEND_API_KEY on the API). */
  password_reset: boolean
  /** Résumé file upload (needs the STORAGE_* variables on the API). */
  resume_upload: boolean
  /** Screening questions (job tab, questions in the form, answers in the panel). Off unless SCREENING_QUESTIONS_ENABLED. */
  screening: boolean
}

/** Until the API answers (or if it fails), everything optional is off: never offer something that would fail. */
export const FEATURES_OFF: PublicFeatures = { password_reset: false, resume_upload: false, screening: false }

export function toPublicFeatures(data: unknown): PublicFeatures {
  if (typeof data !== 'object' || data === null) return FEATURES_OFF
  const value = data as Record<string, unknown>
  return {
    password_reset: value.password_reset === true,
    resume_upload: value.resume_upload === true,
    screening: value.screening === true,
  }
}
