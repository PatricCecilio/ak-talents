import { useEffect, useMemo, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Badge, Card, PageHeader } from '../components/ui'
import { Container } from '../components/Container'
import { JobsLoading } from '../components/JobsLoading'
import { JobsUnavailableNotice } from '../components/JobsUnavailableNotice'
import { LoadErrorState } from '../components/LoadErrorState'
import { ApiError } from '../services/api'
import {
  EMPTY_FILTERS,
  FACETS,
  FACET_TITLES,
  activeFilterCount,
  applyFilters,
  buildFacets,
  filtersFromSearch,
  searchFromFilters,
  selectedLabel,
  type Facet,
  type FacetKey,
  type JobFilters,
} from '../services/jobFilters'
import { formatContractType, formatSalary, formatWorkMode } from '../services/jobFormat'
import { AREA_OPTIONS, optionLabel } from '../services/jobOptions'
import { getJobs } from '../services/jobService'
import type { Job } from '../types/user'

type LoadState = 'loading' | 'ready' | 'network-error' | 'server-error'

const focus = 'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600'
const DAY_MS = 24 * 60 * 60 * 1000

function postedLabel(job: Job, now: number): string {
  const days = Math.floor((now - new Date(job.published_at || job.created_at).getTime()) / DAY_MS)
  if (days <= 0) return 'Publicada hoje'
  if (days === 1) return 'Publicada ontem'
  return `Publicada há ${days} dias`
}

function FacetGroup({ facet, selected, onPick }: { facet: Facet; selected: string; onPick: (value: string) => void }) {
  return (
    <fieldset className="grid gap-1.5">
      <legend className="mb-1.5 text-xs font-black uppercase tracking-[0.14em] text-ink-600">{facet.title}</legend>
      {facet.options.map((option) => {
        const active = option.value === selected
        return (
          <button
            key={option.value}
            type="button"
            aria-pressed={active}
            onClick={() => onPick(active ? '' : option.value)}
            className={`flex min-h-10 items-center justify-between gap-3 rounded-lg border px-3 text-left text-sm transition ${focus} ${
              active ? 'border-brand-700 bg-brand-700 font-bold text-white' : 'border-slate-200 bg-white text-ink-800 hover:border-slate-400'
            }`}
          >
            <span className="min-w-0">{option.label}</span>
            <span className={`shrink-0 text-xs font-bold ${active ? 'text-white/85' : 'text-ink-600'}`}>{option.count}</span>
          </button>
        )
      })}
    </fieldset>
  )
}

