import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { cleanResume, fromDraft, linesToList, pagesWarning, toDraft } from '../src/services/aiResumeFormat.ts'

const root = new URL('../', import.meta.url)
const read = (path: string) => readFileSync(new URL(path, root), 'utf8').replace(/\r\n/g, '\n')

const CONTENT = {
  summary: 'Profissional de atendimento.',
  experiences: [{ role: 'Atendente', company: 'Padaria', period: '2021 – 2025', location: '', highlights: ['Caixa', 'Balcão'] }],
  education: [{ course: 'Ensino médio', institution: '', period: '2016' }],
  courses: ['Atendimento — SENAC'],
  skills: ['Caixa', 'Vitrine'],
  languages: [{ language: 'Inglês', level: 'básico' }],
}

test('editor: lists are edited one per line and come back clean (bullets and empty rows dropped)', () => {
  assert.deepEqual(linesToList('- Caixa\n\n• Balcão  \n* Vitrine\n'), ['Caixa', 'Balcão', 'Vitrine'])
  const draft = toDraft(CONTENT)
  assert.equal(draft.experiences[0].highlights, 'Caixa\nBalcão')
  assert.equal(draft.skills, 'Caixa\nVitrine')
  assert.deepEqual(fromDraft(draft), CONTENT)
  const withEmpty = { ...draft, experiences: [...draft.experiences, { role: '', company: '', period: '2020', location: '', highlights: 'x' }], languages: [{ language: '', level: 'fluente' }] }
  const clean = fromDraft(withEmpty)
  assert.equal(clean.experiences.length, 1)
  assert.deepEqual(clean.languages, [])
  assert.deepEqual(cleanResume({ ...CONTENT, summary: '  Texto  ' }).summary, 'Texto')
})

test('more than 2 pages: a warning in the review, nothing blocked', () => {
  assert.equal(pagesWarning(2, 2), null)
  assert.equal(pagesWarning(null, 2), null)
  assert.match(pagesWarning(3, 2) ?? '', /3 páginas \(o máximo recomendado é 2\)/)
})

test('"Versão AK Talent": text or image reading (with the warning), review next to the original, approval', () => {
  const section = read('src/panel/AIResumeSection.tsx')
  for (const text of ['Gerar currículo sem contatos', 'Ler a imagem com IA', 'Enviar a imagem e gerar', 'será enviada à OpenAI só para ler as informações profissionais', 'O envio fica registrado']) {
    assert.ok(section.includes(text), text)
  }
  // The image goes only after the confirmation, and a scanned PDF offers it.
  assert.match(section, /generateAIResume\(applicationId, source, source === 'image'\)/)
  assert.match(section, /\/escaneado\/\.test\(err\.message\)\) setScanned\(true\)/)

  const review = read('src/panel/AIResumeReview.tsx')
  for (const text of ['Aprovar e usar no link', 'Salvar rascunho', 'Ver PDF', 'Atualizar prévia', 'Encontramos possíveis contatos no texto', 'Confira com o original']) {
    assert.ok(review.includes(text), text)
  }
  assert.match(review, /<ResumePanel[\s\S]*canEdit=\{false\}/)
  assert.match(review, /\['original', 'Original'\],\s*\['editar', 'Versão AK'\],\s*\['pdf', 'PDF'\]/)

  const card = read('src/panel/ClientResumeCard.tsx')
  assert.match(card, /<AIResumeSection/)
  assert.match(card, /O cliente vê a versão AK Talent \(PDF sem contatos\)/)
  assert.match(read('src/services/aiResumeService.ts'), /X-Page-Count/)
})
