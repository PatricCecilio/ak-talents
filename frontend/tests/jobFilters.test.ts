import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import {
  EMPTY_FILTERS,
  activeFilterCount,
  applyFilters,
  buildFacets,
  filtersFromSearch,
  normalize,
  searchFromFilters,
  type FilterableJob,
} from '../src/services/jobFilters.ts'
import { AREA_OPTIONS, CONTRACT_OPTIONS, LEVEL_OPTIONS, STATE_OPTIONS, WORKLOAD_OPTIONS } from '../src/services/jobOptions.ts'
import { REMOTE_NOTE, buildJobPosting, canPublishPosting, employmentTypes } from '../src/services/jobPosting.ts'
import { buildSitemap } from '../src/services/sitemap.ts'

const root = new URL('../', import.meta.url)
const read = (path: string) => readFileSync(new URL(path, root), 'utf8')

const NOW = new Date('2026-11-30T12:00:00Z').getTime()
const daysAgo = (days: number) => new Date(NOW - days * 86_400_000).toISOString()

const JOBS: Array<FilterableJob & { id: number }> = [
  { id: 1, title: 'Atendente de Loja', description: 'Atender clientes no balcão.', city: 'Campinas', state: 'SP', location: 'Campinas - SP', work_mode: 'onsite', contract_type: 'clt', area: 'varejo', level: 'auxiliar', workload: 'escala', salary_min: 1900, salary_max: 2300, pcd: false, published_at: daysAgo(0.5), created_at: daysAgo(10) },
  { id: 2, title: 'Operador de Telemarketing', description: 'Atendimento por telefone, 6h por dia.', city: 'Curitiba', state: 'PR', location: 'Curitiba - PR', work_mode: 'onsite', contract_type: 'clt', area: 'atendimento', level: 'operacional', workload: 'meio_periodo', salary_min: 1600, salary_max: null, pcd: true, published_at: daysAgo(5), created_at: daysAgo(5) },
  { id: 3, title: 'Analista de RH', description: 'Recrutamento e seleção.', city: null, state: null, location: 'Remoto', work_mode: 'remote', contract_type: 'pj', area: 'rh', level: 'analista', workload: 'integral', salary_min: null, salary_max: null, pcd: false, published_at: null, created_at: daysAgo(20) },
  { id: 4, title: 'Estoquista', description: 'Conferência de mercadorias e reposição.', city: 'Sumaré', state: 'SP', location: 'Sumaré - SP', work_mode: 'onsite', contract_type: 'apprentice', area: 'logistica', level: 'operacional', workload: 'integral', salary_min: 1200, salary_max: 1400, pcd: false, published_at: daysAgo(40), created_at: daysAgo(40) },
]

const ids = (filters: Partial<typeof EMPTY_FILTERS>) => applyFilters(JOBS, { ...EMPTY_FILTERS, ...filters }, NOW).map((job) => job.id)

test('keyword ignores accents and case, and looks at title, description, city and labels', () => {
  assert.equal(normalize('  Atendênte  SÃO '), 'atendente sao')
  assert.deepEqual(ids({ q: 'ATENDENTE' }), [1])
  assert.deepEqual(ids({ q: 'balcao' }), [1])
  assert.deepEqual(ids({ q: 'curitiba telefone' }), [2])
  assert.deepEqual(ids({ q: 'jovem aprendiz' }), [4])
  assert.deepEqual(ids({ q: 'recursos humanos' }), [3])
})

test('each filter narrows the list; salary ranges overlap the job range; dates count back from today', () => {
  assert.deepEqual(ids({ uf: 'SP' }), [1, 4])
  assert.deepEqual(ids({ cidade: 'Curitiba - PR' }), [2])
  assert.deepEqual(ids({ modelo: 'remote' }), [3])
  assert.deepEqual(ids({ contrato: 'clt' }), [1, 2])
  assert.deepEqual(ids({ area: 'logistica' }), [4])
  assert.deepEqual(ids({ nivel: 'operacional' }), [2, 4])
  assert.deepEqual(ids({ jornada: 'integral' }), [3, 4])
  assert.deepEqual(ids({ salario: 'ate-1500' }), [4])
  assert.deepEqual(ids({ salario: '1500-2500' }), [1, 2])
  assert.deepEqual(ids({ salario: 'a-combinar' }), [3])
  assert.deepEqual(ids({ publicada: '24h' }), [1])
  assert.deepEqual(ids({ publicada: '7d' }), [1, 2])
  assert.deepEqual(ids({ publicada: '30d' }), [1, 2, 3])
  assert.deepEqual(ids({ pcd: '1' }), [2])
  assert.deepEqual(ids({ uf: 'SP', contrato: 'clt' }), [1])
})

