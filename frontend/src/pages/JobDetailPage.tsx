import type { FormEvent } from 'react'
import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Alert, Button, Card, PageHeader } from '../components/ui'
import { FieldError } from '../components/ui/FieldError'
import { fieldBorderClass, fieldErrorClass } from '../components/ui/fieldHelpers'
import { Container } from '../components/Container'
import { JobsLoading } from '../components/JobsLoading'
import { LoadErrorState } from '../components/LoadErrorState'
import { useFeatures } from '../hooks/useFeatures'
import { ApiError } from '../services/api'
import { RESUME_ACCEPT, RESUME_FORMATS_TEXT, formatFileSize, resumeFileError } from '../services/resumeFile'
import { uploadPublicResume } from '../services/resumeService'
import { jobHighlights } from '../services/jobFormat'
import { buildJobPreviewMeta } from '../services/jobPreviewMeta'
import { REMOTE_NOTE, buildJobPosting, canPublishPosting } from '../services/jobPosting'
import { PRIVACY_POLICY_PATH } from '../services/privacyPolicy'
import { getJobBySlug } from '../services/jobService'
import { createPublicApplication, getPublicScreening, submitScreeningAnswers } from '../services/applicationService'
import {
  APPLICATION_CONFIRMATION_MESSAGE,
  APPLICATION_CONFIRMATION_TITLE,
  MISSING_SCREENING_ANSWER_MESSAGE,
  firstMissingRequiredAnswer,
  stepAfterApplication,
  toScreeningAnswers,
  type ApplicationStep,
  type ScreeningAnswers,
} from '../services/applicationFlow'
import { openAppIntelliOptions, toRecruitmentScreeningOpenOptions } from '../services/appIntelliWidget'
import { SCREENING_CHAT_UNAVAILABLE_MESSAGE, isScreeningChatEnabled } from '../services/screeningChat'
import {
  toPublicApplicationPayload,
  validatePublicApplicationForm,
  type PublicApplicationFormValues,
  type PublicApplicationValidation,
} from '../services/publicApplicationForm'
import type { Job, PublicScreeningQuestion } from '../types/user'

type JobLoadError = 'not-found' | 'network' | 'server' | null

// Long texts take the whole row (on phones the short ones sit two by two).
const WIDE_HIGHLIGHTS: Record<string, string> = {
  'Horário ou escala': 'col-span-2 lg:col-span-1',
  Benefícios: 'col-span-2 lg:col-span-3',
}

const screeningChatEnabled = isScreeningChatEnabled()

