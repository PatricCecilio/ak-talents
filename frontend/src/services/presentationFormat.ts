// Pure helpers of the client's presentation page (no imports: the tests load this file).

export const OTHER_REASON = 'Outro motivo'

/** What the decision form must have before sending: a reason to reject, and a text with "Outro motivo". */
export function decisionProblem(decision: 'approve' | 'reject', reason: string, comment: string): string | null {
  if (decision === 'reject' && !reason) return 'Escolha o motivo da recusa.'
  if (reason === OTHER_REASON && !comment.trim()) return 'Escreva o motivo.'
  return null
}
