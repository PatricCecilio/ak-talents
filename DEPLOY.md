# Deploy da AK Talent (Vercel + Neon)

Passo a passo para publicar o **site** e a **API** na Vercel, com o banco **Postgres na Neon**, criar o **primeiro admin** e fazer um **teste rápido em produção**.

> O caminho antigo pelo Render foi abandonado (os arquivos `render.yaml` e `backend/DEPLOY_RENDER.md` foram removidos; o histórico está no Git).

> Regras de ouro
> - Nunca coloque senhas, chaves ou URLs de banco em arquivos do repositório (ele é **público**). Segredos vão **só** nas variáveis da Vercel.
> - Nunca rode `python -m app.database.seed` em produção (ele se recusa a rodar fora do ambiente local).
> - Migrações **não** rodam na subida da API (serverless). Rode-as do seu computador, uma vez por mudança de banco.

---

## Visão geral

| Parte | Onde | Projeto / recurso | Pasta raiz | Região |
|---|---|---|---|---|
| Site (React/Vite) | Vercel | `ak-talents` | `frontend` | CDN global |
| API (FastAPI) | Vercel | `ak-talent-api` | `backend` | `gru1` (São Paulo), fixada em `backend/vercel.json` |
| Banco (Postgres) | Neon, pelo Vercel Marketplace | ligado ao `ak-talent-api` | — | **AWS São Paulo (`aws-sa-east-1`)** |

**A API e o banco precisam ficar na mesma região** (latência a cada consulta). Se São Paulo não estiver disponível para um dos dois, escolha a região mais próxima comum aos dois antes de criar qualquer coisa.

Push na `main` publica automaticamente os dois projetos (site e API) em produção.

---

## A) API: projeto `ak-talent-api`

### A1. Projeto e Git
1. O projeto `ak-talent-api` é ligado à pasta `backend` (CLI: `vercel link` dentro de `backend/`).
2. No painel: **ak-talent-api → Settings → Git** → conectar o repositório `PatricCecilio/ak-talents`, com **Root Directory = `backend`**.
3. **Settings → Functions → Function Region** deve mostrar **São Paulo (gru1)** (vem do `vercel.json`).

A Vercel detecta o FastAPI sozinha: `app/main.py` com `app = FastAPI(...)`, dependências do `requirements.txt`, Python 3.12 (`.python-version`).

### A2. Banco Neon (painel)
1. **Vercel → Storage / Marketplace → Neon → Install** → *Create New Neon Account* → aceite os termos.
2. **Região: São Paulo (AWS sa-east-1)**. Plano: Free para começar.
3. Conecte o banco ao projeto **`ak-talent-api`** (pelo menos o ambiente **Production**).
4. A Neon cria no projeto, entre outras, `DATABASE_URL` (com pool, para a API) e `DATABASE_URL_UNPOOLED` (direta, para migrações).

### A3. Variáveis de ambiente (Production)

| Variável | Valor | Quem configura |
|---|---|---|
| `DATABASE_URL` | criada pela Neon (com pool) | automático |
| `ENVIRONMENT` | `production` | CLI |
| `BACKEND_CORS_ORIGINS` | `https://aktalent.com.br,https://www.aktalent.com.br` | CLI |
| `TRUST_PROXY_HEADERS` | `true` (IP real do visitante para o limite de tentativas) | CLI |
| `JWT_SECRET_KEY` | segredo aleatório, gerado no seu terminal (A4) | você |
| `APPINTELLI_INTEGRATION_SECRET` | opcional; gerado no seu terminal (A4) e combinado com o AppIntelli | você |
| `OPENAI_API_KEY` / `OPENAI_MODEL` | opcional; sem elas, as telas de IA mostram "indisponível" | você |

Para ver o que já existe: `vercel env ls production --cwd backend`.

### A4. Segredos

> **O que aprendemos no primeiro deploy**
> - **Não use `... | vercel env add` para segredos.** O valor chega vazio ou o comando falha **sem mostrar erro claro**, e nada é gravado (foi o que aconteceu com o `JWT_SECRET_KEY`).
> - A CLI (`vercel env add`) cria variáveis de **Production como Sensitive por padrão**.
> - Variáveis **Sensitive não podem ser lidas de volta** (nem pelo painel, nem pela CLI, nem pela API; o `vercel env pull` traz o valor vazio). Não dá para "copiar" uma Sensitive de um ambiente para outro: é preciso ter o valor original.
> - Depois de criar qualquer variável, **confira** com `vercel env ls production` (na pasta do projeto) antes de seguir.

**`JWT_SECRET_KEY` (recomendado: pelo painel)**
1. No seu terminal, gere o valor: `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
2. **Vercel → ak-talent-api → Settings → Environment Variables → Add**: nome `JWT_SECRET_KEY`, ambiente **Production**, tipo **Sensitive/Secret**, cole o valor e salve.
3. Feche o terminal (o valor não fica em arquivo nem no repositório).

Alternativa pela CLI, sem pipe (na pasta `backend`, que está ligada ao `ak-talent-api`):

```powershell
cd C:\Projetos\ak-talent\backend
$s = python -c "import secrets; print(secrets.token_urlsafe(48), end='')"
vercel env add JWT_SECRET_KEY production --value $s --yes
Remove-Variable s
vercel env ls production    # confira que JWT_SECRET_KEY aparece
```

**`APPINTELLI_INTEGRATION_SECRET`**: o mesmo caminho (painel, tipo Sensitive/Secret, ou `--value`). Gere o valor, **guarde-o** e configure o mesmo valor no painel do AppIntelli.

**Variáveis públicas do site (`VITE_*`)** vão para dentro do JavaScript do site; não faz sentido marcá-las como Sensitive. Para criá-las como `encrypted` (legíveis no painel), use o painel sem marcar Sensitive; a CLI as criaria como Sensitive por padrão.

Depois de mudar variáveis, é preciso um **novo deploy** (ou redeploy) do projeto para valerem.

### A5. Migrações (no SEU terminal, uma vez)

Use a connection string **direta** da Neon: **console.neon.tech → (projeto) → Connect**, com **Connection pooling desligado** (o host **não** tem `-pooler`). Não tente lê-la na Vercel: lá ela é Sensitive.

> **A connection string contém a senha do banco. Ela nunca pode aparecer na tela.** Não use `Read-Host` comum (ele mostra o que você cola), não cole a string direto num comando, não tire print do terminal enquanto ela estiver na área de transferência. Se ela vazar, troque a senha na Neon (a Vercel recebe a nova sozinha) e faça um **redeploy** do `ak-talent-api`.

Use o script (pede a string **oculta**, mostra só host e banco, pede confirmação e apaga a variável no final):

> **Trava de região:** os três scripts (`migrar-producao.ps1`, `ver-versao-producao.ps1`, `criar-admin.ps1`) conferem se o host contém `sa-east-1` (a região da produção). Se não contiver, mostram um aviso em vermelho e só seguem se você digitar `PRODUCAO` (exatamente assim, em maiúsculas); qualquer outra resposta cancela. Banco de desenvolvimento em outra região: a resposta certa é cancelar.

```powershell
powershell -ExecutionPolicy Bypass -File C:\Projetos\ak-talent\backend\scripts\migrar-producao.ps1
```

Ou, manualmente, com a entrada oculta (`-AsSecureString`) e convertendo para texto só em memória:

```powershell
cd C:\Projetos\ak-talent\backend
$s = Read-Host "Cole a connection string DIRETA da Neon (fica oculta)" -AsSecureString
$b = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)
$env:DATABASE_URL = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b)
[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b); Remove-Variable s, b

