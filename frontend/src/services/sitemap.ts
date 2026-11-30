// sitemap.xml for search engines: the public pages and every published job (Google Jobs reads the job pages).
// No runtime imports: used by the Vercel Function (api/sitemap.ts) and loaded directly by the tests.

export interface SitemapJob {
  slug: string
  published_at?: string | null
  created_at: string
}

const STATIC_PATHS = ['/', '/vagas', '/solucoes/recrutamento', '/privacidade']

function escapeXml(text: string): string {
  return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&apos;')
}

export function buildSitemap(siteOrigin: string, jobs: SitemapJob[]): string {
  const origin = siteOrigin.replace(/\/$/, '')
  const urls = [
    ...STATIC_PATHS.map((path) => `  <url><loc>${escapeXml(origin + path)}</loc></url>`),
    ...jobs.map((job) => {
      const lastmod = new Date(job.published_at || job.created_at).toISOString().slice(0, 10)
      return `  <url><loc>${escapeXml(`${origin}/vagas/${encodeURIComponent(job.slug)}`)}</loc><lastmod>${lastmod}</lastmod></url>`
    }),
  ]
  return `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls.join('\n')}\n</urlset>\n`
}

/** Published jobs from the API; on any failure, only the fixed pages (never an error page for the robot). */
export async function renderSitemap(options: { siteOrigin: string; apiBase: string; fetchImpl: typeof fetch }): Promise<string> {
  let jobs: SitemapJob[] = []
  try {
    const response = await options.fetchImpl(`${options.apiBase.replace(/\/$/, '')}/jobs`, { headers: { Accept: 'application/json' } })
    if (response.ok) jobs = ((await response.json()) as SitemapJob[]).filter((job) => job && typeof job.slug === 'string')
  } catch {
    jobs = []
  }
  return buildSitemap(options.siteOrigin, jobs)
}
