// Filters of /vagas, done in the browser over the published jobs (few dozen): keyword, place, work mode, contract,
// area, level, workload, salary range, publication date and PCD. They live in the URL, so a filtered list can be
// shared. Pure functions: the tests load this file.
import { AREA_OPTIONS, CONTRACT_OPTIONS, LEVEL_OPTIONS, WORKLOAD_OPTIONS, WORK_MODE_OPTIONS, optionLabel, type Option } from './jobOptions.ts'

export interface FilterableJob {
  title: string
  description: string
  requirements?: string | null
  benefits?: string | null
  location?: string | null
  city?: string | null
  state?: string | null
  work_mode?: string | null
  contract_type?: string | null
  area?: string | null
  level?: string | null
  workload?: string | null
  salary_min?: number | null
  salary_max?: number | null
  pcd?: boolean
  published_at?: string | null
  created_at: string
}

export const FACETS = ['uf', 'cidade', 'modelo', 'contrato', 'area', 'nivel', 'jornada', 'salario', 'publicada', 'pcd'] as const
export type FacetKey = (typeof FACETS)[number]

export type JobFilters = { q: string } & Record<FacetKey, string>

export const EMPTY_FILTERS: JobFilters = { q: '', uf: '', cidade: '', modelo: '', contrato: '', area: '', nivel: '', jornada: '', salario: '', publicada: '', pcd: '' }

export const FACET_TITLES: Record<FacetKey, string> = {
  uf: 'Estado',
  cidade: 'Cidade',
  modelo: 'Modelo de trabalho',
  contrato: 'Tipo de contrato',
  area: 'Área',
  nivel: 'Nível',
  jornada: 'Jornada',
  salario: 'Faixa salarial',
  publicada: 'Data de publicação',
  pcd: 'Vagas PCD',
}

// Overlap with the job's range: [min, max] (or the single value informed).
export const SALARY_BUCKETS: Array<{ value: string; label: string; from: number; to: number }> = [
  { value: 'ate-1500', label: 'Até R$ 1.500', from: 0, to: 1500 },
  { value: '1500-2500', label: 'R$ 1.500 a R$ 2.500', from: 1500.01, to: 2500 },
  { value: '2500-4000', label: 'R$ 2.500 a R$ 4.000', from: 2500.01, to: 4000 },
  { value: '4000-6000', label: 'R$ 4.000 a R$ 6.000', from: 4000.01, to: 6000 },
  { value: 'acima-6000', label: 'Acima de R$ 6.000', from: 6000.01, to: Number.POSITIVE_INFINITY },
]
export const SALARY_UNKNOWN = { value: 'a-combinar', label: 'A combinar' }

export const DATE_OPTIONS: Array<{ value: string; label: string; days: number }> = [
  { value: '24h', label: 'Últimas 24 horas', days: 1 },
  { value: '3d', label: 'Últimos 3 dias', days: 3 },
  { value: '7d', label: 'Últimos 7 dias', days: 7 },
  { value: '30d', label: 'Últimos 30 dias', days: 30 },
]

const DAY_MS = 24 * 60 * 60 * 1000

/** Lowercase, no accents, single spaces: "Atendênte  SÃO" -> "atendente sao". */
export function normalize(text: string): string {
  return text.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/\s+/g, ' ').trim()
}

export function cityKey(job: FilterableJob): string {
  if (!job.city) return ''
  return job.state ? `${job.city} - ${job.state}` : job.city
}

function salaryBuckets(job: FilterableJob): string[] {
  const low = job.salary_min ?? job.salary_max
  const high = job.salary_max ?? job.salary_min
  if (low === null || low === undefined || high === null || high === undefined) return [SALARY_UNKNOWN.value]
  return SALARY_BUCKETS.filter((bucket) => low <= bucket.to && high >= bucket.from).map((bucket) => bucket.value)
}

function postedAt(job: FilterableJob): number {
  return new Date(job.published_at || job.created_at).getTime()
}

/** The values a job has for one facet (salary may fall in more than one range; dates are cumulative). */
export function facetValues(job: FilterableJob, facet: FacetKey, now: number): string[] {
  switch (facet) {
    case 'uf':
      return job.state ? [job.state] : []
    case 'cidade':
      return job.city ? [cityKey(job)] : []
    case 'modelo':
      return job.work_mode ? [job.work_mode] : []
    case 'contrato':
      return job.contract_type ? [job.contract_type] : []
    case 'area':
      return job.area ? [job.area] : []
    case 'nivel':
      return job.level ? [job.level] : []
    case 'jornada':
      return job.workload ? [job.workload] : []
    case 'salario':
      return salaryBuckets(job)
    case 'publicada':
      return DATE_OPTIONS.filter((option) => now - postedAt(job) <= option.days * DAY_MS).map((option) => option.value)
    case 'pcd':
      return job.pcd ? ['1'] : []
  }
}