# Confira o destino ANTES de migrar (só host e banco; deve ser a Neon, sem -pooler):
.\.venv\Scripts\python.exe -c "from sqlalchemy.engine import make_url; from app.core.config import settings; u = make_url(settings.DATABASE_URL); print('Destino:', u.host, '/', u.database)"

.\.venv\Scripts\python.exe -m app.database.migrate
Remove-Item Env:DATABASE_URL
```

A variável do terminal tem prioridade sobre o `backend/.env` local; mesmo assim, só migre se o "Destino" for a Neon.

Banco vazio → "Banco criado do zero e marcado na versão mais recente." Banco existente → "Banco atualizado (alembic upgrade head)."

**Só conferir a versão do banco** (sem migrar): o script abaixo pede a string oculta do mesmo jeito, mostra só host e banco, roda apenas `SELECT version_num FROM alembic_version` numa transação somente leitura, compara com as migrações do código da pasta e apaga a variável no final. Não altera nada no banco.

```powershell
powershell -ExecutionPolicy Bypass -File C:\Projetos\ak-talent\backend\scripts\ver-versao-producao.ps1
```

Se a senha do banco for trocada na Neon, a integração da Vercel atualizou `DATABASE_URL` e `DATABASE_URL_UNPOOLED` sozinha no nosso caso (datas das variáveis mudaram junto); confirme com um `GET /jobs` depois do próximo deploy (200 = senha certa). Para migrações, copie a string direta **nova**.

### A6. Conferir
`https://ak-talent-api.vercel.app/health` → `{"status":"ok","service":"AK Talent API"}`.

---

## B) Site: projeto `ak-talents`

Variáveis em **Production** (as `VITE_*` são gravadas no build: depois de mudar, faça **redeploy**):

| Variável | Valor |
|---|---|
| `VITE_API_BASE_URL` | `https://ak-talent-api.vercel.app` (sem barra no final) |
| `VITE_APPINTELLI_WIDGET_URL` | `https://www.appintelli.com.br/widget.js` |
| `VITE_APPINTELLI_WIDGET_KEY` | chave do widget no painel do AppIntelli |
| `VITE_WHATSAPP_URL` | WhatsApp comercial do botão "Quero contratar": `https://wa.me/` + 55 + DDD + número, só dígitos (ex.: `https://wa.me/5541999999999`). Sem ela, o botão abre um e-mail para contato@aktalent.com.br |
| `VITE_COMPANY_PORTAL_ENABLED` | `false` (ou ausente): a empresa não usa o sistema (seção H) |
| `VITE_APPINTELLI_SCREENING_ENABLED` | `false` (ou ausente). Só mude para `true` depois da verificação da seção F |

Domínio: `aktalent.com.br` redireciona para `www.aktalent.com.br`. Ambos estão em `BACKEND_CORS_ORIGINS`.

Validar: `https://www.aktalent.com.br/vagas` deve mostrar vagas ou "Nenhuma vaga aberta agora" (nunca "Não conseguimos carregar as vagas agora").

Previews da Vercel não falam com a API de produção (CORS fechado de propósito). Para liberar no futuro: `BACKEND_CORS_ORIGIN_REGEX=^https://ak-talents-[a-z0-9]+-patriccecilios-projects\.vercel\.app$` no `ak-talent-api` (atenção: previews passariam a usar o banco de produção).

---

## C) Primeiro admin (no SEU terminal)

Atalho (recomendado): o script `backend/scripts/criar-admin.ps1` pede a connection string, limpa aspas, `-pooler` e `channel_binding`, mostra o destino, pede confirmação, roda o `create_admin` e apaga a variável no final:

```powershell
powershell -ExecutionPolicy Bypass -File C:\Projetos\ak-talent\backend\scripts\criar-admin.ps1
```

Ou, manualmente (entrada oculta, como na A5; nunca `Read-Host` comum):

```powershell
cd C:\Projetos\ak-talent\backend
$s = Read-Host "Cole a connection string DIRETA da Neon (fica oculta)" -AsSecureString
$b = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)
$env:DATABASE_URL = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b)
[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b); Remove-Variable s, b
.\.venv\Scripts\python.exe -m app.scripts.create_admin
Remove-Item Env:DATABASE_URL
```

**Onde a equipe entra:** admin em `https://www.aktalent.com.br/equipe`; recrutadores em `https://www.aktalent.com.br/recrutamento`. Nenhuma das duas aparece em menus ou no rodapé, e nenhuma é indexada (meta `noindex` + cabeçalho `X-Robots-Tag`). Quem usa a porta do outro entra na própria área, com um aviso. Candidatos entram por `/entrar` (o "Entrar" do topo); empresas não entram (seção H).

O script pede a connection string oculta e mostra só o banco de destino (sem a senha): confira que é a Neon antes de confirmar com `s`. Depois pede nome, e-mail e senha (oculta, mínimo 12, digitada duas vezes). Recrutadoras: pelo `/painel/recrutadoras` ("+ Nova recrutadora") ou `python -m app.scripts.create_recruiter`.

---

## D) Limitações conhecidas em serverless

- **Rate limiting**: os contadores ficam na memória de cada instância da função. Com várias instâncias ou após a função "dormir", o limite fica mais frouxo (vale por instância). Continua barrando abuso simples. **Troca futura**: Upstash Redis (pelo Vercel Marketplace) e `storage_uri` no `Limiter` em `backend/app/core/rate_limit.py`.
- **Conexões**: a API não mantém pool próprio na Vercel (`NullPool`); o pool é o PgBouncer da Neon (`DATABASE_URL`).
- **Primeiro acesso**: depois de um tempo sem uso, a primeira requisição pode demorar alguns segundos (cold start da função e do banco Neon, que "dorme" no plano Free).

---

## E) Teste manual de 15 minutos em produção

Use dados claramente de teste ("TESTE AK"). Celular para a parte pública e para o candidato; computador para empresa e AK.

