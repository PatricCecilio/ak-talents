"""Fixed options of the job fields used by the filters on /vagas (migration 0022).

Values are stored; labels live in the site (frontend/src/services/jobOptions.ts, kept in sync by a test).
"""

from typing import Literal

# clt = CLT, temporary = temporário, internship = estágio, pj = PJ, apprentice = jovem aprendiz.
ContractType = Literal["clt", "temporary", "internship", "pj", "apprentice"]

JobArea = Literal[
    "administrativo",
    "atendimento",
    "comercial",
    "varejo",
    "logistica",
    "producao",
    "alimentacao",
    "saude",
    "financeiro",
    "rh",
    "ti",
    "limpeza",
    "seguranca",
    "educacao",
    "construcao",
    "outros",
]

JobLevel = Literal["operacional", "auxiliar", "assistente", "tecnico", "analista", "especialista", "supervisao", "gerencia"]

# integral, meio período, escala (6x1, 12x36...), noturno, flexível.
JobWorkload = Literal["integral", "meio_periodo", "escala", "noturno", "flexivel"]

BRAZIL_STATES = (
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA", "PB", "PR",
    "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO",
)