test('facets show counts with the other filters applied, only useful options, and hide what cannot narrow', () => {
  const facets = buildFacets(JOBS, EMPTY_FILTERS, NOW)
  const byKey = Object.fromEntries(facets.map((facet) => [facet.key, facet]))
  assert.deepEqual(byKey.uf.options.map((option) => [option.value, option.count]), [['PR', 1], ['SP', 2]])
  assert.deepEqual(byKey.modelo.options.map((option) => [option.label, option.count]), [['Presencial', 3], ['Remoto', 1]])
  assert.deepEqual(byKey.pcd.options, [{ value: '1', label: 'Só vagas PCD', count: 1 }])
  // No job is hybrid: that option is not listed.
  assert.equal(byKey.modelo.options.some((option) => option.value === 'hybrid'), false)

  // With "SP" chosen: the state facet keeps its counts (other filters only), cities only from SP,
  // and the work mode facet disappears (every SP job is on-site, it cannot narrow).
  const sp = Object.fromEntries(buildFacets(JOBS, { ...EMPTY_FILTERS, uf: 'SP' }, NOW).map((facet) => [facet.key, facet]))
  assert.deepEqual(sp.uf.options.map((option) => option.count), [1, 2])
  assert.deepEqual(sp.cidade.options.map((option) => option.value), ['Campinas - SP', 'Sumaré - SP'])
  assert.equal(sp.modelo, undefined)
})

test('filters live in the URL (shareable link), in a stable order, without empty values', () => {
  const filters = { ...EMPTY_FILTERS, q: ' atendente ', uf: 'SP', pcd: '1' }
  const search = searchFromFilters(filters)
  assert.equal(search, '?q=atendente&uf=SP&pcd=1')
  assert.deepEqual(filtersFromSearch(search), { ...EMPTY_FILTERS, q: 'atendente', uf: 'SP', pcd: '1' })
  assert.equal(searchFromFilters(EMPTY_FILTERS), '')
  assert.equal(activeFilterCount(filters), 3)
  assert.equal(filtersFromSearch(`?q=${'x'.repeat(200)}`).q.length, 80)
})

test('job field options match the backend (app/core/job_options.py)', () => {
  const backend = read('../backend/app/core/job_options.py')
  const literal = (name: string) => {
    const match = backend.match(new RegExp(`${name} = Literal\\[([\\s\\S]*?)\\]`))
    assert.ok(match, name)
    return [...match[1].matchAll(/"([a-z_]+)"/g)].map((item) => item[1])
  }
  assert.deepEqual(new Set(literal('ContractType')), new Set(CONTRACT_OPTIONS.map((option) => option.value)))
  assert.deepEqual(literal('JobArea'), AREA_OPTIONS.map((option) => option.value))
  assert.deepEqual(literal('JobLevel'), LEVEL_OPTIONS.map((option) => option.value))
  assert.deepEqual(literal('JobWorkload'), WORKLOAD_OPTIONS.map((option) => option.value))
  assert.equal(STATE_OPTIONS.length, 27)
})