1. **Admin** (computador): `/equipe` → `/painel/empresas` → **+ Nova empresa** "TESTE AK Mercado" (nome e WhatsApp) → em `/painel/vagas`, **+ Nova vaga** "TESTE Operador de Caixa" para ela, status **Publicada** (salário mínimo menor que o máximo). A vaga aparece em `/vagas` na hora.
2. Em `/painel/recrutadoras`, criar uma recrutadora de teste e, na vaga, **⋯ → Trocar recrutadora** para ela (a recrutadora só vê as vagas em que é a responsável).
3. **Candidato** (celular): `/register` → Candidato → aceitar política.
4. Ainda logado, em `/candidate`, achar a vaga e tocar **Candidatar-se**. (A candidatura precisa ser feita **logado**: pelo formulário público ela não aparece na conta, por segurança.)
5. Em `/candidate`, "Minhas candidaturas" mostra **Recebida**.
6. **Recrutadora**: entrar por `/recrutamento` (vai para `/painel`) → abrir a vaga → no candidato, **Mover para… → Em triagem** e depois **→ Entrevista AK** (com observação). O candidato passa a ver **Entrevista**.
7. **Mover para… → Enviado ao cliente** (parecer obrigatório, 2 linhas). Mandar o relatório ao cliente pelo WhatsApp (fora do sistema).
8. **Recrutadora**: quando o cliente responder, **Mover para… → Cliente aprovou**, escrevendo o que ele respondeu (obrigatório).
9. **Candidato**: vê **Na etapa final**.
10. **Recrutadora**: no detalhe, o histórico mostra "Resposta do cliente: aprovou. …". **Mover para… → Contratado**.
11. **Candidato**: vê **"Parabéns, você foi selecionado(a)!"**.
12. Público: `/vagas/vaga-que-nao-existe` → "Esta vaga não está mais disponível". `/privacidade` abre.
    Numa vaga aberta, **deslogado** (celular): **Candidatar-se** rola até o formulário com o cursor no "Nome completo". Enviar → vaga sem perguntas: "Candidatura enviada!" na hora; vaga com perguntas: as perguntas aparecem na página e, depois de "Concluir candidatura", a mesma confirmação. Nenhum chat abre sozinho. Em `/painel/vagas/<id>`, a candidatura aparece em **Nova** (sem perguntas: "Sem perguntas de triagem").
13. **Limpeza**: `/painel/empresas` → **⋯ → Desativar** a empresa de teste (a vaga some do site; nada é apagado). O candidato de teste: `/painel/candidatos` → **⋯ → Excluir dados (LGPD)** (não dá para desfazer).

Se algo falhar: anote o passo e o horário, e veja **Vercel → ak-talent-api → Logs**.

---

## F) Chat de triagem do AppIntelli (opcional, desligado)

> **Perguntas de triagem desligadas (desde a versão de novembro de 2026).** Enquanto `SCREENING_QUESTIONS_ENABLED` (projeto `ak-talent-api`) não existir ou não for `true`: o painel não mostra a aba "Perguntas de triagem" da vaga nem as respostas na candidatura, o formulário da vaga não faz perguntas (a candidatura vai direto para "Nova") e a API trata toda vaga como "sem perguntas". As tabelas e os dados continuam no banco. Para religar: cadastre `SCREENING_QUESTIONS_ENABLED=true` em Production, faça o redeploy da API e confira `GET /public/features` → `"screening": true` (o site guarda essa resposta por até 60 s). O chat abaixo só faz sentido com as perguntas ligadas.

Hoje as perguntas da vaga são respondidas **na própria página**. Com `VITE_APPINTELLI_SCREENING_ENABLED=true`, a etapa de perguntas ganha o link "Prefere responder conversando? Abrir o chat". O chat nunca abre sozinho. Ele recebe só a referência da candidatura (sem nome, e-mail ou telefone) e precisa buscar as perguntas e devolver as respostas na nossa API:

- `GET https://ak-talent-api.vercel.app/integrations/appintelli/applications/{referencia}/screening`
- `POST https://ak-talent-api.vercel.app/integrations/appintelli/applications/{referencia}/screening/answers`
- ambos com o cabeçalho `Authorization: Bearer <APPINTELLI_INTEGRATION_SECRET>` (o mesmo valor na API e no painel do AppIntelli; sem ele, 401).

**Ligue a flag só depois de ver o AppIntelli chamando a nossa API.** Se o chat não fizer essas chamadas, o candidato conversa, mas nada chega à AK, e a candidatura fica com "Triagem não respondida".

1. Crie (ou use) uma vaga de teste **com** perguntas. Candidate-se pelo site, deslogado, com o DevTools aberto (aba **Network**). Na resposta do `POST /jobs/.../applications`, copie o `application_reference`. Não precisa responder as perguntas.
2. Confira o nosso lado (no SEU terminal; o segredo não fica no histórico):
   ```powershell
   $s = Read-Host "APPINTELLI_INTEGRATION_SECRET" -AsSecureString
   $b = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)
   $t = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b)
   [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b)
   curl.exe -s -H "Authorization: Bearer $t" https://ak-talent-api.vercel.app/integrations/appintelli/applications/REFERENCIA/screening
   Remove-Variable s, b, t
   ```
   Deve voltar JSON com a vaga e as perguntas. `401`: o segredo da API não é esse (ou não está configurado).
3. No painel do AppIntelli, teste a triagem com essa referência (ou peça ao suporte deles). Em seguida, olhe os logs:
   ```powershell
   vercel logs --project ak-talent-api --environment production --no-branch --since 30m
   ```
   O que precisa aparecer: `GET /integrations/appintelli/applications/<ref>/screening` **200** e, depois das respostas, `POST .../screening/answers` **200**. Em `/painel`, a candidatura mostra o resultado da triagem.
   - Nenhuma linha `/integrations/...`: o AppIntelli não está chamando a nossa API. **Não ligue a flag.**
   - `401`: segredo diferente dos dois lados. `404`: referência errada.
4. Só então: no projeto **ak-talents** (site), Production, `VITE_APPINTELLI_SCREENING_ENABLED=true` (não é segredo, pode ser tipo normal) e **redeploy**. Repita o teste pelo celular, agora tocando em "Abrir o chat", e confira os mesmos logs.
5. Para desligar: volte para `false` (ou apague a variável) e faça redeploy. As perguntas na página continuam funcionando com a flag ligada ou desligada.

---

## G) Login com Google (candidatos e empresas)

Fluxo de **ID token por redirect** (Google Identity Services, `ux_mode: 'redirect'`, em todos os navegadores — o popup travava numa aba branca no celular):

1. O botão leva a pessoa ao Google, que volta com um POST para `https://www.aktalent.com.br/auth/google/retorno/{candidato|empresa}` (com o cookie `g_csrf_token`, gravado no domínio do site).
2. O `frontend/vercel.json` repassa para `https://ak-talent-api.vercel.app/auth/google/redirect/{porta}`.
3. A API confere o CSRF (cookie = campo do formulário), a assinatura, a audience (= nosso Client ID), o emissor, a validade e o e-mail verificado.
4. A API responde 303 para `/entrar/google?codigo=…` (código de uso único, 60 s; só o hash fica no banco, tabela `login_codes`) ou `?consentimento=…` (conta nova, 15 min; a conta só é criada depois do aceite). Erros voltam para `/entrar/{porta}?erro=…`.

O JWT nunca vai na URL. **Não existe segredo de cliente** nesse fluxo — só o Client ID, que é público.

- Aparece em `/entrar/candidato`, `/entrar/empresa` e `/register`. **Nunca em `/equipe`**: a equipe entra só com e-mail e senha.
- Conta nova: o papel vem da porta (candidato ou empresa) e a pessoa aceita a Política antes de criar a conta.
- Conta existente com o mesmo e-mail: passa a entrar com o Google; a **senha antiga deixa de funcionar** e as sessões antigas caem. Contas da equipe nunca são vinculadas ("Use o acesso da equipe em /equipe.").
- No login com Google, candidaturas feitas pelo formulário público com o mesmo e-mail passam para a conta.

### G1. Google Cloud Console (uma vez)

