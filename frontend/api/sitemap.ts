// Vercel Function behind /sitemap.xml (rewrite in vercel.json). Logic: src/services/sitemap.ts.
import { renderSitemap } from '../src/services/sitemap.js'

export async function GET(request: Request): Promise<Response> {
  const url = new URL(request.url)
  const xml = await renderSitemap({ siteOrigin: url.origin, apiBase: process.env.VITE_API_BASE_URL ?? '', fetchImpl: fetch })
  return new Response(xml, {
    headers: {
      'Content-Type': 'application/xml; charset=utf-8',
      'Cache-Control': 'public, max-age=0, s-maxage=600, stale-while-revalidate=3600',
    },
  })
}
