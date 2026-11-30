"""Application pipeline: stages, who may move between them, and the labels each audience sees.

This module is the single source of truth. The API returns `allowed_next_stages` so the frontend
never re-implements these rules.
"""

from enum import Enum


class Stage(str, Enum):
    new = "new"
    screening = "screening"
    ak_interview = "ak_interview"
    finalist = "finalist"
    client_approved = "client_approved"
    # Migration-free (the column is a string): the client said no, by the presentation link or to AK.
    client_rejected = "client_rejected"
    hired = "hired"
    rejected = "rejected"
    withdrawn = "withdrawn"


# Stages where the person is still in the running (used for counts and the "vaga preenchida" bulk close).
ACTIVE_STAGES = (Stage.new, Stage.screening, Stage.ak_interview, Stage.finalist, Stage.client_approved)

# AK Talent team (admin/recruiter). The client answers on the presentation link (no login) or AK records the answer
# ("Enviado ao cliente" -> "Cliente aprovou" or "Cliente recusou"). A decision is changed only here, in the panel.
AK_TRANSITIONS: dict[Stage, tuple[Stage, ...]] = {
    Stage.new: (Stage.screening, Stage.ak_interview, Stage.rejected, Stage.withdrawn),
    Stage.screening: (Stage.ak_interview, Stage.rejected, Stage.withdrawn),
    Stage.ak_interview: (Stage.finalist, Stage.screening, Stage.rejected, Stage.withdrawn),
    Stage.finalist: (Stage.client_approved, Stage.client_rejected, Stage.ak_interview, Stage.rejected, Stage.withdrawn),
    Stage.client_approved: (Stage.hired, Stage.client_rejected, Stage.rejected, Stage.withdrawn),
    Stage.client_rejected: (Stage.client_approved, Stage.finalist, Stage.screening),
    Stage.hired: (),
    Stage.rejected: (Stage.screening,),
    Stage.withdrawn: (Stage.screening,),
}

# Old company portal (COMPANY_PORTAL_ENABLED): the client company decided on finalists of its own jobs.
COMPANY_TRANSITIONS: dict[Stage, tuple[Stage, ...]] = {
    Stage.finalist: (Stage.client_approved, Stage.rejected),
}

# The client's answer, recorded by AK when leaving "Enviado ao cliente" (observation required, kept in the history).
CLIENT_RESPONSES: dict[Stage, str] = {
    Stage.client_approved: "aprovou",
    Stage.client_rejected: "recusou",
}

# Labels for the AK team (and history entries). Stage values never change: old history keeps working.
STAGE_LABELS: dict[Stage, str] = {
    Stage.new: "Nova",
    Stage.screening: "Em triagem",
    Stage.ak_interview: "Entrevista AK",
    Stage.finalist: "Enviado ao cliente",
    Stage.client_approved: "Cliente aprovou",
    Stage.client_rejected: "Cliente recusou",
    Stage.hired: "Contratado",
    Stage.rejected: "Reprovado",
    Stage.withdrawn: "Desistiu",
}

FILLED_JOB_NOTE = "Vaga preenchida"

# Kinds of notes on an application (shown on the recruiter page and in "Anotações recentes").
NOTE_KINDS: dict[str, str] = {
    "anotacao": "Anotação",
    "triagem": "Triagem",
    "entrevista": "Entrevista",
    "parecer": "Parecer",
    "retorno_cliente": "Retorno do cliente",
}
DEFAULT_NOTE_KIND = "anotacao"

SYSTEM_ROLE = "system"
# History entries written by the client on the presentation link (no user).
CLIENT_LINK_ROLE = "client_link"

# The AK opinion after the interview (application_opinions, migration 0019). Required to move to "Enviado ao cliente".
RECOMMENDATIONS: dict[str, str] = {
    "recommend": "Recomendo",
    "recommend_with_reservations": "Recomendo com ressalvas",
    "not_recommend": "Não recomendo",
}
# Stages where a first opinion can be written (from the AK interview on). Once one exists it can be edited at any stage.
OPINION_STAGES = (Stage.ak_interview, Stage.finalist, Stage.client_approved, Stage.client_rejected, Stage.hired)


def parse_stage(value: str) -> Stage | None:
    try:
        return Stage(value)
    except ValueError:
        return None


# What the candidate sees: friendly, never internal details (no screening result, notes or opinion).
# step = position in the 4-step timeline (Recebida, Em análise, Entrevista, Na etapa final).
CANDIDATE_VIEW: dict[Stage, tuple[str, int | None, str]] = {
    Stage.new: ("Recebida", 1, "in_progress"),
    Stage.screening: ("Em análise", 2, "in_progress"),
    Stage.ak_interview: ("Entrevista", 3, "in_progress"),
    Stage.finalist: ("Na etapa final", 4, "in_progress"),
    Stage.client_approved: ("Na etapa final", 4, "in_progress"),
    Stage.hired: ("Parabéns, você foi selecionado(a)!", 4, "hired"),
    Stage.client_rejected: ("Processo encerrado", None, "closed"),
    Stage.rejected: ("Processo encerrado", None, "closed"),
    Stage.withdrawn: ("Processo encerrado", None, "closed"),
}

CANDIDATE_STEPS = ("Recebida", "Em análise", "Entrevista", "Na etapa final")
