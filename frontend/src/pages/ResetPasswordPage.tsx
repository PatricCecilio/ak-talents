import type { FormEvent } from 'react'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { FormField } from '../components/FormField'
import { Alert, Button } from '../components/ui'
import { AuthLayout } from '../layouts/AuthLayout'
import { resetPassword } from '../services/authService'
import { FORGOT_PASSWORD_PATH, newPasswordError, safeLoginPath, tokenFromHash } from '../services/passwordReset'

const linkClass = 'font-bold text-brand-700 underline underline-offset-2 hover:text-brand-600'

// Link from the e-mail: new password (twice). Afterwards every old session is closed and the person goes to their login.
export function ResetPasswordPage() {
  const navigate = useNavigate()
  const [token] = useState(() => tokenFromHash(window.location.hash))
  // Then take it out of the address bar (history, screenshots, shared screens).
  useEffect(() => {
    if (window.location.hash) window.history.replaceState(window.history.state, '', window.location.pathname)
  }, [])
  const [password, setPassword] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [error, setError] = useState('')
  const [isLoading, setIsLoading] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const problem = newPasswordError(password, confirmation)
    if (problem) {
      setError(problem)
      return
    }
    if (!token) return
    setError('')
    setIsLoading(true)
    try {
      const response = await resetPassword(token, password)
      navigate(safeLoginPath(response.login_path), { replace: true, state: { message: response.message } })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Não foi possível salvar a nova senha.')
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <AuthLayout title="Criar nova senha" subtitle="Depois de salvar, as sessões abertas são encerradas." showHighlights={false}>
      <meta name="robots" content="noindex, nofollow" />
      {!token ? (
        <div className="grid gap-5">
          <Alert tone="error">Este link não está completo ou não vale mais.</Alert>
          <Link to={FORGOT_PASSWORD_PATH} className={linkClass}>
            Pedir um novo link
          </Link>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="grid gap-5" noValidate>
          {error ? (
            <Alert tone="error">
              {error}{' '}
              {error.startsWith('Este link') ? (
                <Link to={FORGOT_PASSWORD_PATH} className={linkClass}>
                  Pedir um novo link
                </Link>
              ) : null}
            </Alert>
          ) : null}
          <FormField id="new-password" label="Nova senha" type="password" value={password} placeholder="Pelo menos 8 caracteres" autoComplete="new-password" onChange={setPassword} />
          <FormField id="new-password-confirmation" label="Repita a nova senha" type="password" value={confirmation} placeholder="Digite de novo" autoComplete="new-password" onChange={setConfirmation} />
          <p className="-mt-2 text-xs text-ink-600">Contas da equipe AK precisam de pelo menos 12 caracteres.</p>
          <Button type="submit" isLoading={isLoading} className="h-12">
            Salvar nova senha
          </Button>
        </form>
      )}
    </AuthLayout>
  )
}
