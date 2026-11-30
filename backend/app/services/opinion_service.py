"""AK opinion after the interview: structured fields, a new version on every edit, required for "Enviado ao cliente"."""

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.pipeline import OPINION_STAGES, RECOMMENDATIONS, parse_stage
from app.models.application import Application
from app.models.pipeline import ApplicationOpinion
from app.models.user import User
from app.schemas.pipeline import OpinionRead, OpinionState, OpinionWrite

MAX_TEXT = 2000
NEEDS_CONCERNS = ("recommend_with_reservations", "not_recommend")

OPINION_REQUIRED = "Preencha o parecer (pontos fortes e recomendação) antes de marcar como enviado ao cliente."
NOT_RECOMMENDED_CONFIRM = "O parecer diz \"Não recomendo\". Confirme para enviar ao cliente mesmo assim."
OPINION_NOT_YET = "O parecer é escrito a partir da etapa \"Entrevista AK\"."
OPINION_CHANGED = "O parecer foi alterado por outra pessoa enquanto você editava. Recarregue a página para ver a versão nova."


def current_opinion(application: Application) -> ApplicationOpinion | None:
    return application.opinions[-1] if application.opinions else None


def can_edit_opinion(application: Application) -> bool:
    return bool(application.opinions) or parse_stage(application.stage) in OPINION_STAGES


def opinion_read(opinion: ApplicationOpinion) -> OpinionRead:
    return OpinionRead(
        version=opinion.version,
        strengths=opinion.strengths,
        concerns=opinion.concerns,
        availability=opinion.availability,
        salary_expectation=opinion.salary_expectation,
        recommendation=opinion.recommendation,
        recommendation_label=RECOMMENDATIONS.get(opinion.recommendation or ""),
        comment=opinion.comment,
        author_name=opinion.author.name if opinion.author else None,
        created_at=opinion.created_at,
        imported=opinion.recommendation is None,
    )


def opinion_state(application: Application) -> OpinionState:
    versions = [opinion_read(item) for item in reversed(application.opinions)]
    return OpinionState(opinion=versions[0] if versions else None, history=versions[1:], can_edit=can_edit_opinion(application))


def opinion_text(opinion: ApplicationOpinion) -> str:
    """Plain text of an opinion (applications.finalist_summary, read by the old company portal)."""
    lines = [
        ("Recomendação", RECOMMENDATIONS.get(opinion.recommendation or "")),
        ("Pontos fortes", opinion.strengths),
        ("Pontos de atenção", opinion.concerns),
        ("Disponibilidade", opinion.availability),
        ("Pretensão salarial", opinion.salary_expectation),
        ("Comentário", opinion.comment),
    ]
    return "\n".join(f"{label}: {value}" for label, value in lines if value)


def _clean(value: str | None, label: str, limit: int = MAX_TEXT) -> str | None:
    text = (value or "").strip()
    if len(text) > limit:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"O campo \"{label}\" está muito longo.")
    return text or None


def _invalid(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=detail)


def save_opinion(db: Session, application: Application, author: User, payload: OpinionWrite) -> OpinionState:
    if not can_edit_opinion(application):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=OPINION_NOT_YET)
    current = current_opinion(application)
    if (current.version if current else None) != payload.based_on_version:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=OPINION_CHANGED)

    if payload.recommendation not in RECOMMENDATIONS:
        raise _invalid("Escolha a recomendação.")
    strengths = _clean(payload.strengths, "Pontos fortes")
    if not strengths:
        raise _invalid("Escreva os pontos fortes.")
    concerns = _clean(payload.concerns, "Pontos de atenção")
    if not concerns and payload.recommendation in NEEDS_CONCERNS:
        raise _invalid(f"Escreva os pontos de atenção (obrigatório com \"{RECOMMENDATIONS[payload.recommendation]}\").")

    opinion = ApplicationOpinion(
        application_id=application.id,
        version=(current.version if current else 0) + 1,
        strengths=strengths,
        concerns=concerns,
        availability=_clean(payload.availability, "Disponibilidade", 120),
        salary_expectation=_clean(payload.salary_expectation, "Pretensão salarial", 120),
        recommendation=payload.recommendation,
        comment=_clean(payload.comment, "Comentário"),
        author_user_id=author.id,
    )
    application.opinions.append(opinion)
    application.finalist_summary = opinion_text(opinion)
    db.commit()
    db.refresh(application)
    return opinion_state(application)


def opinion_is_complete(opinion: ApplicationOpinion | None) -> bool:
    return bool(opinion and opinion.recommendation and opinion.strengths)


def check_ready_for_client(application: Application, confirm_not_recommended: bool) -> None:
    """Moving to "Enviado ao cliente": a complete opinion, and a confirmation when it says "Não recomendo"."""
    opinion = current_opinion(application)
    if not opinion_is_complete(opinion):
        raise _invalid(OPINION_REQUIRED)
    if opinion.recommendation == "not_recommend" and not confirm_not_recommended:
        raise _invalid(NOT_RECOMMENDED_CONFIRM)

