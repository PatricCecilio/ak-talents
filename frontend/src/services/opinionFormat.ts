import type { Opinion, OpinionPayload, OpinionState, Recommendation } from '../types/pipeline'

// Same rules as the API (app/services/opinion_service.py): shown before saving, so nobody waits for an error.

export const RECOMMENDATION_OPTIONS: Array<{ value: Recommendation; label: string; tone: string }> = [
  { value: 'recommend', label: 'Recomendo', tone: 'border-emerald-500 bg-emerald-50 text-emerald-900' },
  { value: 'recommend_with_reservations', label: 'Recomendo com ressalvas', tone: 'border-gold-600 bg-gold-50 text-gold-800' },
  { value: 'not_recommend', label: 'Não recomendo', tone: 'border-red-500 bg-red-50 text-red-900' },
]

export const RECOMMENDATION_BADGE: Record<Recommendation, string> = {
  recommend: 'bg-emerald-100 text-emerald-900',
  recommend_with_reservations: 'bg-gold-100 text-gold-800',
  not_recommend: 'bg-red-100 text-red-900',
}

export const AVAILABILITY_SUGGESTIONS = ['Imediata', '15 dias', '30 dias']

export const OPINION_LIMITS = { text: 2000, short: 120 }

export interface OpinionDraft {
  recommendation: Recommendation | ''
  strengths: string
  concerns: string
  availability: string
  salaryExpectation: string
  comment: string
}

/** "Recomendo com ressalvas" and "Não recomendo" need the points of attention. */
export function concernsRequired(recommendation: Recommendation | ''): boolean {
  return recommendation === 'recommend_with_reservations' || recommendation === 'not_recommend'
}

export function formatSalarySuggestion(value: number | null | undefined): string {
  if (!value || value <= 0) return ''
  return `R$ ${value.toLocaleString('pt-BR', { maximumFractionDigits: 0 })}`
}

/** The form starts from the current version, or empty with the profile's salary expectation. */
export function draftFrom(opinion: Opinion | null, profileSalary?: number | null): OpinionDraft {
  return {
    recommendation: opinion?.recommendation ?? '',
    strengths: opinion?.strengths ?? '',
    concerns: opinion?.concerns ?? '',
    availability: opinion?.availability ?? '',
    salaryExpectation: opinion ? (opinion.salary_expectation ?? '') : formatSalarySuggestion(profileSalary),
    comment: opinion?.comment ?? '',
  }
}

/** First problem with the draft (field id and message), or null when it can be saved. */
export function draftProblem(draft: OpinionDraft): { field: string; message: string } | null {
  if (!draft.recommendation) return { field: 'opinion_recommendation', message: 'Escolha a recomendação.' }
  if (!draft.strengths.trim()) return { field: 'opinion_strengths', message: 'Escreva os pontos fortes.' }
  if (concernsRequired(draft.recommendation) && !draft.concerns.trim()) {
    return { field: 'opinion_concerns', message: 'Escreva os pontos de atenção (obrigatório com esta recomendação).' }
  }
  return null
}

const optional = (value: string) => value.trim() || undefined

export function draftPayload(draft: OpinionDraft, basedOnVersion: number | null): OpinionPayload {
  return {
    recommendation: draft.recommendation as Recommendation,
    strengths: draft.strengths.trim(),
    concerns: optional(draft.concerns),
    availability: optional(draft.availability),
    salary_expectation: optional(draft.salaryExpectation),
    comment: optional(draft.comment),
    based_on_version: basedOnVersion,
  }
}

/** Ready to go to the client: a current version with a recommendation and strengths (not the old free text). */
export function opinionReady(state: OpinionState | null | undefined): boolean {
  const opinion = state?.opinion
  return Boolean(opinion && opinion.recommendation && !opinion.imported && opinion.strengths)
}
