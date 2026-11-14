import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { RESUME_ACCEPT, RESUME_MAX_BYTES, formatFileSize, resumeFileError, resumeTypeLabel } from '../src/services/resumeFile.ts'

const root = new URL('../', import.meta.url)
const read = (path: string) => readFileSync(new URL(path, root), 'utf8')
const MB = 1024 * 1024

test('only PDF, DOC, DOCX, JPG and PNG up to 5 MB go to the API', () => {
  for (const name of ['cv.pdf', 'CV.DOCX', 'cv.doc', 'foto.jpeg', 'foto.JPG', 'cv.png']) {
    assert.equal(resumeFileError({ name, size: 1000 }), '', name)
  }
  for (const name of ['cv.exe', 'cv.html', 'cv.svg', 'curriculo', 'cv.pdf.exe', 'cv.odt']) {
    assert.equal(resumeFileError({ name, size: 1000 }), 'Envie o currículo em PDF, DOC, DOCX, JPG ou PNG.', name)
  }
  assert.equal(resumeFileError({ name: 'cv.pdf', size: 0 }), 'O arquivo está vazio. Confira e envie de novo.')
  assert.equal(resumeFileError({ name: 'cv.pdf', size: RESUME_MAX_BYTES }), '')
  assert.equal(resumeFileError({ name: 'cv.pdf', size: 5 * MB + 1 }), 'O arquivo passa de 5 MB. Envie um arquivo menor.')
  assert.match(RESUME_ACCEPT, /\.pdf,\.doc,\.docx,\.jpg,\.jpeg,\.png/)
})

test('sizes and types are shown in plain Portuguese', () => {
  assert.equal(formatFileSize(300), '1 KB')
  assert.equal(formatFileSize(230 * 1024), '230 KB')
  assert.equal(formatFileSize(1.5 * MB), '1,5 MB')
  assert.equal(resumeTypeLabel('docx'), 'Word')
  assert.equal(resumeTypeLabel('jpg'), 'Foto')
  assert.equal(resumeTypeLabel('xyz'), 'Arquivo')
})

test('the file goes straight to the bucket and is opened only through a fresh link', () => {
  const service = read('src/services/resumeService.ts')
  assert.match(service, /fetch\(ticket\.upload_url, \{ method: ticket\.method, headers: ticket\.headers, body: file \}\)/)
  assert.match(service, /'\/candidates\/me\/resume'/)
  assert.match(service, /`\/public\/applications\/\$\{token\}\/resume`/)
  assert.match(service, /getOwnResumeLink[\s\S]*'\/candidates\/me\/resume\/link'/)
})

test('"Meu perfil" and the apply panel show the file field only when the API has it on', () => {
  const page = read('src/pages/CandidatePage.tsx')
  assert.match(page, /setResumeUploadEnabled\(profile\.resume_upload_enabled === true\)/)
  assert.match(page, /\{resumeUploadEnabled \? <ResumeFileField file=\{resumeFile\} onChange=\{setResumeFile\} \/> : null\}/)
  assert.match(page, /resumeUploadEnabled \? setApplyPanelJobId\(job\.id\) : void handleApply\(job\.id\)/)
  const field = read('src/components/candidate/ResumeFileField.tsx')
  for (const label of ['Anexar currículo', 'Trocar arquivo', 'Remover', 'Abrir']) assert.match(field, new RegExp(label))
  // The résumé link stays as an option.
  assert.match(page, /Currículo, link \(opcional\)/)
})

test('public form: optional file, sent after the application, never undoing it', () => {
  const page = read('src/pages/JobDetailPage.tsx')
  assert.match(page, /\{resumeUploadOn \? \(/)
  assert.match(page, /await attachResume\(response\.public_screening_token, response\.resume_upload_available, response\.resume_already_on_file\)/)
  assert.match(page, /Sua candidatura foi enviada, mas o currículo não foi anexado\./)
})

test('panel: "Ver currículo" on the application and on the candidate profile, with a fresh link each time', () => {
  const button = read('src/panel/ViewResumeButton.tsx')
  assert.match(button, /`\/panel\/applications\/\$\{source\.id\}\/resume\/link`/)
  assert.match(button, /`\/panel\/candidates\/\$\{source\.id\}\/resume\/link`/)
  assert.match(button, /Ver currículo/)
  assert.match(button, /if \(!file\) return null/)
  assert.match(read('src/panel/ApplicationPage.tsx'), /<ViewResumeButton file=\{candidate\.resume_file\} source=\{\{ kind: 'application', id: detail\.id \}\} \/>/)
  assert.match(read('src/panel/CandidateProfilePage.tsx'), /<ViewResumeButton file=\{candidate\.resume_file\} source=\{\{ kind: 'candidate', id: candidate\.id \}\} \/>/)
})
