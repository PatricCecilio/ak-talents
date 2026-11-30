import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import {
  RECOMMENDATION_OPTIONS,
  concernsRequired,
  draftFrom,
  draftPayload,
  draftProblem,
  formatSalarySuggestion,
  opinionReady,
} from '../src/services/opinionFormat.ts'
import type { Opinion } from '../src/types/pipeline.ts'

const root = new URL('../', import.meta.url)
const read = (path: string) => readFileSync(new URL(path, root), 'utf8')

const opinion = (fields: Partial<Opinion> = {}): Opinion => ({
  version: 1,
  strengths: 'Boa comunicação.',
  concerns: null,
  availability: 'Imediata',
  salary_expectation: 'R$ 2.500',
  recommendation: 'recommend',
  recommendation_label: 'Recomendo',
  comment: null,
  author_name: 'Rita',
  created_at: '2026-11-29T12:00:00Z',
  imported: false,
  ...fields,
})

test('the three recommendations, in the order the team reads them', () => {
  assert.deepEqual(RECOMMENDATION_OPTIONS.map((option) => option.label), ['Recomendo', 'Recomendo com ressalvas', 'Não recomendo'])
  assert.equal(concernsRequired('recommend'), false)
  assert.equal(concernsRequired('recommend_with_reservations'), true)
  assert.equal(concernsRequired('not_recommend'), true)
})

test('the form checks the same rules as the API, field by field', () => {
  const empty = draftFrom(null)
  assert.deepEqual(draftProblem(empty), { field: 'opinion_recommendation', message: 'Escolha a recomendação.' })
  assert.equal(draftProblem({ ...empty, recommendation: 'recommend', strengths: '  ' })?.field, 'opinion_strengths')
  assert.equal(draftProblem({ ...empty, recommendation: 'not_recommend', strengths: 'Boa.' })?.field, 'opinion_concerns')
  assert.equal(draftProblem({ ...empty, recommendation: 'recommend', strengths: 'Boa.' }), null)
})

test('a new opinion suggests the salary from the profile; an edit starts from the current version', () => {
  assert.equal(formatSalarySuggestion(2500), 'R$ 2.500')
  assert.equal(formatSalarySuggestion(null), '')
  assert.equal(draftFrom(null, 2500).salaryExpectation, 'R$ 2.500')
  const edit = draftFrom(opinion({ salary_expectation: null }), 2500)
  assert.equal(edit.salaryExpectation, '')
  assert.equal(edit.recommendation, 'recommend')
  assert.equal(edit.availability, 'Imediata')
})

test('the payload trims the text, drops empty optional fields and carries the version it was based on', () => {
  const payload = draftPayload(
    { recommendation: 'recommend', strengths: '  Boa.  ', concerns: ' ', availability: 'Imediata', salaryExpectation: '', comment: '' },
    3,
  )
  assert.deepEqual(payload, {
    recommendation: 'recommend',
    strengths: 'Boa.',
    concerns: undefined,
    availability: 'Imediata',
    salary_expectation: undefined,
    comment: undefined,
    based_on_version: 3,
  })
})

test('only a complete opinion lets the candidate go to the client (not the old free text)', () => {
  assert.equal(opinionReady(null), false)
  assert.equal(opinionReady({ opinion: null, history: [], can_edit: true }), false)
  assert.equal(opinionReady({ opinion: opinion({ recommendation: null, strengths: null, imported: true }), history: [], can_edit: true }), false)
  assert.equal(opinionReady({ opinion: opinion(), history: [], can_edit: true }), true)
})

test('application page: opinion card after the candidate, form opened from the move dialog or ?parecer=1', () => {
  const page = read('src/panel/ApplicationPage.tsx')
  assert.match(page, /<OpinionCard[\s\S]*onSaved=\{\(opinion\) => \{\s*setDetail\(\{ \.\.\.detail, opinion \}\)/)
  assert.match(page, /searchParams\.get\('parecer'\) === '1'/)
  assert.match(page, /onWriteOpinion=\{\(\) => \{[\s\S]*setTab\('candidato'\)[\s\S]*setEditingOpinion\(true\)/)
  assert.ok(page.indexOf('<OpinionCard') < page.indexOf('title="Notas internas"'))
  assert.doesNotMatch(page, /Parecer enviado ao cliente/)

  const card = read('src/panel/OpinionCard.tsx')
  for (const text of ['Pontos fortes', 'Pontos de atenção', 'Disponibilidade', 'Pretensão salarial', 'Comentário', 'Versões anteriores', 'Vai para o cliente junto com o candidato']) {
    assert.ok(card.includes(text), text)
  }
  assert.match(card, /saveOpinion\(applicationId, draftPayload\(draft, current\?\.version \?\? null\)\)/)
  assert.match(card, /label=\{current \? 'Salvar nova versão' : 'Salvar parecer'\}/)
})