1. https://console.cloud.google.com → seletor de projetos (topo) → **Novo projeto** → nome `AK Talent` → Criar. Confira que ele ficou selecionado.
2. **APIs e serviços → Tela de permissão OAuth** (pode aparecer como "Google Auth Platform → Branding"):
   - Tipo de usuário: **Externo**.
   - Nome do app: `AK Talent`; e-mail de suporte: o seu.
   - Logo: `ak-talent-logo-google-120.png` (120×120; gerada do ícone oficial). Opcional — com logo, o Google pode pedir verificação da marca, o que só muda a exibição da logo.
   - Página inicial: `https://www.aktalent.com.br`; Política de privacidade: `https://www.aktalent.com.br/privacidade`.
   - Domínios autorizados: `aktalent.com.br`.
   - Escopos ("Acesso a dados"): **só** `openid`, `.../auth/userinfo.email` e `.../auth/userinfo.profile` (não exigem verificação do Google).
   - Público-alvo: **Publicar aplicativo** (status "Em produção"). Em "Teste", só os e-mails de teste conseguem entrar.
3. **APIs e serviços → Credenciais → Criar credenciais → ID do cliente OAuth** (ou "Clientes → Criar cliente"):
   - Tipo: **Aplicativo da Web**; nome: `AK Talent site`.
   - **Origens JavaScript autorizadas**: `https://www.aktalent.com.br`, `https://aktalent.com.br` e `http://localhost:5173`.
   - **URIs de redirecionamento autorizados** (exatamente estas quatro):
     - `https://www.aktalent.com.br/auth/google/retorno/candidato`
     - `https://www.aktalent.com.br/auth/google/retorno/empresa`
     - `http://localhost:5173/auth/google/retorno/candidato`
     - `http://localhost:5173/auth/google/retorno/empresa`
   - Criar → copie o **ID do cliente** (`....apps.googleusercontent.com`). O "segredo do cliente" **não é usado**: não copie para lugar nenhum.

### G2. Variáveis (Production) e redeploy

O Client ID é público (vai no navegador): **não** marque como Sensitive.

| Projeto | Variável | Valor |
|---|---|---|
| `ak-talent-api` | `GOOGLE_CLIENT_ID` | o ID do cliente |
| `ak-talents` | `VITE_GOOGLE_CLIENT_ID` | o mesmo ID do cliente |

Depois de criar, **redeploy** dos dois (a `VITE_*` entra no build do site). Sem a variável, o botão some do site e `POST /auth/google` responde 503 — é assim que se desliga o recurso.

### G3. Banco

As migrações `0012_google_sign_in` (só aditiva: `email_verified_at`, `google_sub`, `sessions_valid_after`; senha passa a aceitar vazio) e `0013_login_codes` (tabela nova dos códigos de uso único do redirect) precisam estar aplicadas **antes** do deploy da API: `backend/scripts/migrar-producao.ps1` (seção A5).

A API redireciona para `FRONTEND_URL` (padrão `https://www.aktalent.com.br`); só mude essa variável se o domínio do site mudar.

### G4. Conferir

- `/entrar/candidato` e o cadastro mostram "Continuar com o Google", inclusive no celular; `/equipe` e `/recrutamento` não.
- Depois do Google, a barra de endereço passa por `/entrar/google` sem ficar com o código (a URL é limpa na hora).
- Conta Google nova pela porta de candidato → pede o aceite → cai em `/candidate`. A porta de empresa está fechada (seção H): o Google pela empresa volta para `/entrar` com o aviso.
- E-mail que já tinha conta com senha → entra pelo Google; a senha antiga passa a responder "Esta conta usa o login com Google. Toque em Entrar com Google."

---

## H) Empresa fora do sistema (a AK opera tudo)

A empresa cliente não usa mais a plataforma. A AK cadastra a empresa, abre e opera as vagas e envia o resultado pelo WhatsApp. O portal antigo da empresa continua no código, desligado por flag. Nenhum dado foi apagado.

- **Flags:** `COMPANY_PORTAL_ENABLED` (API) e `VITE_COMPANY_PORTAL_ENABLED` (site). Padrão: desligadas, sem precisar criar variável. Desligadas, não há cadastro nem login de empresa (senha ou Google), sessões de empresa já abertas são recusadas e `/entrar/empresa` e `/company` levam a `/entrar` com o aviso. Para religar o portal, crie as duas como `true` e faça redeploy dos dois projetos.
- **"Quero contratar"** (em `/entrar` e no cadastro): abre `VITE_WHATSAPP_URL` com uma mensagem pronta; sem a variável, abre um e-mail.
- **Banco:** a migração `0014_internal_companies` precisa estar aplicada **antes** do deploy da API (`backend/scripts/migrar-producao.ps1`, seção A5). Ela deixa `companies.user_id` opcional, cria `cnpj`, `contact_email`, `notes` e `is_active` (copiado da conta de cada empresa) e converte as vagas `pending` → `draft` (Rascunho) e `hidden` → `closed` (Encerrada).
- **Admin (`/painel`):** empresas (nova, editar, desativar) e vagas (nova, editar, Publicar, Encerrar) com recrutadora e status. A vaga criada pela AK não passa por aprovação.
- **Pipeline:** Nova → Em triagem → Entrevista AK → Enviado ao cliente (parecer obrigatório) → Aprovado pelo cliente → Contratado; saídas Reprovado e Desistiu. A resposta do cliente é registrada pela recrutadora, com observação obrigatória, no histórico. As candidaturas existentes mantêm as etapas e o histórico.

### H0. Painel novo (/painel), migração 0015

O painel da equipe (admin e recrutadoras) fica em `/painel`; os endereços antigos `/admin` e `/recrutador/...` abrem a mesma página no painel. A recrutadora só vê as vagas em que é a responsável (e as candidaturas e candidatos delas); vaga sem responsável é do admin. A migração `0015_panel_data` precisa estar aplicada **antes** do deploy da API que traz `/panel/*` (`backend/scripts/migrar-producao.ps1`, seção A5). Ela só acrescenta: tipo das anotações (os pareceres e as respostas do cliente já registrados viram anotações "Parecer" e "Retorno do cliente"), datas de publicação e encerramento das vagas, origem e autorização do candidato cadastrado à mão, marca de dados excluídos e a tabela `data_deletion_log` (quem excluiu dados de candidato e quando, sem os dados).

### H1. Conferir

- `/entrar`: "Sou candidato" e "Quero contratar"; `/entrar/empresa` volta para `/entrar` com o aviso.
- Login de uma conta antiga de empresa: aviso "O acesso de empresas foi encerrado…" e nenhuma sessão.
- `/painel` sem login: "Sou da administração" (`/equipe`) e "Sou recrutadora" (`/recrutamento`); os dois levam ao painel.
- `/admin` e `/recrutador` → `/painel`; `/recrutador/vagas/<id>` → `/painel/vagas/<id>`.
- `/painel/empresas`: criar uma empresa de teste e uma vaga **Publicada** → ela aparece em `/vagas`. Depois, **Desativar** a empresa (a vaga some do site).

---

## I) Recuperar senha (e-mails pelo Resend), migração 0016