function matchesKeyword(job: FilterableJob, query: string): boolean {
  const words = normalize(query).split(' ').filter(Boolean)
  if (!words.length) return true
  const text = normalize(
    [
      job.title,
      job.description,
      job.requirements,
      job.benefits,
      job.location,
      optionLabel(AREA_OPTIONS, job.area),
      optionLabel(LEVEL_OPTIONS, job.level),
      optionLabel(CONTRACT_OPTIONS, job.contract_type),
    ]
      .filter(Boolean)
      .join(' '),
  )
  return words.every((word) => text.includes(word))
}

function matches(job: FilterableJob, filters: JobFilters, now: number, except?: FacetKey): boolean {
  if (!matchesKeyword(job, filters.q)) return false
  return FACETS.every((facet) => facet === except || !filters[facet] || facetValues(job, facet, now).includes(filters[facet]))
}

export function applyFilters<T extends FilterableJob>(jobs: T[], filters: JobFilters, now: number = Date.now()): T[] {
  return jobs.filter((job) => matches(job, filters, now))
}

export interface FacetOption {
  value: string
  label: string
  count: number
}

export interface Facet {
  key: FacetKey
  title: string
  options: FacetOption[]
}

function optionsFor(facet: FacetKey, jobs: FilterableJob[]): Option[] {
  switch (facet) {
    case 'uf':
      return [...new Set(jobs.map((job) => job.state).filter(Boolean) as string[])].sort().map((uf) => ({ value: uf, label: uf }))
    case 'cidade':
      return [...new Set(jobs.map(cityKey).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'pt-BR')).map((city) => ({ value: city, label: city }))
    case 'modelo':
      return WORK_MODE_OPTIONS
    case 'contrato':
      return CONTRACT_OPTIONS
    case 'area':
      return AREA_OPTIONS
    case 'nivel':
      return LEVEL_OPTIONS
    case 'jornada':
      return WORKLOAD_OPTIONS
    case 'salario':
      return [...SALARY_BUCKETS, SALARY_UNKNOWN]
    case 'publicada':
      return DATE_OPTIONS
    case 'pcd':
      return [{ value: '1', label: 'Só vagas PCD' }]
  }
}

/**
 * Facets with the number of jobs each option would give (with the other filters applied). Only options that have
 * jobs are listed, and a facet appears only when it can narrow the list (or one of its options is selected).
 */
export function buildFacets(jobs: FilterableJob[], filters: JobFilters, now: number = Date.now()): Facet[] {
  return FACETS.flatMap((facet) => {
    const base = jobs.filter((job) => matches(job, filters, now, facet))
    const counts = new Map<string, number>()
    for (const job of base) {
      for (const value of facetValues(job, facet, now)) counts.set(value, (counts.get(value) ?? 0) + 1)
    }
    const options = optionsFor(facet, jobs)
      .map((option) => ({ ...option, count: counts.get(option.value) ?? 0 }))
      .filter((option) => option.count > 0 || option.value === filters[facet])
    const narrows = options.some((option) => option.count > 0 && option.count < base.length)
    if (!filters[facet] && !narrows) return []
    // A city filter only lists the cities of the chosen state.
    const shown = facet === 'cidade' && filters.uf ? options.filter((option) => option.value.endsWith(` - ${filters.uf}`) || option.value === filters.cidade) : options
    return shown.length ? [{ key: facet, title: FACET_TITLES[facet], options: shown }] : []
  })
}

// --- URL ---------------------------------------------------------------------------------------------------------------

const MAX_QUERY = 80

export function filtersFromSearch(search: string): JobFilters {
  const params = new URLSearchParams(search)
  const filters = { ...EMPTY_FILTERS }
  filters.q = (params.get('q') ?? '').slice(0, MAX_QUERY)
  for (const facet of FACETS) filters[facet] = (params.get(facet) ?? '').slice(0, 120)
  return filters
}

/** Query string with only the filters in use, in a stable order ("" when none). */
export function searchFromFilters(filters: JobFilters): string {
  const params = new URLSearchParams()
  if (filters.q.trim()) params.set('q', filters.q.trim().slice(0, MAX_QUERY))
  for (const facet of FACETS) if (filters[facet]) params.set(facet, filters[facet])
  const text = params.toString()
  return text ? `?${text}` : ''
}

export function activeFilterCount(filters: JobFilters): number {
  return FACETS.filter((facet) => filters[facet]).length + (filters.q.trim() ? 1 : 0)
}

/** Label of a selected option (for the chips of active filters). */
export function selectedLabel(facet: FacetKey, value: string): string {
  const option = optionsFor(facet, []).find((item) => item.value === value)
  return option?.label ?? value
}