export function JobsPage() {
  const [jobs, setJobs] = useState<Job[]>([])
  const [loadState, setLoadState] = useState<LoadState>('loading')
  const [reloadKey, setReloadKey] = useState(0)
  const [sheetOpen, setSheetOpen] = useState(false)
  const location = useLocation()
  const navigate = useNavigate()
  const filters = useMemo(() => filtersFromSearch(location.search), [location.search])
  const [query, setQuery] = useState(filters.q)
  const [now] = useState(() => Date.now())

  function loadJobs() {
    setLoadState('loading')
    setReloadKey((key) => key + 1)
  }

  useEffect(() => {
    let active = true

    getJobs()
      .then((response) => {
        if (active) {
          setJobs(response)
          setLoadState('ready')
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setJobs([])
          setLoadState(err instanceof ApiError && err.isNetworkError ? 'network-error' : 'server-error')
        }
      })

    return () => {
      active = false
    }
  }, [reloadKey])

  function setFilters(next: JobFilters) {
    navigate({ search: searchFromFilters(next) }, { replace: true })
  }

  // The keyword goes to the URL a moment after typing stops (the list itself updates right away).
  useEffect(() => {
    if (query.trim() === filters.q.trim()) return
    const timer = window.setTimeout(() => setFilters({ ...filters, q: query }), 300)
    return () => window.clearTimeout(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query])

  useEffect(() => {
    if (!sheetOpen) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setSheetOpen(false)
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [sheetOpen])

  const liveFilters = useMemo(() => ({ ...filters, q: query }), [filters, query])
  const results = useMemo(() => applyFilters(jobs, liveFilters, now), [jobs, liveFilters, now])
  const facets = useMemo(() => buildFacets(jobs, liveFilters, now), [jobs, liveFilters, now])
  const activeCount = activeFilterCount({ ...filters, q: '' })

  function pick(facet: FacetKey, value: string) {
    const next = { ...liveFilters, [facet]: value }
    // Another state: the city chosen before no longer applies.
    if (facet === 'uf' && filters.cidade && value && !filters.cidade.endsWith(` - ${value}`)) next.cidade = ''
    setFilters(next)
  }

  function clearAll() {
    setQuery('')
    setFilters(EMPTY_FILTERS)
  }

  const hasError = loadState === 'network-error' || loadState === 'server-error'
  const facetList = (
    <div className="grid gap-5">
      {facets.map((facet) => (
        <FacetGroup key={facet.key} facet={facet} selected={filters[facet.key]} onPick={(value) => pick(facet.key, value)} />
      ))}
    </div>
  )
  const chips = FACETS.filter((facet) => filters[facet])

  return (
    <Container className="py-10 sm:py-12">
      <PageHeader
        eyebrow="Vagas"
        title="Oportunidades abertas."
        description="Veja as vagas publicadas pela AK Talent e escolha uma oportunidade para conhecer os detalhes."
      />

      {loadState === 'loading' ? (
        <div className="mt-8">
          <JobsLoading />
        </div>
      ) : null}

      {hasError ? (
        <div className="mt-8">
          <LoadErrorState
            title="Não conseguimos carregar as vagas agora."
            description={
              loadState === 'network-error'
                ? 'Confira sua conexão com a internet e toque em "Tentar novamente".'
                : 'Pode ser uma instabilidade rápida. Toque em "Tentar novamente" em alguns instantes.'
            }
            onRetry={() => loadJobs()}
          />
        </div>
      ) : null}

      {loadState === 'ready' && jobs.length === 0 ? (
        <div className="mt-8">
          <JobsUnavailableNotice title="Nenhuma vaga aberta agora" description="Estamos preparando novas oportunidades. Volte em alguns dias para conferir." />
        </div>
      ) : null}

      {loadState === 'ready' && jobs.length > 0 ? (
        <div className="mt-8 grid gap-6 lg:grid-cols-[16.5rem_minmax(0,1fr)] lg:items-start">
          {/* Desktop: filters on the side. */}
          {facets.length ? (
            <aside aria-label="Filtros" className="hidden lg:sticky lg:top-24 lg:block lg:max-h-[calc(100svh-7rem)] lg:overflow-y-auto lg:pr-1">
              <div className="mb-4 flex items-center justify-between">
                <h2 className="text-sm font-black text-ink-950">Filtrar vagas</h2>
                {activeCount ? (
                  <button type="button" onClick={clearAll} className={`text-sm font-bold text-brand-700 hover:text-brand-600 ${focus}`}>
                    Limpar
                  </button>
                ) : null}
              </div>
              {facetList}
            </aside>
          ) : (
            <div className="hidden lg:block" />
          )}

          <div className="grid min-w-0 gap-4">
            <div className="flex gap-2">
              <label className="relative min-w-0 flex-1">
                <span className="sr-only">Buscar vagas por palavra-chave</span>
                <input
                  type="search"
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                  placeholder="Cargo, palavra-chave ou cidade"
                  className="h-12 w-full rounded-lg border border-slate-300 bg-white px-4 text-base text-ink-950 outline-none focus:border-brand-600 focus:ring-2 focus:ring-slate-200"
                />
              </label>
              {facets.length ? (
                <button
                  type="button"
                  onClick={() => setSheetOpen(true)}
                  className={`inline-flex h-12 shrink-0 items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 text-sm font-black text-ink-950 lg:hidden ${focus}`}
                >
                  Filtrar
                  {activeCount ? <span className="grid h-5 min-w-5 place-items-center rounded-full bg-brand-700 px-1.5 text-xs text-white">{activeCount}</span> : null}
                </button>
              ) : null}
            </div>

            {chips.length ? (
              <div className="flex flex-wrap gap-2" aria-label="Filtros ativos">
                {chips.map((facet) => (
                  <button
                    key={facet}
                    type="button"
                    onClick={() => pick(facet, '')}
                    className={`inline-flex min-h-9 items-center gap-2 rounded-full bg-slate-100 px-3 text-sm font-bold text-brand-700 hover:bg-slate-200 ${focus}`}
                    aria-label={`Tirar o filtro ${FACET_TITLES[facet]}: ${selectedLabel(facet, filters[facet])}`}
                  >
                    {selectedLabel(facet, filters[facet])}
                    <span aria-hidden="true">×</span>
                  </button>
                ))}
                <button type="button" onClick={clearAll} className={`min-h-9 px-2 text-sm font-bold text-ink-600 underline underline-offset-2 ${focus}`}>
                  Limpar tudo
                </button>
              </div>
            ) : null}

            <p className="text-sm font-semibold text-ink-600" role="status">
              {results.length === 1 ? '1 vaga' : `${results.length} vagas`}
              {results.length !== jobs.length ? ` de ${jobs.length}` : ''}
            </p>

            {results.length === 0 ? (
              <Card className="p-6">
                <h2 className="text-lg font-black text-ink-950">Nenhuma vaga com esses filtros.</h2>
                <p className="mt-2 text-sm text-ink-600">Tente outra palavra ou tire algum filtro.</p>
                <button type="button" onClick={clearAll} className={`mt-4 text-sm font-black text-brand-700 underline underline-offset-2 ${focus}`}>
                  Ver todas as vagas
                </button>
              </Card>
            ) : null}

            {results.map((job) => {
              const salary = formatSalary(job)
              const workMode = formatWorkMode(job.work_mode)
              const contract = formatContractType(job.contract_type)
              const area = optionLabel(AREA_OPTIONS, job.area)
              return (
                <Card key={job.id} className="p-5 sm:p-6">
                  <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                    <div className="min-w-0">
                      <div className="flex flex-wrap gap-2">
                        {workMode ? <Badge>{workMode}</Badge> : null}
                        {job.pcd ? <Badge status="approved">Vaga PCD</Badge> : null}
                      </div>
                      <h2 className="mt-3 text-xl font-black text-ink-950 sm:text-2xl">
                        <Link to={`/vagas/${job.slug}`} className={`hover:text-brand-700 ${focus}`}>
                          {job.title}
                        </Link>
                      </h2>
                      <p className="mt-1 text-sm font-semibold text-ink-600">
                        {[job.location, area].filter(Boolean).join(' · ')}
                      </p>
                      <p className="mt-3 line-clamp-3 max-w-3xl text-sm leading-6 text-ink-600">{job.description}</p>
                      <div className="mt-4 flex flex-wrap gap-2 text-xs font-black uppercase tracking-[0.12em] text-ink-600">
                        {salary ? <span className="rounded-lg bg-slate-100 px-3 py-2">{salary}</span> : null}
                        {contract ? <span className="rounded-lg bg-slate-100 px-3 py-2">{contract}</span> : null}
                        {job.schedule ? <span className="rounded-lg bg-slate-100 px-3 py-2 normal-case tracking-normal">{job.schedule}</span> : null}
                      </div>
                      <p className="mt-3 text-xs text-ink-600">{postedLabel(job, now)}</p>
                    </div>
                    <Link
                      to={`/vagas/${job.slug}`}
                      className="inline-flex min-h-12 shrink-0 items-center justify-center rounded-lg bg-brand-700 px-5 text-sm font-black text-white shadow-lg shadow-slate-900/10 transition hover:bg-brand-600"
                    >
                      Ver vaga
                    </Link>
                  </div>
                </Card>
              )
            })}
          </div>
        </div>
      ) : null}

      {/* Phones and tablets: the filters in a panel. */}
      {sheetOpen ? (
        <div className="fixed inset-0 z-50 flex flex-col bg-white lg:hidden" role="dialog" aria-modal="true" aria-label="Filtrar vagas">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
            <h2 className="text-lg font-black text-ink-950">Filtrar vagas</h2>
            <button type="button" onClick={() => setSheetOpen(false)} autoFocus className={`min-h-10 rounded-lg border border-slate-300 px-4 text-sm font-bold ${focus}`}>
              Fechar
            </button>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto px-4 py-5">{facetList}</div>
          <div className="flex gap-2 border-t border-slate-200 px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
            {activeCount ? (
              <button type="button" onClick={clearAll} className={`min-h-12 rounded-lg border border-slate-300 px-4 text-sm font-bold ${focus}`}>
                Limpar
              </button>
            ) : null}
            <button type="button" onClick={() => setSheetOpen(false)} className={`min-h-12 flex-1 rounded-lg bg-brand-700 px-4 text-sm font-black text-white ${focus}`}>
              Ver {results.length === 1 ? '1 vaga' : `${results.length} vagas`}
            </button>
          </div>
        </div>
      ) : null}
    </Container>
  )
}
