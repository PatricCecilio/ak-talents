import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { RESUME_ACCEPT, RESUME_MAX_BYTES, formatFileSize, resumeFileError, resumeOrigin, resumeTypeLabel } from '../src/services/resumeFile.ts'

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

test('panel: the file is shown in the page on the application and on the candidate profile', () => {
  const panel = read('src/panel/ResumePanel.tsx')
  const service = read('src/services/resumeService.ts')
  // Same access rule as each page, a fresh link each time (5 minutes), inline only for showing in the page.
  assert.match(service, /`\/panel\/applications\/\$\{source\.id\}\/resume`/)
  assert.match(service, /`\/panel\/candidates\/\$\{source\.id\}\/resume`/)
  assert.match(service, /`\$\{panelResumePath\(source\)\}\/link\?view=\$\{view\}`/)
  assert.match(panel, /getPanelResumeLink\(source, 'inline'\)/)
  assert.match(panel, /getPanelResumeLink\(source, 'download'\)/)
  // PDF in the browser's own viewer (computers), photo as an image, Word with "Baixar"; no third-party viewer.
  assert.match(panel, /<iframe key=\{shownLink\.value\.url\} src=\{`\$\{shownLink\.value\.url\}\$\{PDF_VIEW\}`\}/)
  assert.match(panel, /<img\s+key=\{shownLink\.value\.url\}\s+src=\{shownLink\.value\.url\}/)
  assert.match(panel, /const showsInPage = Boolean\(file\) && \(isImage \|\| \(isPdf && wide\)\)/)
  assert.match(panel, /Abrir em tela cheia/)
  assert.match(panel, /Arquivos Word não abrem na tela\. Baixe para ver\./)
  assert.doesNotMatch(panel + service, /docs\.google|view\.officeapps|pdfjs|pdf\.js/i)
  // An expired link is asked again (photos that fail, "Tela cheia" after 5 minutes).
  assert.match(panel, /entry\.value\.expires_in \* 1000 - LINK_MARGIN_MS/)
  assert.match(service, /window\.open\(link\.url, '_blank'\)[\s\S]*opened\.opener = null[\s\S]*window\.location\.assign\(link\.url\)/)

  for (const [page, kind, id] of [
    ['src/panel/ApplicationPage.tsx', 'application', String.raw`detail\.id`],
    ['src/panel/CandidateProfilePage.tsx', 'candidate', String.raw`candidate\.id`],
  ]) {
    const source = read(page)
    assert.match(source, new RegExp(String.raw`<ResumePanel\s+file=\{candidate\.resume_file\}\s+source=\{\{ kind: '${kind}', id: ${id} \}\}`))
    assert.match(source, /canEdit=\{resumeUploadOn\}/)
  }
})

test('panel: the team attaches, replaces and removes the file, replacing the candidate file only after confirming', () => {
  const panel = read('src/panel/ResumePanel.tsx')
  const service = read('src/services/resumeService.ts')
  assert.match(service, /uploadPanelResume[\s\S]*upload\(panelResumePath\(source\), file, true\)/)
  assert.match(service, /removePanelResume[\s\S]*\{ method: 'DELETE' \}/)
  assert.match(panel, /if \(file && !file\.uploaded_by_team\) setConfirming\('replace'\)/)
  assert.match(panel, /Este currículo foi enviado pelo candidato\. Substituir\?/)
  assert.match(panel, /Não dá para desfazer\./)
  // Same checks before sending as the candidate's own upload; feedback next to the buttons.
  assert.match(panel, /const problem = resumeFileError\(chosen\)/)
  assert.match(panel, /role=\{feedback\.tone === 'error' \? 'alert' : 'status'\}/)
  for (const label of ['Anexar currículo', 'Enviando…', 'Trocado ✓', 'Removendo…', String.raw`Sem currículo em arquivo\.`]) {
    assert.match(panel, new RegExp(label))
  }
  // Without the file storage (resume_upload off) nothing can be attached.
  assert.match(panel, /\{canEdit \? \(/)
})

test('who attached the file: the team member in the panel, "the AK team" for the candidate', () => {
  assert.equal(resumeOrigin({ uploaded_by_team: false, uploaded_at: '2026-11-12T10:00:00Z' }), 'Enviado pelo candidato · 12/11/2026')
  assert.equal(resumeOrigin({ uploaded_by_team: true, uploaded_by_name: 'Rita Lima', uploaded_at: '2026-11-12T10:00:00Z' }), 'Anexado por Rita Lima · 12/11/2026')
  assert.equal(resumeOrigin({ uploaded_by_team: true, uploaded_by_name: null }), 'Anexado por equipe AK Talent')
  assert.match(read('src/components/candidate/ResumeFileField.tsx'), /file\.uploaded_by_team \? ' · Anexado pela equipe AK Talent' : ''/)
})

test('CSP: frames and images only from the site and the services it already uses, plus the résumé bucket', () => {
  const config = JSON.parse(read('vercel.json')) as { headers: Array<{ source: string; headers: Array<{ key: string; value: string }> }> }
  const all = config.headers.find((entry) => entry.source === '/(.*)')
  const csp = all?.headers.find((header) => header.key === 'Content-Security-Policy')?.value ?? ''
  const directive = (name: string) => (csp.split(';').map((part) => part.trim()).find((part) => part.startsWith(`${name} `)) ?? '').split(/\s+/).slice(1)
  assert.deepEqual(directive('frame-src'), [
    "'self'",
    'blob:', // PDF preview of the "versão AK Talent" in the panel (generated in the browser session)
    'https://accounts.google.com', // "Continuar com o Google" button
    'https://www.appintelli.com.br', // AppIntelli chat
    'https://*.r2.cloudflarestorage.com', // résumé PDF in the panel
    'https://vercel.live', // Vercel toolbar on preview deploys
  ])
  assert.deepEqual(directive('img-src'), [
    "'self'",
    'data:',
    'blob:',
    'https://www.appintelli.com.br',
    'https://*.r2.cloudflarestorage.com', // résumé photo in the panel
    'https://vercel.live',
    'https://vercel.com',
  ])
  // Only these two directives: scripts, styles and API calls are not restricted by this header.
  assert.deepEqual(csp.split(';').map((part) => part.trim().split(' ')[0]), ['frame-src', 'img-src'])
  // The chat and Google sign-in frames come from the origins listed above.
  assert.match(read('src/services/appIntelliWidgetLoader.ts'), /'https:\/\/www\.appintelli\.com\.br\/widget\.js'/)
  assert.match(read('src/services/googleIdentity.ts'), /https:\/\/accounts\.google\.com\/gsi\/client/)
})
