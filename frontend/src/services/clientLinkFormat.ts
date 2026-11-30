// Pure helpers of the client link (no imports: the tests load this file).

/** wa.me link with the message ready (the recruiter picks the contact in WhatsApp). */
export function whatsappShareLink(jobTitle: string, url: string, expiresAt: string): string {
  const until = new Date(expiresAt).toLocaleDateString('pt-BR')
  const text = `Olá! Seguem os finalistas da AK Talent para a vaga ${jobTitle}. Veja o resumo, o parecer e o currículo de cada um e registre se aprova: ${url}\n\nO link vale até ${until}.`
  return `https://wa.me/?text=${encodeURIComponent(text)}`
}
