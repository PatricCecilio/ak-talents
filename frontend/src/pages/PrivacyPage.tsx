import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Container } from '../components/Container'
import {
  PRIVACY_CONTACT_EMAIL,
  PRIVACY_POLICY_LAST_UPDATED,
  PRIVACY_POLICY_VERSION,
} from '../services/privacyPolicy'

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-10">
      <h2 className="font-display text-xl font-bold text-ink-950 sm:text-2xl">{title}</h2>
      <div className="mt-3 grid gap-3 text-base leading-7 text-ink-700">{children}</div>
    </section>
  )
}

function List({ items }: { items: ReactNode[] }) {
  return (
    <ul className="grid gap-2 pl-5 [list-style:disc]">
      {items.map((item, index) => (
        <li key={index}>{item}</li>
      ))}
    </ul>
  )
}

export function PrivacyPage() {
  const contactEmail = (
    <a href={`mailto:${PRIVACY_CONTACT_EMAIL}`} className="font-semibold text-gold-800 underline underline-offset-2 hover:text-ink-950">
      {PRIVACY_CONTACT_EMAIL}
    </a>
  )

  return (
    <Container className="py-12 sm:py-16">
      <article className="mx-auto max-w-3xl">
        <p className="text-xs font-semibold uppercase tracking-[0.16em] text-gold-800">LGPD</p>
        <h1 className="mt-3 font-display text-3xl font-bold leading-tight tracking-[-0.02em] text-ink-950 sm:text-4xl">
          Política de Privacidade
        </h1>
        <p className="mt-4 text-sm text-ink-600">
          Última atualização: {PRIVACY_POLICY_LAST_UPDATED} · Versão {PRIVACY_POLICY_VERSION}
        </p>
        <p className="mt-6 text-lg leading-8 text-ink-700">
          Esta política explica, em linguagem simples, quais dados pessoais a AK Talent coleta, por que coleta, com quem
          compartilha e como você pode exercer seus direitos, conforme a Lei Geral de Proteção de Dados (Lei nº 13.709/2018).
        </p>

        <Section title="1. Quem somos">
          <p>
            A AK Talent é operada por AK Talent (63.263.799 PATRIC CECILIO), Microempreendedor Individual, inscrita no
            CNPJ sob o nº 63.263.799/0001-29. Somos uma empresa de recrutamento: nossa equipe conduz todo o processo seletivo
            para as empresas clientes usando a plataforma AK Talent e envia a elas o resultado. Somos responsáveis
            (controladores) pelos dados tratados nesta plataforma.
          </p>
          <p>Para qualquer assunto sobre seus dados, fale com a gente pelo e-mail {contactEmail}.</p>
        </Section>

        <Section title="2. Quais dados coletamos">
          <p>
            <strong>Candidatos que se candidatam pelo site:</strong> nome completo, e-mail, telefone/WhatsApp, cidade e, se
            informado, bairro, as respostas da triagem da vaga, as mensagens que você escrever no chat e, se você quiser
            anexar, o arquivo do seu currículo.
          </p>
          <p>
            <strong>Candidatos com conta:</strong> nome, e-mail e senha (guardada de forma criptografada), e os dados que
            você escolher preencher no perfil: telefone, cidade, estado, cargo desejado, resumo profissional, habilidades,
            anos de experiência, pretensão salarial, modelo de trabalho, LinkedIn, portfólio, o link do seu currículo e o
            arquivo do seu currículo (PDF, Word ou foto), se você anexar.
          </p>
          <p>
            <strong>Empresas clientes:</strong> nome e CNPJ da empresa, cidade e estado, nome do responsável, WhatsApp e, se
            informado, e-mail, além dos dados das vagas. Esses dados são cadastrados pela equipe AK Talent: as empresas
            clientes não têm conta na plataforma.
          </p>
          <p>
            <strong>Quem entra com o Google:</strong> recebemos do Google apenas seu nome, seu e-mail (já verificado pelo
            Google) e um identificador da sua conta Google, usados para criar sua conta e para você entrar. Não recebemos sua
            senha do Google nem acesso a outros dados da sua conta. Se você já tinha conta aqui com o mesmo e-mail, ela passa
            a entrar com o Google, e a senha antiga deixa de funcionar.
          </p>
          <p>
            <strong>Dados técnicos:</strong> o endereço IP de quem acessa, usado para segurança (por exemplo, para limitar
            tentativas repetidas de login). Para manter você conectado, guardamos no seu navegador apenas os dados da sua
            sessão. Não usamos ferramentas de publicidade.
          </p>
          <p>
            <strong>Estatísticas de visitas:</strong> usamos as estatísticas de visitas da Vercel (Vercel Web Analytics)
            para contar as visitas às páginas públicas do site (início, vagas e esta política) e entender quais páginas são
            mais vistas. Elas não usam cookies e não identificam quem visita: recebemos só números agregados, como a página
            visitada (sem nada do que vem depois do "?"), o site de origem da visita, o país e o tipo de aparelho e
            navegador. Nada é medido nas áreas logadas, no login ou no cadastro, e não enviamos seu nome, e-mail, telefone
            nem dados de candidatura.
          </p>
        </Section>

        <Section title="3. Para que usamos seus dados">
          <List
            items={[
              'Conduzir processos seletivos: analisar candidaturas, organizar a triagem e entrar em contato sobre as vagas.',
              'Criar e manter as contas de candidatos na plataforma.',
              'Apresentar candidatos às empresas clientes nas vagas em que eles se candidataram, por um link de acesso restrito enviado pela AK Talent.',
              'Manter a plataforma segura e prevenir fraudes e abusos.',
              'Cumprir obrigações legais e responder a autoridades quando a lei exigir.',
            ]}
          />
          <p>
            A triagem inicial de uma vaga pode usar regras automáticas definidas para aquela vaga (por exemplo, disponibilidade
            de horário). A decisão sobre seguir ou não no processo é sempre tomada por pessoas da nossa equipe ou da empresa
            contratante, e você pode pedir a revisão de qualquer resultado.
          </p>
          <p>
            <strong>Inteligência artificial como apoio:</strong> quando você chega à etapa final de um processo, a nossa
            equipe pode usar uma ferramenta de inteligência artificial (OpenAI) para redigir um rascunho do resumo
            profissional que apresentamos à empresa contratante. A ferramenta recebe só informações profissionais: o texto
            do currículo sem telefone, e-mail, endereço, documentos e dados pessoais (como idade e estado civil), com o seu
            nome substituído por uma marca; o cargo, a experiência e as habilidades do perfil; o parecer da nossa equipe; e
            os dados da vaga. Currículos em foto ou escaneados não são enviados. A IA não toma nenhuma decisão sobre você:
            o texto é um rascunho que uma pessoa da nossa equipe revisa, corrige e aprova antes de qualquer envio, e fica
            registrado quem aprovou. Você pode pedir a revisão do resumo ou que ele seja feito sem o uso de IA.
          </p>
          <p>
            <strong>Currículo na versão AK Talent:</strong> para apresentar você à empresa sem expor seus contatos, a nossa
            equipe pode usar a mesma ferramenta de IA para reorganizar o seu currículo em um modelo padrão da AK Talent, só
            com as informações profissionais que estão nele (resumo, experiências, formação, cursos, habilidades e
            idiomas), sem telefone, e-mail, endereço, documentos, data de nascimento, estado civil, filhos, foto ou links.
            Seu nome vem do nosso cadastro e não é enviado à IA. Quando o currículo tem texto (PDF ou Word), a ferramenta
            recebe só esse texto já sem os dados de contato e pessoais. Quando o currículo é uma foto ou um PDF
            escaneado, e só se a nossa equipe escolher essa opção, a imagem completa do currículo (que pode conter os seus
            contatos) é enviada à OpenAI apenas para ler as informações profissionais; cada envio fica registrado. A
            versão gerada é um rascunho: uma pessoa da nossa equipe confere com o original, corrige e aprova, e o sistema
            verifica que não há contatos antes de ela ser usada.
          </p>
          <p>
            Tratamos seus dados com base no seu consentimento, na execução de procedimentos ligados ao processo seletivo que
            você pediu para participar, no nosso legítimo interesse em manter a plataforma segura e no cumprimento de
            obrigações legais.
          </p>
        </Section>

        <Section title="4. Com quem compartilhamos">
          <p>Nunca vendemos seus dados. Compartilhamos apenas o necessário com:</p>
          <List
            items={[
              <>
                <strong>Empresas clientes:</strong> quando você chega à etapa final de uma vaga em que se candidatou, a AK
                Talent apresenta você à empresa contratante por um link de acesso restrito, sem login, enviado à empresa pelo
                WhatsApp ou por e-mail. O link mostra só o seu nome, o resumo profissional aprovado pela nossa equipe, o
                parecer da nossa equipe e, quando escolhermos, o seu currículo (o arquivo que você enviou, depois de
                conferirmos que ele não traz telefone, e-mail nem endereço, ou uma versão sem esses dados).{' '}
                <strong>Seu telefone, e-mail e endereço não aparecem no link.</strong> O link vale por tempo limitado (em
                geral, 15 dias), pode ser desativado a qualquer momento, não aparece em buscadores e registra os acessos e as
                decisões. Pelo link, a empresa registra se aprova ou não a sua candidatura, com o motivo; essa decisão é
                tomada por pessoas da empresa, e a AK Talent combina com você os próximos passos. A empresa não acessa a
                plataforma e só pode usar esses dados para aquele processo seletivo.
              </>,
              <>
                <strong>AppIntelli:</strong> fornecedora do chat do site e da triagem por conversa. Ela recebe as mensagens que
                você escreve no chat. Sua candidatura é identificada por um código; nome, e-mail e telefone não são enviados
                automaticamente.
              </>,
              <>
                <strong>OpenAI:</strong> quando você usa os assistentes de IA da plataforma (por exemplo, sugestões de perfil
                para candidatos), as informações digitadas nesses assistentes são enviadas à OpenAI para gerar a sugestão.
                Para o rascunho do resumo apresentado à empresa contratante (seção 3), a OpenAI recebe só as informações
                profissionais descritas ali, sem dados de contato, endereço ou documentos. Os servidores da OpenAI ficam fora
                do Brasil.
              </>,
              <>
                <strong>Hospedagem e infraestrutura:</strong> Vercel (site e servidor da plataforma) e Neon (banco de dados). O site também
                carrega fontes do Google Fonts, o que faz seu navegador se conectar aos servidores do Google.
              </>,
              <>
                <strong>Cloudflare:</strong> guarda os arquivos de currículo que você anexar (serviço Cloudflare R2), em
                armazenamento privado. Recebe só o arquivo; detalhes na seção 5.
              </>,
              <>
                <strong>Resend:</strong> envia os e-mails da sua conta, como o link de "Esqueci minha senha" e o aviso de senha
                alterada. Recebe só o seu e-mail e o texto da mensagem.
              </>,
              <>
                <strong>Vercel Web Analytics:</strong> recebe os dados de navegação das páginas públicas descritos acima, sem
                cookies e sem identificar o visitante, só para gerar as estatísticas de visitas da AK Talent.
              </>,
              <>
                <strong>Google:</strong> quando você escolhe "Continuar com o Google", o login acontece no Google, que nos
                confirma quem você é. Não enviamos ao Google seus dados de candidatura.
              </>,
              <>
                <strong>WhatsApp (Meta):</strong> usamos o WhatsApp para falar com candidatos e para enviar às empresas
                clientes o link de apresentação dos finalistas. As mensagens passam pelos servidores do WhatsApp.
              </>,
              <>
                <strong>Autoridades públicas:</strong> somente quando a lei ou uma ordem judicial exigir.
              </>,
            ]}
          />
          <p>
            Alguns desses fornecedores mantêm servidores fora do Brasil. Nesses casos, a transferência internacional ocorre
            para a prestação do serviço e com as garantias previstas na LGPD.
          </p>
        </Section>

        <Section title="5. Currículo em arquivo">
          <p>
            Anexar o arquivo do currículo é opcional: você pode, em vez disso (ou junto), informar um link. Aceitamos PDF,
            Word (DOC e DOCX) e foto (JPG e PNG), até 5 MB. Conferimos o tipo real do arquivo e, nas fotos, apagamos os dados
            escondidos que a câmera grava (como data, modelo do aparelho e localização).
          </p>
          <p>
            <strong>Onde fica:</strong> no Cloudflare R2, serviço de armazenamento da Cloudflare, em uma área privada. O
            arquivo não tem endereço público: ele só abre por um link temporário, válido por 5 minutos, gerado na hora para
            quem tem permissão.
          </p>
          <p>
            <strong>Transferência internacional:</strong> a Cloudflare pode guardar o arquivo em servidores fora do Brasil
            (por exemplo, nos Estados Unidos ou na Europa). Essa transferência acontece só para guardar o arquivo e segue as
            garantias previstas na LGPD, com as obrigações contratuais de proteção de dados assumidas pela Cloudflare.
          </p>
          <p>
            <strong>Quem acessa:</strong> você (na sua conta, em "Meu perfil"), a administração da AK Talent e a recrutadora
            da AK Talent responsável por uma vaga em que você se candidatou. A Cloudflare só guarda o arquivo e não o usa para
            outros fins. Quando você chega à etapa final de um processo, a empresa contratante pode ver o currículo no
            link de apresentação, só depois de conferirmos que ele não traz telefone, e-mail nem endereço (seção 4).
          </p>
          <p>
            <strong>Currículo anexado pela equipe:</strong> a administração da AK Talent ou a recrutadora responsável por
            uma vaga em que você se candidatou também pode anexar, trocar ou remover o arquivo do seu currículo, por exemplo
            quando você o manda por WhatsApp ou e-mail. Fica registrado quem da equipe anexou, e valem as mesmas regras desta
            seção (tipo conferido, dados escondidos das fotos apagados, quem acessa e por quanto tempo). Na sua conta, ele
            aparece como "Anexado pela equipe AK Talent", e você pode trocá-lo ou removê-lo quando quiser.
          </p>
          <p>
            <strong>Por quanto tempo:</strong> pelo mesmo prazo dos dados de candidatura (seção 6). Quando você troca o
            arquivo, o anterior é apagado na hora. Envios que não chegaram a ser concluídos são apagados em até 1 dia.
          </p>
          <p>
            <strong>Como excluir:</strong> com conta, em "Meu perfil", no botão "Remover" (o arquivo é apagado na hora). Sem
            conta, ou se preferir, peça pelo e-mail {contactEmail}. Quando você pede a exclusão dos seus dados, o arquivo do
            currículo é apagado junto, com todas as versões guardadas.
          </p>
        </Section>

        <Section title="6. Por quanto tempo guardamos">
          <p>
            <strong>Candidatos:</strong> guardamos os dados de candidatura por até 24 meses após o encerramento do último
            processo seletivo de que você participou, para que você possa ser considerado em novas vagas parecidas. Se você
            pedir a exclusão antes disso, apagamos antes.
          </p>
          <p>
            <strong>Empresas clientes:</strong> guardamos os dados durante a relação comercial e, depois, pelo prazo exigido
            por obrigações legais e fiscais.
          </p>
          <p>
            Dados de contas ficam guardados enquanto a conta existir. Depois desses prazos, os dados são apagados ou
            anonimizados, exceto quando a lei exigir que sejam mantidos por mais tempo.
          </p>
        </Section>

        <Section title="7. Seus direitos">
          <p>Pela LGPD, você pode, a qualquer momento:</p>
          <List
            items={[
              'Confirmar se tratamos seus dados e ter acesso a eles.',
              'Corrigir dados incompletos, errados ou desatualizados.',
              'Pedir que dados desnecessários ou tratados em desacordo com a lei sejam anonimizados, bloqueados ou apagados.',
              'Pedir a portabilidade dos seus dados para outro fornecedor.',
              'Saber com quem compartilhamos seus dados.',
              'Revogar seu consentimento e pedir a exclusão dos dados tratados com base nele.',
              'Pedir a revisão de decisões tomadas apenas com base em tratamento automatizado.',
              'Reclamar à Autoridade Nacional de Proteção de Dados (ANPD).',
            ]}
          />
        </Section>

        <Section title="8. Como exercer seus direitos">
          <p>
            Envie um e-mail para {contactEmail} dizendo o que você precisa. Para proteger seus dados, podemos pedir uma
            confirmação de identidade. Respondemos em até 15 dias.
          </p>
        </Section>

        <Section title="9. Como protegemos seus dados">
          <p>
            Usamos conexão segura (HTTPS), senhas guardadas de forma criptografada, acesso restrito à equipe que precisa dos
            dados, limites contra tentativas repetidas de acesso e de envio de arquivos, e arquivos de currículo em
            armazenamento privado, abertos só por links temporários. Nenhum sistema é totalmente imune a incidentes; se algo
            acontecer que possa trazer risco a você, avisaremos você e a ANPD conforme a lei.
          </p>
        </Section>

        <Section title="10. Mudanças nesta política">
          <p>
            Podemos atualizar esta política. A data e a versão no topo desta página mostram a última atualização. Quando a
            mudança for importante, avisaremos pelos nossos canais.
          </p>
        </Section>

        <p className="mt-12 border-t border-slate-200 pt-6 text-sm text-ink-600">
          Dúvidas? Escreva para {contactEmail}.{' '}
          <Link to="/" className="font-semibold text-gold-800 hover:text-ink-950">
            Voltar para o início
          </Link>
        </p>
      </article>
    </Container>
  )
}