"Esqueci minha senha" em `/entrar/candidato`, `/recrutamento` e `/equipe` → e-mail com link de uso único, válido por 30 minutos → `/redefinir-senha`. A resposta é sempre a mesma, exista ou não a conta (até 5 pedidos por hora por IP e 3 e-mails por hora por conta). Ao salvar, todas as sessões abertas são encerradas e chega um aviso "Sua senha foi alterada". Conta que só entra com o Google recebe a orientação de usar o botão do Google, sem link.

### I1. Resend (uma vez)

1. Crie a conta em resend.com e, em **Domains → Add Domain**, adicione `aktalent.com.br` com a região **São Paulo (sa-east-1)**.
2. No domínio, desligue **Click tracking** e **Open tracking** (o link do e-mail não pode ser reescrito).
3. O Resend mostra os registros DNS (DKIM em `resend._domainkey`, MX e SPF no subdomínio `send`). Cadastre-os na Vercel (I2) e clique em **Verify**.
4. Em **API Keys → Create API Key**: permissão **Sending access**, só para `aktalent.com.br`. Não cole a chave em lugar nenhum além da Vercel (I3).

### I2. DNS na Vercel (Domains → aktalent.com.br)

Copie do Resend o nome, o tipo e o valor de cada registro (os valores são da sua conta). Todos ficam em `resend._domainkey` ou em `send`: o MX e o SPF da raiz (ImprovMX) **não mudam**; não edite nem apague os registros `mx1`/`mx2.improvmx.com` e `v=spf1 include:spf.improvmx.com ~all`. Opcional e recomendado: TXT `_dmarc` com `v=DMARC1; p=none;`.

### I3. Variáveis (projeto ak-talent-api, Production)

- `RESEND_API_KEY`: a chave do I1 (sensível; o padrão da Vercel).
- `EMAIL_FROM`: `AK Talent <nao-responda@aktalent.com.br>` (pública, `--no-sensitive`).
- `EMAIL_REPLY_TO`: o e-mail de contato da AK que recebe as respostas (pública, `--no-sensitive`).

Sem `RESEND_API_KEY` a função fica **desligada**: o site esconde o link "Esqueci minha senha" (pergunta à API em `GET /public/features`), a página `/esqueci-senha` aberta pelo endereço avisa que a recuperação ainda não está disponível, e `POST /auth/password/forgot` responde 503 com essa mensagem (igual para qualquer e-mail). Nada quebra; dá para publicar o código antes de configurar o Resend.

### I4. Banco e deploy

A migração `0016_password_reset` (só cria a tabela `password_reset_tokens`) precisa estar aplicada **antes** do deploy da API que traz `/auth/password/*` (`backend/scripts/migrar-producao.ps1`, seção A5).

### I5. Conferir

- `/entrar/candidato` → **Esqueci minha senha** → e-mail de uma conta de teste → chega "Crie uma nova senha · AK Talent" de `nao-responda@aktalent.com.br`; responder vai para o e-mail de contato.
- O link abre `/redefinir-senha` (o `#token` some da barra); nova senha → volta ao login com "Senha alterada"; o mesmo link não funciona de novo; sessões abertas em outro aparelho caem.
- E-mail sem conta: mesma mensagem, nenhum e-mail.
- Se o e-mail não chegar: Resend → **Emails/Logs** e Vercel → ak-talent-api → **Logs**.

---

## J) Currículo em arquivo (Cloudflare R2)

Os currículos enviados (PDF, DOC, DOCX, JPG, PNG; até 5 MB) ficam num bucket **privado** do Cloudflare R2. Não existe link público: a API gera, na hora, um link temporário (5 minutos) só para o próprio candidato, o admin ou a recrutadora responsável por uma vaga em que ele se candidatou. Como a Vercel aceita no máximo 4,5 MB por requisição, o navegador envia o arquivo **direto para o R2** por um link de envio assinado; a API depois confere o tipo real do arquivo e o aprova (ou apaga). Os envios ficam primeiro em `pending/` e só os aprovados vão para a pasta definitiva.

Plano gratuito do R2: 10 GB armazenados, 1 milhão de gravações e 10 milhões de leituras por mês, sem custo de saída. Confira os valores atuais na página de preços da Cloudflare.

### J1. Conta e R2 (uma vez)

1. Crie a conta em **dash.cloudflare.com** (use o e-mail da AK, com verificação em duas etapas ligada).
2. No menu, **R2 Object Storage** → **Purchase R2 Plan / Enable R2**. A Cloudflare pede um cartão mesmo para o plano gratuito; nada é cobrado dentro dos limites acima.
3. Anote o **Account ID** (aparece na página do R2, à direita). Ele forma o endpoint: `https://<ACCOUNT_ID>.r2.cloudflarestorage.com`. Não é segredo, mas também não precisa ir para o repositório.

### J2. Buckets

Crie dois buckets em **R2 → Create bucket**:

| Bucket | Uso |
|---|---|
| `aktalent-curriculos` | produção |
| `aktalent-curriculos-dev` | testes no seu computador (nunca use o de produção localmente) |

Em cada um: **Location: Automatic**, **Default storage class: Standard**. Depois, em **Settings** do bucket:

- **Public access → R2.dev subdomain**: deixe **Disabled** (é o padrão; não ative).
- **Custom Domains**: não conecte nenhum domínio.

Com isso o bucket só é acessível com chave ou link assinado.

### J3. Tokens de acesso (um por bucket)

**R2 → Manage R2 API Tokens** (ou **API → Manage API tokens**) → **Create API token**, uma vez para cada bucket:

- **Token name**: `ak-talent-api-producao` (e `ak-talent-api-dev`).
- **Permissions**: **Object Read & Write** (não use "Admin").
- **Specify bucket(s)**: **Apply to specific buckets only** → só `aktalent-curriculos` (e, no outro token, só `aktalent-curriculos-dev`).
- **TTL**: Forever (ou uma data, se quiser trocar periodicamente).

A Cloudflare mostra **uma vez só** o **Access Key ID** e o **Secret Access Key**. O de produção vai direto para a Vercel (J6); não cole em chat, arquivo ou print. O de dev vai só no `backend/.env` local (que não vai para o Git). Se vazar: apague o token na Cloudflare, crie outro, troque na Vercel e faça redeploy.

### J4. CORS (o navegador envia direto para o bucket)

Bucket → **Settings → CORS Policy → Add CORS policy / Edit**, cole o JSON:

`aktalent-curriculos`:

```json
[
  {
    "AllowedOrigins": ["https://www.aktalent.com.br", "https://aktalent.com.br"],
    "AllowedMethods": ["PUT"],
    "AllowedHeaders": ["content-type"],
    "MaxAgeSeconds": 3600
  }
]
```

`aktalent-curriculos-dev`: o mesmo, com `"AllowedOrigins": ["http://localhost:5173", "http://127.0.0.1:5173"]`.

Só `PUT` é liberado: abrir o currículo é um link normal (não passa por CORS).

### J5. Regra para limpar `pending/`

Bucket → **Settings → Object lifecycle rules → Add rule** (nos dois buckets):

- **Rule name**: `apagar-pending`.
- **Apply to**: prefixo `pending/` (com a barra).
- **Delete uploaded objects**: depois de **1 day**.
- **Abort incomplete multipart uploads**: depois de **1 day** (se a opção aparecer na mesma regra).

