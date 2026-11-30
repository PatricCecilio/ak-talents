import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { createClientLink, getClientLink, revokeClientLink, whatsappShareLink } from '../services/clientLinkService'
import { formatDateTime } from '../services/pipelineFormat'
import type { ClientLinkState, FinalistReadiness } from '../types/pipeline'
import { PANEL_BASE } from './panelFormat'
import { panelButton, panelFocus } from './panelStyles'

const DAY_OPTIONS = [7, 15, 30]

const RESUME_LABELS: Record<FinalistReadiness['resume'], [string, boolean]> = {
  original: ['Currículo conferido', true],
  redacted: ['Currículo sem contatos', true],
  none: ['Sem currículo', false],
  outdated: ['Currículo mudou: conferir', false],
}

function Check({ ok, children }: { ok: boolean; children: string }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold ${ok ? 'bg-emerald-50 text-emerald-800' : 'bg-gold-50 text-gold-800'}`}>
      {ok ? '✓' : '!'} {children}
    </span>
  )
}

// "Link para o cliente" of a job: the finalists' readiness, the link (shown once), WhatsApp, turning it off, the log.
export function ClientLinkPanel({ jobId, jobTitle }: { jobId: number; jobTitle: string }) {
  const [state, setState] = useState<ClientLinkState | null>(null)
  const [created, setCreated] = useState<{ url: string; expiresAt: string } | null>(null)
  const [days, setDays] = useState(15)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [copied, setCopied] = useState(false)
  const [confirmNew, setConfirmNew] = useState(false)

  useEffect(() => {
    let active = true
    getClientLink(jobId)
      .then((response) => {
        if (!active) return
        setState(response)
        setDays(response.default_days)
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : 'Não foi possível carregar o link.')
      })
    return () => {
      active = false
    }
  }, [jobId])

  async function generate() {
    setBusy(true)
    setError('')
    setConfirmNew(false)
    try {
      const response = await createClientLink(jobId, days)
      setState(response.state)
      setCreated({ url: response.url, expiresAt: response.state.active?.expires_at ?? '' })
      setCopied(false)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Não foi possível gerar o link.')
    } finally {
      setBusy(false)
    }
  }

  async function revoke() {
    setBusy(true)
    setError('')
    try {
      setState(await revokeClientLink(jobId))
      setCreated(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Não foi possível desativar o link.')
    } finally {
      setBusy(false)
    }
  }

  async function copy() {
    if (!created) return
    try {
      await navigator.clipboard.writeText(created.url)
      setCopied(true)
    } catch {
      setError('Não foi possível copiar. Selecione o endereço e copie.')
    }
  }

  if (!state) return <p className="text-sm text-ink-600">{error || 'Carregando…'}</p>

  const missing = state.finalists.filter((item) => !item.summary_approved || !item.opinion_ready).length
  const generator = (
    <div className="grid gap-3 rounded-xl border border-[#e7e1d6] p-4">
      <label className="grid gap-1.5 text-sm font-semibold text-ink-800 sm:max-w-xs">
        Validade
        <select value={days} onChange={(event) => setDays(Number(event.target.value))} className={`h-11 rounded-lg border border-slate-300 bg-white px-3 text-base ${panelFocus}`}>
          {[...new Set([...DAY_OPTIONS, state.default_days])].sort((a, b) => a - b).map((value) => (
            <option key={value} value={value}>
              {value} dias
            </option>
          ))}
        </select>
      </label>
      {confirmNew ? (
        <div className="grid gap-2 rounded-lg bg-gold-50 p-3 text-sm text-gold-800">
          <p>O link atual vai parar de funcionar. Quem tiver o link antigo precisa do novo.</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" className={panelButton.navy} disabled={busy} onClick={() => void generate()}>
              Gerar novo link
            </button>
            <button type="button" className={panelButton.outline} onClick={() => setConfirmNew(false)}>
              Cancelar
            </button>
          </div>
        </div>
      ) : (
        <button
          type="button"
          className={`${panelButton.navy} sm:w-fit`}
          disabled={busy || !state.finalists.length}
          onClick={() => (state.active ? setConfirmNew(true) : void generate())}
        >
          {busy ? 'Gerando…' : state.active ? 'Gerar novo link' : 'Gerar link para o cliente'}
        </button>
      )}
    </div>
  )

  return (
    <div className="grid gap-4">
      <p className="text-sm leading-6 text-ink-700">
        Um link sem login com os candidatos em “Enviado ao cliente”: nome, resumo aprovado, parecer e o currículo que você
        escolher. Sem telefone, e-mail ou endereço. O cliente aprova ou reprova ali mesmo, e você recebe o aviso no painel.
      </p>

      <section className="grid gap-2">
        <h3 className="text-sm font-bold text-ink-950">Finalistas no link ({state.finalists.length})</h3>
        {state.finalists.length ? (
          <ul className="grid gap-2">
            {state.finalists.map((item) => (
              <li key={item.application_id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-[#faf8f4] px-3 py-2">
                <Link to={`${PANEL_BASE}/candidaturas/${item.application_id}`} className={`font-semibold text-ink-950 hover:text-gold-800 ${panelFocus}`}>
                  {item.name} <span className="font-normal text-ink-600">· {item.stage_label}</span>
                </Link>
                <span className="flex flex-wrap gap-1.5">
                  <Check ok={item.opinion_ready}>Parecer</Check>
                  <Check ok={item.summary_approved}>{item.summary_approved ? 'Resumo aprovado' : 'Sem resumo aprovado'}</Check>
                  <Check ok={RESUME_LABELS[item.resume][1]}>{RESUME_LABELS[item.resume][0]}</Check>
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-ink-600">Nenhum candidato em “Enviado ao cliente” nesta vaga.</p>
        )}
        {missing ? <p className="text-xs text-gold-800">{missing === 1 ? '1 candidato aparece' : `${missing} candidatos aparecem`} sem resumo aprovado ou parecer completo.</p> : null}
      </section>

      {created ? (
        <section className="grid gap-3 rounded-xl border border-emerald-200 bg-emerald-50 p-4">
          <p className="text-sm font-bold text-emerald-900">Link pronto. Copie ou envie agora.</p>
          <label className="sr-only" htmlFor="client-link-url">
            Link para o cliente
          </label>
          <input
            id="client-link-url"
            readOnly
            value={created.url}
            onFocus={(event) => event.target.select()}
            className="h-11 w-full min-w-0 rounded-lg border border-emerald-200 bg-white px-3 text-sm text-ink-900"
          />
          <div className="flex flex-wrap gap-2">
            <button type="button" className={copied ? `${panelButton.navy} bg-emerald-700 hover:bg-emerald-700` : panelButton.navy} onClick={() => void copy()}>
              {copied ? 'Copiado ✓' : 'Copiar'}
            </button>
            <a
              href={whatsappShareLink(jobTitle, created.url, created.expiresAt)}
              target="_blank"
              rel="noopener noreferrer"
              className={`inline-flex min-h-11 items-center justify-center rounded-lg border border-emerald-300 bg-white px-4 text-sm font-semibold text-emerald-800 hover:bg-emerald-100 ${panelFocus}`}
            >
              Enviar no WhatsApp
            </a>
          </div>
          <p className="text-xs leading-5 text-emerald-900">
            Por segurança, o endereço completo só aparece agora. Para reenviar depois, gere um novo (o anterior deixa de funcionar).
          </p>
        </section>
      ) : null}

      {state.active ? (
        <section className="grid gap-2 rounded-xl border border-[#e7e1d6] p-4 text-sm">
          <p className="font-bold text-ink-950">Link ativo</p>
          <p className="text-ink-700">
            Criado por {state.active.created_by_name ?? 'Equipe AK'} em {formatDateTime(state.active.created_at)} · válido até {formatDateTime(state.active.expires_at)}
          </p>
          <p className="text-ink-700">
            {state.active.view_count === 1 ? '1 acesso' : `${state.active.view_count} acessos`}
            {state.active.last_viewed_at ? ` · último em ${formatDateTime(state.active.last_viewed_at)}` : ' · ainda não aberto'}
          </p>
          <button type="button" className={`${panelButton.outline} sm:w-fit`} disabled={busy} onClick={() => void revoke()}>
            Desativar link
          </button>
        </section>
      ) : null}

      {generator}
      {error ? (
        <p role="alert" className="text-sm font-semibold text-red-700">
          {error}
        </p>
      ) : null}

      {state.events.length ? (
        <details className="rounded-lg bg-[#faf8f4] px-3 py-2">
          <summary className={`cursor-pointer text-sm font-semibold text-ink-800 ${panelFocus}`}>Acessos e decisões ({state.events.length})</summary>
          <ol className="mt-2 grid gap-1.5 text-sm">
            {state.events.map((event, index) => (
              <li key={`${event.at}-${index}`} className="text-ink-700">
                <span className="text-ink-600">{formatDateTime(event.at)}</span> · {event.label}
                {event.candidate_name ? ` · ${event.candidate_name}` : ''}
                {event.is_bot ? ' (prévia do link, não conta como acesso)' : ''}
                {event.kind === 'decision' && event.detail ? <span className="block pl-4 text-ink-600">“{event.detail}”</span> : null}
              </li>
            ))}
          </ol>
        </details>
      ) : null}
    </div>
  )
}
