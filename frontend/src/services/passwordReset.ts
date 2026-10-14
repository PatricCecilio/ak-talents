// "Esqueci minha senha": pure helpers (no runtime imports: the tests load this file directly).

export const FORGOT_PASSWORD_PATH = '/esqueci-senha'
export const RESET_PASSWORD_PATH = '/redefinir-senha'
export const MIN_PASSWORD_LENGTH = 8

/** Doors that have a password login (the company portal is closed). */
const FORGOT_DOORS = ['candidato', 'equipe', 'recrutamento'] as const
export type ForgotDoor = (typeof FORGOT_DOORS)[number]

const BACK_TO_LOGIN: Record<ForgotDoor, string> = {
  candidato: '/entrar/candidato',
  equipe: '/equipe',
  recrutamento: '/recrutamento',
}

/** Link shown under the login form ("?acesso=" only remembers where to go back). */
export function forgotPasswordLink(door: string): string | null {
  return (FORGOT_DOORS as readonly string[]).includes(door) ? `${FORGOT_PASSWORD_PATH}?acesso=${door}` : null
}

export function backToLogin(door: string | null | undefined): string {
  return (FORGOT_DOORS as readonly string[]).includes(door ?? '') ? BACK_TO_LOGIN[door as ForgotDoor] : '/entrar'
}

/** The link token travels in the "#" part (never sent to servers or analytics): "#token=abc". */
export function tokenFromHash(hash: string): string | null {
  const value = new URLSearchParams(hash.replace(/^#/, '')).get('token')?.trim() ?? ''
  return /^[A-Za-z0-9_-]{20,200}$/.test(value) ? value : null
}

/** Login page returned by the API; anything unexpected falls back to the chooser. */
export function safeLoginPath(path: unknown): string {
  return typeof path === 'string' && ['/entrar/candidato', '/entrar/empresa', '/recrutamento', '/equipe'].includes(path) ? path : '/entrar'
}

export function newPasswordError(password: string, confirmation: string): string {
  if (password.length < MIN_PASSWORD_LENGTH) return `A senha precisa ter pelo menos ${MIN_PASSWORD_LENGTH} caracteres.`
  if (password !== confirmation) return 'As duas senhas não são iguais.'
  return ''
}
