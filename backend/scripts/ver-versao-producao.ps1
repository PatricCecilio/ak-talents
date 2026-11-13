<#
.SYNOPSIS
  Mostra em que versão (migração do Alembic) está o banco da Neon de produção. Só leitura.

.DESCRIPTION
  - Pede a connection string da Neon OCULTA (Read-Host -AsSecureString): ela não aparece na tela,
    não fica no histórico e só vira texto na memória.
  - Limpa a string (aspas, "psql ", "-pooler", channel_binding), como nos outros scripts.
  - Mostra só o host e o banco de destino (nunca a senha) e pede confirmação.
  - Roda apenas SELECT version_num FROM alembic_version numa transação READ ONLY (o Postgres recusa
    qualquer escrita nela) e desfaz a transação no fim. Não altera nada no banco.
  - Compara com as migrações que existem no código desta pasta (alembic/versions).
  - Apaga a variável DATABASE_URL da sessão no final, mesmo se der erro.

  Uso (PowerShell, a partir de qualquer pasta):
    powershell -ExecutionPolicy Bypass -File C:\Projetos\ak-talent\backend\scripts\ver-versao-producao.ps1

  Este arquivo fica fora do deploy da Vercel (backend/.vercelignore: /scripts/).
#>

. (Join-Path $PSScriptRoot 'neon-common.ps1')

# Python enviado pela entrada padrão (sem aspas na linha de comando). Só ASCII: o Windows PowerShell 5.1
# converte a entrada para ASCII. Imprime só linhas "chave=valor"; o texto em português fica no PowerShell.
$script:ReadVersionPython = @'
import os
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool
from alembic.config import Config
from alembic.script import ScriptDirectory

url = os.environ['DATABASE_URL'].strip()
if url.startswith('postgres://'):
    url = 'postgresql://' + url[len('postgres://'):]

engine = create_engine(url, poolclass=NullPool)
with engine.connect() as conn:
    conn.execute(text('SET TRANSACTION READ ONLY'))
    exists = conn.execute(text("SELECT to_regclass('public.alembic_version') IS NOT NULL")).scalar()
    versions = [row[0] for row in conn.execute(text('SELECT version_num FROM alembic_version'))] if exists else []
    conn.rollback()
engine.dispose()

script = ScriptDirectory.from_config(Config('alembic.ini'))
known = [rev.revision for rev in script.walk_revisions()]
print('TABLE=' + ('yes' if exists else 'no'))
print('DB=' + ','.join(versions))
print('HEAD=' + ','.join(script.get_heads()))
print('KNOWN=' + ','.join(known))
'@

function Show-VersionReport {
    param([string[]]$Lines)

    $data = @{}
    foreach ($line in $Lines) {
        if ($line -match '^(TABLE|DB|HEAD|KNOWN)=(.*)$') { $data[$Matches[1]] = $Matches[2] }
    }
    if (-not $data.ContainsKey('DB')) {
        Write-Host 'Não consegui ler a versão (veja a mensagem de erro acima). Nada foi alterado.' -ForegroundColor Red
        return
    }

    $known = @($data['KNOWN'] -split ',' | Where-Object { $_ })
    Write-Host ''
    if ($data['TABLE'] -ne 'yes') {
        Write-Host 'O banco não tem a tabela alembic_version (nenhuma migração registrada).' -ForegroundColor Yellow
        return
    }

    $dbVersions = @($data['DB'] -split ',' | Where-Object { $_ })
    $dbText = if ($dbVersions.Count -gt 0) { $dbVersions -join ', ' } else { '(vazia)' }
    Write-Host "Versão no banco de produção: $dbText" -ForegroundColor Cyan
    Write-Host "Última versão no código desta pasta: $($data['HEAD'])"

    foreach ($version in $dbVersions) {
        if ($known -notcontains $version) {
            Write-Host "ATENÇÃO: a versão $version não existe nas migrações deste código." -ForegroundColor Yellow
        }
    }
    if (($dbVersions -join ',') -eq $data['HEAD']) {
        Write-Host 'O banco está na mesma versão do código.' -ForegroundColor Green
    }
}

function Invoke-VerVersaoProducao {
    $backendDir = Split-Path -Parent $PSScriptRoot
    $python = Get-BackendPython $backendDir
    if (-not $python) { return }

    $url = Read-NeonTarget 'Ler a versão (só leitura)'
    if (-not $url) { return }

    Invoke-WithDatabaseUrl $backendDir $url {
        $script:VersionOutput = @($script:ReadVersionPython | & $python -)
    }
    $url = $null
    $output = $script:VersionOutput
    $script:VersionOutput = $null
    Show-VersionReport $output
}

# Dot-sourcing (". .\ver-versao-producao.ps1") só carrega as funções, sem executar nada.
if ($MyInvocation.InvocationName -ne '.') {
    Invoke-VerVersaoProducao
}