export function JobDetailPage() {
  const { slug = '' } = useParams()
  const [job, setJob] = useState<Job | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [showForm, setShowForm] = useState(false)
  const [focusRequest, setFocusRequest] = useState(0)
  const [loadError, setLoadError] = useState<JobLoadError>(null)
  const [reloadKey, setReloadKey] = useState(0)
  const [formError, setFormError] = useState('')
  const [fieldErrors, setFieldErrors] = useState<PublicApplicationValidation['fieldErrors']>({})
  const [formNotice, setFormNotice] = useState('')
  const [step, setStep] = useState<ApplicationStep>('form')
  const [screeningToken, setScreeningToken] = useState('')
  const [applicationReference, setApplicationReference] = useState('')
  const [chatUnavailable, setChatUnavailable] = useState(false)
  const [screeningQuestions, setScreeningQuestions] = useState<PublicScreeningQuestion[]>([])
  const [screeningAnswers, setScreeningAnswers] = useState<ScreeningAnswers>({})
  const [screeningError, setScreeningError] = useState('')
  const [isSubmittingScreening, setIsSubmittingScreening] = useState(false)
  const [formValues, setFormValues] = useState<PublicApplicationFormValues>({
    full_name: '',
    email: '',
    phone: '',
    city: '',
    neighborhood: '',
    privacy_accepted: false,
  })
  // Optional résumé file (only when the file storage is on). Sent after the application, with its token.
  const { resume_upload: resumeUploadOn } = useFeatures()
  const [resumeChoice, setResumeChoice] = useState<File | null>(null)
  const [resumeChoiceError, setResumeChoiceError] = useState('')
  const [resumeOutcome, setResumeOutcome] = useState<{ tone: 'success' | 'info' | 'error'; message: string } | null>(null)
  const formRef = useRef<HTMLFormElement>(null)
  const firstFieldRef = useRef<HTMLInputElement>(null)
  const stepRef = useRef<HTMLDivElement>(null)

  function updateField<Key extends keyof PublicApplicationFormValues>(field: Key, value: PublicApplicationFormValues[Key]) {
    setFormValues((currentValues) => ({ ...currentValues, [field]: value }))
    // The message under a field goes away as soon as the person fixes it.
    setFieldErrors((current) => (field in current ? { ...current, [field]: undefined } : current))
  }

  function openApplicationForm() {
    setShowForm(true)
    setFocusRequest((request) => request + 1)
  }

  function chooseResume(file: File | undefined) {
    if (!file) return
    const problem = resumeFileError(file)
    setResumeChoiceError(problem)
    setResumeChoice(problem ? null : file)
  }

  // The application is already saved: a failed attachment never undoes it, it only says so.
  async function attachResume(token: string, available: boolean | undefined, alreadyOnFile: boolean | undefined) {
    if (!resumeChoice) return
    if (alreadyOnFile) {
      setResumeOutcome({ tone: 'info', message: 'Já temos um currículo seu de outra candidatura, e ele vale também para esta vaga.' })
      return
    }
    if (!available) {
      setResumeOutcome({ tone: 'error', message: 'Sua candidatura foi enviada, mas não foi possível anexar o currículo agora.' })
      return
    }
    try {
      await uploadPublicResume(token, resumeChoice)
      setResumeOutcome({ tone: 'success', message: 'Currículo anexado à sua candidatura.' })
    } catch (err) {
      const reason = err instanceof Error ? ` ${err.message}` : ''
      setResumeOutcome({ tone: 'error', message: `Sua candidatura foi enviada, mas o currículo não foi anexado.${reason}` })
    }
  }

  async function loadScreeningQuestions(token: string): Promise<PublicScreeningQuestion[]> {
    // The token endpoint is the source of truth; the job payload is the fallback if it fails.
    try {
      return (await getPublicScreening(token)).questions
    } catch {
      return job?.screening_questions ?? []
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (isSubmitting || screeningToken) return
    setFormError('')
    setFormNotice('')

    const validation = validatePublicApplicationForm(formValues)
    setFieldErrors(validation.fieldErrors)
    if (!validation.isValid) {
      // Messages appear under each field; the cursor goes to the first one to fix.
      const first = Object.keys(validation.fieldErrors)[0]
      const id = first === 'privacy_accepted' ? 'application_privacy' : `application_${first}`
      if (first) document.getElementById(id)?.focus()
      return
    }

    setIsSubmitting(true)
    try {
      const response = await createPublicApplication(slug, toPublicApplicationPayload(formValues))
      setScreeningToken(response.public_screening_token)
      setApplicationReference(response.application_reference)
      await attachResume(response.public_screening_token, response.resume_upload_available, response.resume_already_on_file)
      const questions = response.screening_completed ? [] : await loadScreeningQuestions(response.public_screening_token)
      setScreeningQuestions(questions)
      setStep(stepAfterApplication(response.screening_completed, questions))
    } catch (err) {
      // Already applied (409): not an error for the person, just reassurance.
      if (err instanceof ApiError && err.status === 409) setFormNotice(err.message)
      else setFormError(err instanceof Error ? err.message : 'Não foi possível enviar sua candidatura.')
    } finally {
      setIsSubmitting(false)
    }
  }

  function updateScreeningAnswer(questionId: number, value: boolean | string) {
    setScreeningAnswers((currentAnswers) => ({ ...currentAnswers, [questionId]: value }))
  }

  async function handleScreeningSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!screeningToken || isSubmittingScreening) return

    if (firstMissingRequiredAnswer(screeningQuestions, screeningAnswers)) {
      setScreeningError(MISSING_SCREENING_ANSWER_MESSAGE)
      return
    }

    setIsSubmittingScreening(true)
    setScreeningError('')
    try {
      await submitScreeningAnswers(screeningToken, { answers: toScreeningAnswers(screeningQuestions, screeningAnswers) })
      setStep('done')
    } catch (err) {
      setScreeningError(err instanceof Error ? err.message : 'Não foi possível enviar suas respostas.')
    } finally {
      setIsSubmittingScreening(false)
    }
  }

  // Only on request (never automatically), and only with the flag on. The chat gets the reference, no personal data.
  function openScreeningChat() {
    if (!applicationReference) return
    const result = openAppIntelliOptions(toRecruitmentScreeningOpenOptions(applicationReference))
    setChatUnavailable(result === 'unavailable')
  }

  function retryLoadJob() {
    setIsLoading(true)
    setLoadError(null)
    setReloadKey((key) => key + 1)
  }

  useEffect(() => {
    let active = true

    getJobBySlug(slug)
      .then((response) => {
        if (active) {
          setJob(response)
          setLoadError(null)
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setJob(null)
          if (err instanceof ApiError && err.isNotFound) setLoadError('not-found')
          else if (err instanceof ApiError && err.isNetworkError) setLoadError('network')
          else setLoadError('server')
        }
      })
      .finally(() => {
        if (active) {
          setIsLoading(false)
        }
      })

    return () => {
      active = false
    }
  }, [slug, reloadKey])

  // Browser tab and search engines (they run JavaScript): the job's own title and description.
  useEffect(() => {
    if (!job) return
    const meta = buildJobPreviewMeta(job)
    const description = document.querySelector('meta[name="description"]')
    const previousTitle = document.title
    const previousDescription = description?.getAttribute('content') ?? ''
    document.title = meta.title
    description?.setAttribute('content', meta.description)
    return () => {
      document.title = previousTitle
      description?.setAttribute('content', previousDescription)
    }
  }, [job])

  // Google Jobs: JobPosting structured data, built from what this page shows (removed when leaving the page).
  useEffect(() => {
    if (!job || !canPublishPosting(job)) return
    const script = document.createElement('script')
    script.type = 'application/ld+json'
    script.dataset.jobPosting = job.slug
    script.textContent = JSON.stringify(buildJobPosting(job, window.location.origin)).replace(/</g, '\\u003c')
    document.head.append(script)
    return () => script.remove()
  }, [job])

  // "Candidatar-se": bring the form into view and put the cursor in the first field (matters on phones).
  useEffect(() => {
    if (focusRequest === 0) return
    formRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    firstFieldRef.current?.focus({ preventScroll: true })
  }, [focusRequest])

  // The form disappears after sending: show the questions or the confirmation where the person is looking.
  useEffect(() => {
    if (step === 'form') return
    stepRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [step])

  const highlights = job ? jobHighlights(job) : []

  return (
    <Container className="py-12">
      <Link to="/vagas" className="text-sm font-black text-brand-700 transition hover:text-brand-600">
        Voltar para vagas
      </Link>

      {isLoading ? (
        <div className="mt-8">
          <JobsLoading label="Carregando vaga..." count={1} />
        </div>
      ) : null}
      {!isLoading && loadError === 'not-found' ? (
        <div className="mt-8">
          <LoadErrorState
            title="Esta vaga não está mais disponível."
            description="Ela pode ter sido preenchida ou encerrada. Veja as outras oportunidades abertas."
            secondaryAction={{ to: '/vagas', label: 'Ver outras vagas' }}
          />
        </div>
      ) : null}
      {!isLoading && (loadError === 'network' || loadError === 'server') ? (
        <div className="mt-8">
          <LoadErrorState
            title="Não conseguimos abrir esta vaga."
            description={
              loadError === 'network'
                ? 'Confira sua conexão com a internet e toque em "Tentar novamente".'
                : 'Pode ser uma instabilidade rápida. Toque em "Tentar novamente" em alguns instantes.'
            }
            onRetry={retryLoadJob}
            secondaryAction={{ to: '/vagas', label: 'Ver outras vagas' }}
          />
        </div>
      ) : null}

      {job ? (
        <div className="mt-8 grid gap-8">
          <PageHeader
            eyebrow="Detalhes da vaga"
            title={job.title}
            description={job.location || 'Localização não informada'}
          />

          <Card className="p-6">
            {highlights.length > 0 ? (
              <section aria-label="Resumo da vaga">
                <dl className="grid grid-cols-2 gap-2 sm:gap-3 lg:grid-cols-3">
                  {highlights.map((item) => (
                    <div
                      key={item.label}
                      className={`rounded-lg border border-amber-200 bg-amber-50 p-3 sm:p-4 ${WIDE_HIGHLIGHTS[item.label] ?? ''}`}
                    >
                      <dt className="text-xs font-black uppercase tracking-[0.14em] text-gold-700">{item.label}</dt>
                      <dd className="mt-1 whitespace-pre-line text-base font-bold text-ink-950">{item.value}</dd>
                    </div>
                  ))}
                </dl>
              </section>
            ) : null}

            <section className={highlights.length > 0 ? 'mt-8' : ''}>
              <h2 className="text-xl font-black text-ink-950">Descrição</h2>
              <p className="mt-3 whitespace-pre-line text-base leading-8 text-ink-700">{job.description}</p>
              {job.work_mode === 'remote' ? <p className="mt-3 text-base font-bold text-ink-950">{REMOTE_NOTE}</p> : null}
            </section>

            {job.requirements ? (
              <section className="mt-8">
                <h2 className="text-xl font-black text-ink-950">Requisitos</h2>
                <p className="mt-3 whitespace-pre-line text-base leading-8 text-ink-700">{job.requirements}</p>
              </section>
            ) : null}

            {step === 'form' ? (
              <Button type="button" className="mt-8" onClick={openApplicationForm}>
                Candidatar-se
              </Button>
            ) : null}

            {step === 'form' && showForm ? (
              <form
                ref={formRef}
                noValidate
                onSubmit={(event) => void handleSubmit(event)}
                className="mt-8 grid scroll-mt-24 gap-5 border-t border-slate-200 pt-8"
              >
                <div>
                  <h2 className="text-xl font-black text-ink-950">Enviar candidatura</h2>
                  <p className="mt-2 text-sm leading-6 text-ink-600">
                    Preencha seus dados principais para participar deste processo seletivo.
                  </p>
                </div>

                {formError ? <Alert tone="error">{formError}</Alert> : null}
                {formNotice ? <Alert tone="info">{formNotice}</Alert> : null}

                <div className="grid gap-4 md:grid-cols-2">
                  <label htmlFor="application_full_name" className="grid content-start gap-2 text-sm font-bold text-ink-800">
                    Nome completo
                    <input
                      id="application_full_name"
                      ref={firstFieldRef}
                      value={formValues.full_name}
                      aria-invalid={fieldErrors.full_name ? true : undefined}
                      aria-describedby={fieldErrors.full_name ? 'application_full_name-error' : undefined}
                      onChange={(event) => updateField('full_name', event.target.value)}
                      className={`h-12 rounded-lg border bg-white px-4 text-base font-medium text-ink-950 outline-none transition placeholder:text-ink-400 focus:ring-4 ${fieldErrors.full_name ? fieldErrorClass : fieldBorderClass}`}
                    />
                    <FieldError id="application_full_name-error" message={fieldErrors.full_name} />
                  </label>
                  <label htmlFor="application_email" className="grid content-start gap-2 text-sm font-bold text-ink-800">
                    E-mail
                    <input
                      id="application_email"
                      type="email"
                      inputMode="email"
                      autoComplete="email"
                      value={formValues.email}
                      aria-invalid={fieldErrors.email ? true : undefined}
                      aria-describedby={fieldErrors.email ? 'application_email-error' : undefined}
                      onChange={(event) => updateField('email', event.target.value)}
                      className={`h-12 rounded-lg border bg-white px-4 text-base font-medium text-ink-950 outline-none transition placeholder:text-ink-400 focus:ring-4 ${fieldErrors.email ? fieldErrorClass : fieldBorderClass}`}
                    />
                    <FieldError id="application_email-error" message={fieldErrors.email} />
                  </label>
                </div>

                <div className="grid gap-4 md:grid-cols-3">
                  <label htmlFor="application_phone" className="grid content-start gap-2 text-sm font-bold text-ink-800">
                    WhatsApp/telefone
                    <input
                      id="application_phone"
                      type="tel"
                      inputMode="tel"
                      autoComplete="tel"
                      value={formValues.phone}
                      aria-invalid={fieldErrors.phone ? true : undefined}
                      aria-describedby={fieldErrors.phone ? 'application_phone-error' : undefined}
                      onChange={(event) => updateField('phone', event.target.value)}
                      className={`h-12 rounded-lg border bg-white px-4 text-base font-medium text-ink-950 outline-none transition placeholder:text-ink-400 focus:ring-4 ${fieldErrors.phone ? fieldErrorClass : fieldBorderClass}`}
                    />
                    <FieldError id="application_phone-error" message={fieldErrors.phone} />
                  </label>
                  <label htmlFor="application_city" className="grid content-start gap-2 text-sm font-bold text-ink-800">
                    Cidade
                    <input
                      id="application_city"
                      value={formValues.city}
                      aria-invalid={fieldErrors.city ? true : undefined}
                      aria-describedby={fieldErrors.city ? 'application_city-error' : undefined}
                      onChange={(event) => updateField('city', event.target.value)}
                      className={`h-12 rounded-lg border bg-white px-4 text-base font-medium text-ink-950 outline-none transition placeholder:text-ink-400 focus:ring-4 ${fieldErrors.city ? fieldErrorClass : fieldBorderClass}`}
                    />
                    <FieldError id="application_city-error" message={fieldErrors.city} />
                  </label>
                  <label htmlFor="application_neighborhood" className="grid content-start gap-2 text-sm font-bold text-ink-800">
                    Bairro (opcional)
                    <input
                      id="application_neighborhood"
                      value={formValues.neighborhood}
                      onChange={(event) => updateField('neighborhood', event.target.value)}
                      className="h-12 rounded-lg border border-slate-300 bg-white px-4 text-base font-medium text-ink-950 outline-none transition placeholder:text-ink-400 focus:border-gold-500 focus:ring-4 focus:ring-amber-100"
                    />
                  </label>
                </div>

                {resumeUploadOn ? (
                  <div className="grid gap-2 text-sm font-bold text-ink-800">
                    <label htmlFor="application_resume">Currículo (opcional)</label>
                    <input
                      id="application_resume"
                      type="file"
                      accept={RESUME_ACCEPT}
                      aria-describedby="application_resume-help"
                      onChange={(event) => chooseResume(event.target.files?.[0])}
                      className="block w-full text-sm font-medium text-ink-700 file:mr-4 file:min-h-11 file:rounded-lg file:border file:border-slate-300 file:bg-white file:px-4 file:text-sm file:font-black file:text-ink-800 hover:file:border-gold-500"
                    />
                    <p id="application_resume-help" className="text-xs font-medium text-ink-600">
                      {resumeChoice ? `${resumeChoice.name} · ${formatFileSize(resumeChoice.size)}` : `${RESUME_FORMATS_TEXT}.`}
                    </p>
                    <FieldError id="application_resume-error" message={resumeChoiceError} />
                  </div>
                ) : null}

                <label htmlFor="application_privacy" className="flex gap-3 text-sm font-semibold leading-6 text-ink-700">
                  <input
                    id="application_privacy"
                    type="checkbox"
                    aria-invalid={fieldErrors.privacy_accepted ? true : undefined}
                    aria-describedby={fieldErrors.privacy_accepted ? 'application_privacy-error' : undefined}
                    checked={formValues.privacy_accepted}
                    onChange={(event) => updateField('privacy_accepted', event.target.checked)}
                    className="mt-1 h-4 w-4 rounded border-slate-300 text-brand-700 focus:ring-gold-500"
                  />
                  <span>
                    Li e concordo com o tratamento dos meus dados pela AK Talent para participação neste processo seletivo,
                    conforme a{' '}
                    <a
                      href={PRIVACY_POLICY_PATH}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="font-bold text-brand-700 underline underline-offset-2 hover:text-brand-600"
                    >
                      Política de Privacidade
                    </a>
                    .
                  </span>
                </label>
                <FieldError id="application_privacy-error" message={fieldErrors.privacy_accepted} />

                <Button type="submit" isLoading={isSubmitting} disabled={isSubmitting}>
                  Enviar candidatura
                </Button>
              </form>
            ) : null}

            {step === 'questions' ? (
              <div ref={stepRef} className="mt-8 scroll-mt-24 border-t border-slate-200 pt-8">
                <Alert tone="success">Recebemos seus dados. Falta só responder as perguntas abaixo.</Alert>
                {resumeOutcome ? (
                  <div className="mt-3">
                    <Alert tone={resumeOutcome.tone}>{resumeOutcome.message}</Alert>
                  </div>
                ) : null}
                <form onSubmit={(event) => void handleScreeningSubmit(event)} className="mt-6 grid gap-5">
                  <div>
                    <h2 className="text-xl font-black text-ink-950">Perguntas da vaga</h2>
                    <p className="mt-2 text-sm leading-6 text-ink-600">
                      São rápidas e ajudam a equipe AK Talent a analisar sua candidatura.
                    </p>
                  </div>

                  {screeningError ? <Alert tone="error">{screeningError}</Alert> : null}

                  {screeningQuestions.map((question) => (
                    <div key={question.id} className="grid gap-3 rounded-lg border border-slate-200 bg-slate-50 p-4">
                      <p className="text-sm font-black text-ink-950">
                        {question.label}
                        {question.required ? <span className="text-red-600"> *</span> : null}
                      </p>

                      {question.question_type === 'YES_NO' ? (
                        <div className="flex flex-wrap gap-3">
                          {[
                            { value: true, label: 'Sim' },
                            { value: false, label: 'Não' },
                          ].map((option) => (
                            <label
                              key={String(option.value)}
                              className="flex min-h-12 items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 text-sm font-semibold text-ink-700"
                            >
                              <input
                                type="radio"
                                name={`screening_${question.id}`}
                                checked={screeningAnswers[question.id] === option.value}
                                onChange={() => updateScreeningAnswer(question.id, option.value)}
                              />
                              {option.label}
                            </label>
                          ))}
                        </div>
                      ) : null}

                      {question.question_type === 'SINGLE_SELECT' ? (
                        <select
                          value={String(screeningAnswers[question.id] ?? '')}
                          onChange={(event) => updateScreeningAnswer(question.id, event.target.value)}
                          className="h-12 rounded-lg border border-slate-300 bg-white px-4 text-base font-medium text-ink-950 outline-none transition focus:border-gold-500 focus:ring-4 focus:ring-amber-100"
                        >
                          <option value="">Selecione</option>
                          {(question.options || []).map((option) => (
                            <option key={option.value} value={option.value}>
                              {option.label}
                            </option>
                          ))}
                        </select>
                      ) : null}

                      {question.question_type === 'TEXT' ? (
                        <input
                          value={String(screeningAnswers[question.id] ?? '')}
                          onChange={(event) => updateScreeningAnswer(question.id, event.target.value)}
                          className="h-12 rounded-lg border border-slate-300 bg-white px-4 text-base font-medium text-ink-950 outline-none transition placeholder:text-ink-400 focus:border-gold-500 focus:ring-4 focus:ring-amber-100"
                        />
                      ) : null}
                    </div>
                  ))}

                  <Button type="submit" isLoading={isSubmittingScreening} disabled={isSubmittingScreening}>
                    Concluir candidatura
                  </Button>

                  {screeningChatEnabled && applicationReference ? (
                    <p className="text-sm leading-6 text-ink-600">
                      Prefere responder conversando?{' '}
                      <button
                        type="button"
                        onClick={openScreeningChat}
                        className="font-bold text-brand-700 underline underline-offset-2 hover:text-brand-600"
                      >
                        Abrir o chat
                      </button>
                      {chatUnavailable ? <span className="block text-red-700">{SCREENING_CHAT_UNAVAILABLE_MESSAGE}</span> : null}
                    </p>
                  ) : null}
                </form>
              </div>
            ) : null}

            {step === 'done' ? (
              <div ref={stepRef} className="mt-8 scroll-mt-24 rounded-lg border border-emerald-200 bg-emerald-50 p-6">
                <h2 className="text-xl font-black text-ink-950">{APPLICATION_CONFIRMATION_TITLE}</h2>
                <p className="mt-2 text-base leading-7 text-ink-700">{APPLICATION_CONFIRMATION_MESSAGE}</p>
                {resumeOutcome ? (
                  <div className="mt-4">
                    <Alert tone={resumeOutcome.tone}>{resumeOutcome.message}</Alert>
                  </div>
                ) : null}
                <Link
                  to="/vagas"
                  className="mt-5 inline-flex min-h-12 items-center rounded-lg bg-brand-700 px-5 text-sm font-black text-white transition hover:bg-brand-600"
                >
                  Ver outras vagas
                </Link>
              </div>
            ) : null}
          </Card>
        </div>
      ) : null}
    </Container>
  )
}