test('Google Jobs: JobPosting follows the agency rule (confidential employer) and matches the page', () => {
  const base = { id: 7, slug: 'atendente-de-loja', title: 'Atendente de Loja', description: 'Atender <clientes>.\nOperar o caixa.', requirements: 'Ensino médio.', benefits: null, salary_min: 1900, salary_max: 2300, city: 'Campinas', state: 'SP', work_mode: 'onsite', contract_type: 'clt', workload: 'integral', valid_through: '2026-12-20', published_at: '2026-11-28T15:00:00Z', created_at: '2026-11-20T15:00:00Z', company_name: null }
  const posting = buildJobPosting(base, 'https://www.aktalent.com.br/')
  assert.equal(posting['@type'], 'JobPosting')
  assert.deepEqual(posting.hiringOrganization, { '@type': 'Organization', name: 'confidential' })
  assert.equal(posting.datePosted, '2026-11-28')
  assert.equal(posting.validThrough, '2026-12-20T23:59:59-03:00')
  assert.equal(posting.employmentType, 'FULL_TIME')
  assert.equal(posting.directApply, true)
  assert.equal(posting.url, 'https://www.aktalent.com.br/vagas/atendente-de-loja')
  assert.deepEqual(posting.jobLocation, { '@type': 'Place', address: { '@type': 'PostalAddress', addressLocality: 'Campinas', addressRegion: 'SP', addressCountry: 'BR' } })
  assert.deepEqual(posting.baseSalary, { '@type': 'MonetaryAmount', currency: 'BRL', value: { '@type': 'QuantitativeValue', minValue: 1900, maxValue: 2300, unitText: 'MONTH' } })
  assert.equal(posting.description, '<p>Atender &lt;clientes&gt;.<br>Operar o caixa.</p><p><strong>Requisitos</strong></p><p>Ensino médio.</p>')

  const shown = buildJobPosting({ ...base, company_name: 'Padaria Pão Dourado' }, 'https://www.aktalent.com.br')
  assert.deepEqual(shown.hiringOrganization, { '@type': 'Organization', name: 'Padaria Pão Dourado' })

  const remote = buildJobPosting({ ...base, city: null, state: null, work_mode: 'remote', salary_min: null, salary_max: null, valid_through: null }, 'https://x.br')
  assert.equal(remote.jobLocationType, 'TELECOMMUTE')
  assert.deepEqual(remote.applicantLocationRequirements, { '@type': 'Country', name: 'Brasil' })
  assert.ok(String(remote.description).includes(REMOTE_NOTE))
  for (const key of ['jobLocation', 'baseSalary', 'validThrough']) assert.equal(key in remote, false, key)

  assert.deepEqual(employmentTypes({ contract_type: 'apprentice', workload: 'meio_periodo' }), ['PART_TIME', 'INTERN'])
  assert.deepEqual(employmentTypes({ contract_type: 'clt', workload: null }), [])
  assert.equal(canPublishPosting({ city: null, work_mode: 'onsite' }), false)

  const page = read('src/pages/JobDetailPage.tsx')
  assert.match(page, /script\.type = 'application\/ld\+json'/)
  assert.match(page, /\{job\.work_mode === 'remote' \? <p className="mt-3 text-base font-bold text-ink-950">\{REMOTE_NOTE\}<\/p> : null\}/)
})

test('sitemap with the public pages and each job; robots.txt points to it', () => {
  const xml = buildSitemap('https://www.aktalent.com.br', [{ slug: 'atendente-de-loja', published_at: '2026-11-28T15:00:00Z', created_at: '2026-11-20T15:00:00Z' }])
  assert.ok(xml.startsWith('<?xml version="1.0" encoding="UTF-8"?>'))
  assert.ok(xml.includes('<url><loc>https://www.aktalent.com.br/vagas</loc></url>'))
  assert.ok(xml.includes('<url><loc>https://www.aktalent.com.br/vagas/atendente-de-loja</loc><lastmod>2026-11-28</lastmod></url>'))
  assert.equal(xml.includes('/painel'), false)
  assert.match(read('public/robots.txt'), /Sitemap: https:\/\/www\.aktalent\.com\.br\/sitemap\.xml/)
  const vercel = JSON.parse(read('vercel.json')) as { rewrites: Array<{ source: string; destination: string }> }
  const index = vercel.rewrites.findIndex((rule) => rule.source === '/sitemap.xml')
  assert.equal(vercel.rewrites[index].destination, '/api/sitemap')
  assert.ok(index < vercel.rewrites.findIndex((rule) => rule.destination === '/index.html'))
})

test('jobs page: filters on the side (desktop) or in a "Filtrar" panel (phones), active chips, counts', () => {
  const page = read('src/pages/JobsPage.tsx')
  assert.match(page, /aria-label="Filtros" className="hidden lg:sticky/)
  assert.match(page, /lg:hidden[\s\S]*Filtrar/)
  assert.match(page, /role="dialog" aria-modal="true" aria-label="Filtrar vagas"/)
  assert.match(page, /aria-label="Filtros ativos"/)
  assert.match(page, /navigate\(\{ search: searchFromFilters\(next\) \}, \{ replace: true \}\)/)
  assert.match(page, /Nenhuma vaga com esses filtros\./)
})
