import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'

const root = new URL('../', import.meta.url)
const read = (path: string) => readFileSync(new URL(path, root), 'utf8')

test('candidate area starts with "Minhas candidaturas" and refreshes after applying', () => {
  const page = read('src/pages/CandidatePage.tsx')
  assert.match(page, /<MyApplicationsSection refreshKey=\{applicationsRefreshKey\} \/>/)
  assert.match(page, /setApplicationsRefreshKey\(\(key\) => key \+ 1\)/)
  assert.match(read('src/services/candidatePipelineService.ts'), /'\/candidates\/me\/applications'/)
})

test('friendly states: timeline while in progress, celebration when hired, closed message otherwise', () => {
  const section = read('src/components/candidate/MyApplicationsSection.tsx')
  assert.match(section, /item\.outcome === 'in_progress' && item\.step/)
  assert.match(section, /item\.outcome === 'hired'/)
  assert.match(section, /item\.outcome === 'closed'/)
  assert.match(section, /aria-current=\{active \? 'step' : undefined\}/)
  assert.match(section, /Você ainda não se candidatou a nenhuma vaga\./)
  // Status words come from the API mapping; the screen never shows internal stage names.
  assert.doesNotMatch(section, /finalist|ak_interview|client_approved|screening_status|finalist_summary/)
})

test('company name only when the API sends it', () => {
  const section = read('src/components/candidate/MyApplicationsSection.tsx')
  assert.match(section, /\[item\.company_name, item\.job_location\]\.filter\(Boolean\)/)
})

test('candidate screens use the landing look', () => {
  assert.doesNotMatch(read('src/components/candidate/MyApplicationsSection.tsx'), /components\/ui'/)
})

test('"Meu perfil": three groups, compact fields, and the save result on the button itself', () => {
  const page = read('src/pages/CandidatePage.tsx')
  for (const [id, title] of [
    ['perfil-pessoal', 'Dados pessoais'],
    ['perfil-profissional', 'Profissional'],
    ['perfil-curriculo', 'Currículo'],
  ]) {
    assert.match(page, new RegExp(`<ProfileGroup id="${id}" title="${title}"`))
  }
  assert.match(page, /<Input dense id="profile_email"/)
  // "Salvando…" then "Salvo ✓" on the button; problems right under it, never at the top of the page.
  assert.match(page, /<SaveButton\s+type="submit"\s+state=\{profileSave\.state\}\s+label="Salvar perfil"\s+error=\{profileSave\.error\}/)
  assert.match(page, /profileSave\.fail\('Confira os campos marcados em vermelho\.'\)/)
  assert.doesNotMatch(page, /Perfil salvo com sucesso|setProfileSuccess|Candidatura enviada com sucesso/)
  // "Candidatar-se": sent ✓ or the problem on the job's own card.
  assert.match(page, /appliedJobIds\.includes\(job\.id\)/)
  assert.match(page, /Candidatura enviada ✓/)
  assert.match(page, /applyError\?\.jobId === job\.id/)

  const button = read('src/components/ui/SaveButton.tsx')
  assert.match(button, /savingLabel = 'Salvando…'/)
  assert.match(button, /savedLabel = 'Salvo ✓'/)
  assert.match(button, /<p role="alert"/)
  assert.match(button, /<span role="status" className="sr-only">/)
  const hook = read('src/hooks/useSaveState.ts')
  assert.match(hook, /export const SAVED_MS = 2500/)
  assert.match(hook, /setState\('saving'\)[\s\S]*setState\('saved'\)[\s\S]*setTimeout\(\(\) => setState\('idle'\), SAVED_MS\)/)
  // Dense fields keep 16 px text (phones do not zoom in when the field gets focus).
  const input = read('src/components/ui/Input.tsx')
  assert.match(input, /\$\{dense \? 'h-11' : 'h-12'\} w-full min-w-0 rounded-lg border bg-white px-4 text-base/)
})

test('résumé file in "Meu perfil": each button shows how it went, next to it', () => {
  const field = read('src/components/candidate/ResumeFileField.tsx')
  for (const text of ["attached: 'Anexado ✓'", "replaced: 'Trocado ✓'", "removed: 'Arquivo removido.'", "'Enviando…'", "'Removendo…'"]) {
    assert.ok(field.includes(text), text)
  }
  assert.match(field, /<p role="alert"/)
  assert.doesNotMatch(field, /<Alert /)
})

test('"Meu perfil" on phones: city and state side by side, and the save button always in view', () => {
  const page = read('src/pages/CandidatePage.tsx')
  assert.match(page, /grid grid-cols-\[minmax\(0,1fr\)_6\.5rem\] gap-3 sm:grid-cols-\[minmax\(0,1fr\)_minmax\(0,1fr\)_7\.5rem\]/)
  assert.match(page, /<div className="sticky bottom-0 [^"]*sm:static[^"]*">\s*<SaveButton/)
})

test('the page clips sideways overflow without breaking sticky bars (clip, not hidden, on body and #root)', () => {
  const css = read('src/index.css')
  assert.match(css, /body \{[^}]*overflow-x: hidden;\s*overflow-x: clip;/)
  assert.match(css, /#root \{[^}]*overflow-x: hidden;\s*overflow-x: clip;/)
  // The build keeps only the last of two declarations, so Safari/iOS before 16 (no clip) get their own rule.
  assert.match(css, /@supports not \(overflow-x: clip\) \{\s*body,\s*#root \{\s*overflow-x: hidden;\s*\}\s*\}/)
})