Assim, um envio que não foi confirmado (o candidato fechou a página, o arquivo foi recusado e a remoção falhou) some sozinho em um dia. **Não** crie regra de expiração para o resto do bucket: os currículos aprovados só saem quando o candidato remove ou troca, ou na exclusão LGPD.

### J6. Variáveis (projeto ak-talent-api, Production)

| Variável | Valor | Tipo |
|---|---|---|
| `STORAGE_ENDPOINT_URL` | `https://<ACCOUNT_ID>.r2.cloudflarestorage.com` | pública (`--no-sensitive`) |
| `STORAGE_BUCKET` | `aktalent-curriculos` | pública |
| `STORAGE_REGION` | `auto` | pública |
| `STORAGE_ACCESS_KEY_ID` | do token de produção (J3) | **Sensitive** (painel ou `--value`, nunca por pipe; seção A4) |
| `STORAGE_SECRET_ACCESS_KEY` | do token de produção (J3) | **Sensitive** |
| `RESUME_UPLOADS_PER_HOUR` | opcional (padrão 10 por candidato) | pública |

Sem as chaves, o envio de arquivo fica desligado: a API responde que não está disponível e o site esconde o botão (o campo de link do currículo continua funcionando). Confira com `vercel env ls production --cwd backend` e faça um redeploy.

No computador, as mesmas variáveis vão no `backend/.env` com o bucket e o token **dev**.

### J7. Banco e deploy (nesta ordem)

1. **Migrações:** a `0016_password_reset` (recuperação de senha) e a `0017_resume_files` precisam estar aplicadas **antes** do deploy da API que traz `/candidates/me/resume/*` (`backend/scripts/migrar-producao.ps1`, seção A5; o `upgrade head` aplica as duas). Confira antes e depois com `backend/scripts/ver-versao-producao.ps1`. A 0017 só acrescenta: em `candidates`, `resume_file_key`, `resume_file_name`, `resume_file_type`, `resume_file_size` e `resume_file_uploaded_at` (todas opcionais), e a tabela `resume_uploads` (cada envio; também conta o limite por hora). O `resume_url` (link do currículo) não muda.
2. **Variáveis** (J6) e **redeploy** do `ak-talent-api`. A API passa a precisar de `boto3` e `pillow` (já no `requirements.txt`).
3. A **Política de Privacidade** já cita a Cloudflare (seção 5, "Currículo em arquivo": onde fica, transferência internacional, quem acessa, prazo e exclusão; versão 2026-11-14, e 2026-11-29 com o currículo anexado pela equipe). Quem aceitar a partir do deploy fica registrado com essa versão.

### J8. Conferir

- `GET /candidates/me` (logado como candidato de teste) traz `"resume_upload_enabled": true`.
- Enviar um PDF pelo site → aparece no perfil; **R2 → aktalent-curriculos → Objects** mostra o arquivo em `resumes/<id do candidato>/` e nada sobra em `pending/`.
- "Ver currículo" baixa o arquivo; o mesmo link, depois de 5 minutos, responde erro (expirado).
- Abrir o endereço do objeto sem assinatura (`https://<ACCOUNT_ID>.r2.cloudflarestorage.com/aktalent-curriculos/...`) é recusado.
- Um `.txt` renomeado para `.pdf` é recusado com "Não reconhecemos este arquivo..." e não fica no bucket.

### J9. Limites e exclusão

- Até 5 MB por arquivo; 10 envios por hora por candidato (`RESUME_UPLOADS_PER_HOUR`) e 20 por hora por IP.
- Fotos (JPG/PNG) são regravadas sem EXIF (câmera, data, localização GPS), na posição certa.
- Trocar o arquivo apaga o anterior. Remover apaga o arquivo e mantém o link do currículo.
- **No site:** em "Meu perfil" (anexar, abrir, trocar, remover; o link do currículo continua como opção); em "Candidatar-se" na área do candidato (o arquivo do perfil vai junto, dá para anexar ou trocar ali); e no formulário público da vaga (campo opcional). Sem as variáveis STORAGE_* nenhum desses campos aparece.
- **Formulário público:** o arquivo é enviado depois da candidatura, com o mesmo token da triagem, em até 1 hora. Vale um arquivo por ficha: se a ficha já tem currículo, ele não é trocado (o formulário público nunca sobrescreve dados) e a pessoa vê que o currículo que já temos vale para a vaga. Ficha ligada a uma conta nunca recebe arquivo por esse caminho. Se o anexo falhar, a candidatura continua valendo e a pessoa é avisada.
- **No painel:** botão "Ver currículo" na página da candidatura e no perfil do candidato (aparece só quando há arquivo). Cada clique pede à API um link novo de 5 minutos (`GET /panel/applications/{id}/resume/link` ou `/panel/candidates/{id}/resume/link`), com a mesma regra da página: o admin abre todos; a recrutadora, só de quem se candidatou a uma vaga em que ela é a responsável (candidatura oculta pelo admin tira o acesso pelo perfil). Cada abertura fica no log da API (ids do candidato e de quem abriu, sem dados pessoais).
- A exclusão LGPD (`/painel`, candidato → Excluir dados) apaga **todos** os arquivos do candidato no bucket (`resumes/<id>/` e `pending/<id>/`) e os registros de envio. Se o bucket não responder, a exclusão para com erro e **nada** é excluído; tente de novo.

### J10. Currículo anexado pela equipe e aberto na tela (migração 0018)

**Ordem obrigatória:** rode a `0018_resume_uploaded_by` **antes** do deploy da API que traz este recurso (`backend/scripts/migrar-producao.ps1`; confira com `ver-versao-producao.ps1` → `0018_resume_uploaded_by`). A API nova lê as colunas novas em toda ficha de candidato: sem a migração, o painel e a área do candidato dão erro. A API antiga continua funcionando com o banco já migrado, então migrar primeiro é seguro.

- **A 0018 só acrescenta** (com volta): `candidates.resume_uploaded_by_user_id` (quem da equipe anexou o arquivo atual; vazio quando foi o próprio candidato) e `resume_uploads.uploaded_by_user_id` (o mesmo para cada envio). As duas apontam para `users` e ficam vazias se o usuário for apagado. Arquivos que já existem contam como enviados pelo candidato.
- **Quem pode anexar, trocar e remover no painel:** as mesmas pessoas que abrem o currículo (o admin, e a recrutadora responsável por uma vaga em que o candidato se candidatou), pelo perfil do candidato (`/panel/candidates/{id}/resume/...`) ou pela candidatura (`/panel/applications/{id}/resume/...`). Mesmas regras do candidato: tipo real, 5 MB, fotos sem EXIF. O painel mostra "Anexado pela equipe · nome · data"; o candidato vê só "Anexado pela equipe AK Talent". Quando o próprio candidato envia um arquivo novo, a marca da equipe sai.
- **Limites:** 40 arquivos por hora por pessoa da equipe (`STAFF_RESUME_UPLOADS_PER_HOUR`) e 120 pedidos por hora por IP. Os envios da equipe não gastam o limite do candidato.
- **Ver na tela:** `GET .../resume/link?view=inline` devolve um link de 5 minutos que **mostra** PDF, JPG e PNG (Content-Disposition `inline`, com o tipo detectado nos bytes do arquivo). DOC/DOCX sempre baixam. O link do próprio candidato continua baixando. Os links do painel têm limite de 300 por hora por IP (cada candidatura aberta pede um).
- **Log da API:** cada anexo, remoção e abertura registra os ids do candidato e de quem fez (sem dados pessoais).
- **Painel (etapa 3):** no perfil do candidato e na candidatura, o cartão "Currículo" mostra o PDF no visualizador do próprio navegador (computador) ou um cartão com "Abrir em tela cheia" (celular), a foto direto na página e, para Word, o nome e "Baixar". Nada de visualizador de terceiros. Trocar um arquivo enviado pelo candidato pede confirmação.
- **CSP do site** (`frontend/vercel.json`, todas as páginas): só restringe quadros e imagens; scripts, estilos e chamadas à API não mudam.
  - `frame-src`: o próprio site, `accounts.google.com` (botão "Continuar com o Google"), `www.appintelli.com.br` (chat), `*.r2.cloudflarestorage.com` (PDF do currículo) e `vercel.live` (barra da Vercel nos deploys de preview).
  - `img-src`: o próprio site, `data:`, `blob:`, `www.appintelli.com.br`, `*.r2.cloudflarestorage.com` (foto do currículo), `vercel.live` e `vercel.com`.
  - Se um serviço novo precisar abrir em quadro ou mostrar imagem de outro endereço, inclua o endereço aqui (o navegador bloqueia e mostra o aviso no console).
