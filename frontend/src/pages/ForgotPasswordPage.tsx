import type { FormEvent } from 'react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { FormField } from '../components/FormField'
import { Alert, Button } from '../components/ui'
import { useFeatures } from '../hooks/useFeatures'
import { AuthLayout } from '../layouts/AuthLayout'
import { requestPasswordReset } from '../services/authService'
import { backToLogin } from '../services/passwordReset'

const linkClass = 'font-bold text-brand-700 underline underline-offset-2 hover:text-brand-600'

export const PASSWORD_RESET_OFF_MESSAGE =
  'A recuperação de senha por e-mail ainda não está disponível. Fale com a AK Talent para recuperar o acesso.'

// "Esqueci minha senha" (candidates and the AK team). The answer never says whether the account exists.
export function ForgotPasswordPage() {
  const [searchParams] = useSearchParams()
  const loginPath = backToLogin(searchParams.get('acesso'))
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState('')
  const [error, setError] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const features = useFeatures()
  // Opened by its address while e-mail sending is off: say so instead of a form that cannot work.
  const isOff = features.loaded && !features.password_reset

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    setIsLoading(true)
    try {
      const response = await requestPasswordReset(email.trim())
      setSent(response.message)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Não foi possível enviar agora. Tente novamente em alguns minutos.')
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <AuthLayout
      title="Esqueci minha senha"
      subtitle={isOff ? 'Recuperar o acesso à sua conta.' : 'Enviamos um link para você criar uma nova senha.'}
      showHighlights={false}
    >
      <meta name="robots" content="noindex, nofollow" />
      {isOff ? (
        <div className="grid gap-5">
          <Alert tone="info">{PASSWORD_RESET_OFF_MESSAGE}</Alert>
          <Link to={loginPath} className={linkClass}>
            Voltar para o login
          </Link>
        </div>
      ) : sent ? (
        <div className="grid gap-5">
          <Alert tone="success">{sent}</Alert>
          <p className="text-sm text-ink-600">O link vale por 30 minutos e só pode ser usado uma vez.</p>
          <Link to={loginPath} className={linkClass}>
            Voltar para o login
          </Link>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="grid gap-5">
          <p className="text-sm text-ink-600">Digite o e-mail da sua conta. Se ela existir, você recebe um link para criar uma nova senha.</p>
          {error ? <Alert tone="error">{error}</Alert> : null}
          <FormField id="email" label="E-mail" type="email" value={email} placeholder="seu@email.com" autoComplete="email" onChange={setEmail} />
          <Button type="submit" isLoading={isLoading} className="h-12">
            Enviar link
          </Button>
          <p className="text-center text-sm text-ink-600">
            Lembrou?{' '}
            <Link to={loginPath} className={linkClass}>
              Voltar para o login
            </Link>
          </p>
        </form>
      )}
    </AuthLayout>
  )
}
