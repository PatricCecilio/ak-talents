"""Transactional e-mail (account e-mails only) through Resend's HTTP API.

Without RESEND_API_KEY nothing is sent: production logs only that an e-mail was skipped (never its content or
links); development also prints the text, so the flow can be tried locally.
"""

import logging

import requests

from app.core.config import settings

logger = logging.getLogger(__name__)

RESEND_URL = "https://api.resend.com/emails"
TIMEOUT_SECONDS = 10


def send_email(to: str, subject: str, text: str, html: str) -> bool:
    """True when Resend accepted the e-mail. Failures are logged and never reach the person (same answer)."""
    if not settings.RESEND_API_KEY:
        if settings.ENVIRONMENT == "development":
            logger.warning("E-mail não enviado (sem RESEND_API_KEY). Para %s: %s\n%s", to, subject, text)
        else:
            logger.warning("E-mail não enviado: RESEND_API_KEY não configurada.")
        return False
    payload: dict = {"from": settings.EMAIL_FROM, "to": [to], "subject": subject, "text": text, "html": html}
    if settings.EMAIL_REPLY_TO:
        payload["reply_to"] = settings.EMAIL_REPLY_TO
    try:
        response = requests.post(
            RESEND_URL,
            json=payload,
            headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
            timeout=TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        logger.error("Falha ao enviar e-mail (%s): %s", subject, type(exc).__name__)
        return False
    if response.status_code >= 300:
        logger.error("Resend recusou o e-mail (%s): HTTP %s", subject, response.status_code)
        return False
    return True