- **Política de Privacidade:** versão 2026-11-29, com o parágrafo "Currículo anexado pela equipe" na seção 5.

### J11. Parecer estruturado após a entrevista (migração 0019)

**Ordem obrigatória:** rode a `0019_application_opinions` **antes** do deploy da API (`backend/scripts/migrar-producao.ps1`; confira com `ver-versao-producao.ps1` → `0019_application_opinions`). A API nova lê a tabela nova em toda candidatura aberta no painel; a API antiga ignora a tabela, então migrar primeiro é seguro.

- **A 0019 só acrescenta** (com volta): a tabela `application_opinions`, uma linha por versão do parecer (pontos fortes, pontos de atenção, disponibilidade, pretensão salarial, recomendação, comentário, autor e data). A última versão é a atual.
- **Pareceres antigos:** o texto livre de `applications.finalist_summary` vira a versão 1, só com o comentário e sem recomendação; autor e data vêm da última mudança para "Enviado ao cliente". O `finalist_summary` continua e passa a guardar o parecer atual em texto (lido pelo portal antigo da empresa).
- **Regra:** "Enviado ao cliente" só aceita a mudança com parecer completo (recomendação e pontos fortes). Um parecer antigo precisa ser completado antes de reenviar. "Não recomendo" pode ir ao cliente com confirmação. Pontos de atenção são obrigatórios em "Recomendo com ressalvas" e "Não recomendo".
- **Edição:** a partir de "Entrevista AK" (ou em qualquer etapa, se já existe um parecer). Cada edição cria uma versão; as anteriores ficam em "Versões anteriores". Quem abriu o formulário antes de outra pessoa salvar recebe um aviso, em vez de sobrescrever.
- **Exclusão de dados (LGPD):** anonimizar o candidato apaga os pareceres.

### J12. Resumo para o cliente com IA (migração 0020)

**Ordem obrigatória:** rode a `0020_ai_summaries` **antes** do deploy da API (`backend/scripts/migrar-producao.ps1`; confira com `ver-versao-producao.ps1` → `0020_ai_summaries`). A API nova lê a tabela em toda candidatura aberta no painel; a API antiga a ignora.

- **Variáveis (projeto `ak-talent-api`, Production):** `OPENAI_API_KEY` (obrigatória para o botão funcionar; marque como Sensitive) e `OPENAI_MODEL` (opcional, padrão `gpt-5.5`). Sem a chave, o cartão mostra "indisponível" e nada é enviado. Opcionais: `AI_SUMMARIES_PER_HOUR` (30 por pessoa da equipe) e `AI_SUMMARIES_PER_APPLICATION_PER_DAY` (10). Defina também um limite de gasto mensal no painel da OpenAI.
- **A 0020 só acrescenta** (com volta): a tabela `application_ai_summaries`, uma linha por versão (texto, rascunho ou aprovado, o que a IA recebeu, modelo e tokens, quem gerou, editou e aprovou, e quando).
- **O que vai para a OpenAI:** cargo, descrição e requisitos da vaga; o parecer; cargo desejado, experiência e habilidades do perfil; e o texto do currículo (PDF com texto ou DOCX) sem e-mail, telefone, CPF/CNPJ, CEP, endereço, links, @perfis, datas de nascimento, estado civil, filhos e outros dados pessoais, com o nome trocado por `[NOME]`. Fotos, PDFs escaneados e .doc antigos **não são enviados** (o painel avisa). O log da API registra só ids e tokens, nunca o texto.
- **Fluxo:** "Gerar resumo com IA" (precisa de parecer completo) → rascunho → "Editar texto" → "Aprovar para envio" (registra quem e quando). Uma versão aprovada não muda: editá-la cria um rascunho novo, e o cliente continua vendo a aprovada até a nova ser aprovada. Se o parecer mudar depois da aprovação, o painel avisa.
- **Política de Privacidade:** versão `2026-11-29.2`, com "Inteligência artificial como apoio" na seção 3 e o item da OpenAI atualizado na seção 4.

### J13. Link de apresentação para o cliente (migração 0021)

**Ordem obrigatória:** rode a `0021_client_links` **antes** do deploy da API (`backend/scripts/migrar-producao.ps1`; confira com `ver-versao-producao.ps1` → `0021_client_links`). A API nova lê as colunas novas de `applications` em toda candidatura; a API antiga as ignora.

- **A 0021 só acrescenta** (com volta): `client_share_links` (um por link: hash SHA-256 do token, validade, desativação, acessos), `client_link_events` (acessos, aberturas de currículo, decisões e tentativas inválidas, com hash do IP com chave, nunca o IP), `panel_notifications` (avisos do painel), em `applications` as colunas `client_resume_*` (o currículo que o cliente vê) e em `resume_uploads` a coluna `application_id` (envio da versão sem contatos). A etapa nova "Cliente recusou" (`client_rejected`) não precisa de migração.
- **Variáveis opcionais (ak-talent-api):** `CLIENT_LINK_DEFAULT_DAYS` (15) e `CLIENT_LINK_FAILED_PER_HOUR` (20 tentativas inválidas por visitante por hora). O endereço do link usa `FRONTEND_URL`.
- **Segurança:** token de 256 bits, guardado só como hash (o endereço completo aparece uma vez, ao gerar); gerar outro desativa o anterior; "Desativar" a qualquer momento; respostas `no-store`, `X-Robots-Tag: noindex` e `Referrer-Policy: no-referrer` (API e página `/apresentacao/*` no `vercel.json`); a página não entra nas estatísticas da Vercel; limite por IP (60/min) e de tentativas inválidas contadas no banco.
- **O que o cliente vê:** nome, resumo aprovado (etapa 2), parecer completo (etapa 1) e o currículo escolhido pela equipe: o arquivo do candidato depois de "Conferi: não tem telefone, e-mail nem endereço" (antes, o mesmo detector da etapa 2 procura telefone, e-mail, CPF e endereço no PDF/DOCX com texto e bloqueia o "Conferi" se achar; foto, PDF escaneado e .doc mostram "confira com atenção") (a conferência vale só para aquele arquivo) ou uma versão sem contatos anexada no painel (arquivo próprio, em `resumes/<candidato>/client-…`, apagado junto na exclusão LGPD). Nunca telefone, e-mail, endereço ou cidade.
- **Decisão:** Aprovar (motivo opcional) ou Reprovar (motivo obrigatório; "Outro motivo" pede texto). Move para "Cliente aprovou" ou "Cliente recusou", entra no histórico como "Cliente, pelo link de apresentação", vira nota "Retorno do cliente" e aviso no sino do painel. É final no link; a equipe muda no painel.
- **Etapas:** "Aprovado pelo cliente" passou a se chamar "Cliente aprovou". "Cliente recusou" é uma etapa de saída (como "Reprovado"); para o candidato aparece "Processo encerrado". De "Enviado ao cliente", "Reprovado" agora é decisão da AK (sem observação obrigatória).
- **Política de Privacidade:** versão `2026-11-30`: seção 4 (Empresas clientes, WhatsApp) e seção 5 (quem acessa o currículo) descrevem o link.

### J14. Filtros em /vagas e Google Vagas (migração 0022)

**Ordem obrigatória:** rode a `0022_job_filters` **antes** do deploy da API (`backend/scripts/migrar-producao.ps1`; confira com `ver-versao-producao.ps1` → `0022_job_filters`). A API nova lê as colunas novas em toda vaga; a API antiga as ignora.

- **A 0022 só acrescenta** (com volta), tudo opcional: em `jobs`, `city`, `state` (UF), `area`, `level`, `workload` (jornada), `pcd` (falso nas vagas existentes) e `valid_through` (inscrições até). Cidade e UF são preenchidas a partir do "local" quando ele está como "Cidade - UF", "Cidade/UF" ou "Cidade, UF"; o resto fica vazio. "Jovem aprendiz" entra como tipo de contrato sem migração.
- **Cadastro da vaga (painel):** Cidade + UF (o "local" mostrado passa a ser "Cidade - UF"), Área, Nível, Jornada, "Vaga para PCD" e "Inscrições até". Depois da data de inscrições, a vaga sai do site sozinha (lista, página e sitemap).
- **/vagas:** palavra-chave (sem diferenciar acento) e filtros de estado, cidade, modelo, contrato, área, nível, jornada, faixa salarial, data de publicação e PCD, com contagem. Só aparecem filtros e opções que mudam o resultado. Tudo fica na URL (link compartilhável). No celular, painel "Filtrar". Filtra no navegador (poucas dezenas de vagas); passar para o servidor se passar de ~300.
- **Google Vagas:** a página da vaga publica `JobPosting` (JSON-LD) montado com o que a página mostra. `hiringOrganization` segue a regra do Google para agências: o nome da empresa quando a vaga mostra a empresa ao candidato; senão `"confidential"`. Vaga sem cidade e não remota fica sem marcação (o Google exige local). Remota: `TELECOMMUTE` + Brasil, com a frase "Trabalho 100% remoto, para quem mora no Brasil." visível na página. Salário em BRL por mês.
- **Sitemap e robots:** `/sitemap.xml` (função `frontend/api/sitemap.ts`, cache de 10 min) com as páginas públicas e cada vaga publicada; `public/robots.txt` aponta para ele e bloqueia `/painel`. Depois do deploy: enviar o sitemap no Google Search Console e testar uma vaga no Teste de pesquisa aprimorada (Rich Results Test).

### J15. Currículo "versão AK Talent" por IA e resumo sem currículo (migração 0023)

**Ordem obrigatória:** rode a `0023_ai_resumes` **antes** do deploy da API (`backend/scripts/migrar-producao.ps1`; confira com `ver-versao-producao.ps1` → `0023_ai_resumes`). A API nova lê a tabela em toda candidatura aberta no painel; a API antiga a ignora.

- **A 0023 só acrescenta** (com volta): a tabela `application_ai_resumes`, uma linha por versão (conteúdo em JSON, rascunho/aprovado, origem texto ou imagem, se a imagem completa foi enviada, páginas, modelo e tokens, quem gerou, editou e aprovou, e a chave do PDF aprovado). O modo novo do currículo do cliente (`ak`) não precisa de migração.
- **Dependência nova da API:** `reportlab` (BSD), para o PDF. Fontes da marca embutidas (Plus Jakarta Sans e Inter, estáticas, só latim, licença OFL ao lado) e logo em `backend/app/assets/`. Depois do deploy, gerar uma prévia no painel confirma que a Vercel levou os arquivos.
- **Geração:** PDF/DOCX com texto → a IA recebe o mesmo texto limpo do resumo (sem contatos, documentos e dados pessoais; nome trocado). Foto ou PDF escaneado → só com "Ler a imagem com IA" e a confirmação do aviso; a imagem completa vai para a OpenAI e o envio fica registrado na linha (`image_sent`) e no log da API (ids, nunca o conteúdo). O nome do candidato nunca vai para a IA: o PDF usa o do cadastro. Mesmos limites do resumo.
- **Revisão:** tela cheia com o original ao lado, editor por seção e prévia real do PDF (renderizada no servidor, sem IA). Mais de 2 páginas: aviso. Aprovar confere o texto com o detector de contatos (bloqueia e diz o que achou), gera o PDF, guarda em `resumes/<candidato>/client-ak-…pdf` (apagado na exclusão LGPD) e o torna o currículo do link do cliente. Versão aprovada não muda; editar cria rascunho novo.
- **CSP:** `frame-src` ganhou `blob:` (prévia do PDF no painel).
- **Resumo com IA:** caixa "Usar o currículo no resumo" (marcada por padrão); desmarcada, o currículo não é baixado nem enviado.
- **Política de Privacidade:** versão `2026-11-30.2`, com "Currículo na versão AK Talent" na seção 3 (inclui o envio da imagem completa só quando a equipe escolhe, e o registro).

---

## Checklist antes de divulgar

- [ ] `/health` da API responde `ok` e a região da função é `gru1`; banco Neon em São Paulo.
- [ ] `JWT_SECRET_KEY` forte (a API não sobe sem ele).
- [ ] Migrações aplicadas (A5) e primeiro admin criado (C).
- [ ] Site com `VITE_API_BASE_URL` e AppIntelli em Production, redeploy feito; `/vagas` sem erro.
- [x] Política de Privacidade preenchida (razão social, CNPJ, e-mail de contato, prazos de retenção, login com Google e relatório enviado pela AK ao cliente, Resend, currículo em arquivo na Cloudflare e anexado pela equipe; versão 2026-11-29).
- [ ] `VITE_WHATSAPP_URL` com o WhatsApp comercial (botão "Quero contratar").
- [ ] Mensagem de boas-vindas do chat ajustada no painel do AppIntelli.
- [ ] `VITE_APPINTELLI_SCREENING_ENABLED` desligada, a não ser que a verificação F tenha mostrado as chamadas `/integrations/appintelli/...` com 200.
- [ ] Teste de 15 minutos (E) concluído.
