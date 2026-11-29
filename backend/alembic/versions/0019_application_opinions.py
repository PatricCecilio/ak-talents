"""Structured AK opinion after the interview, with version history.

Additive only:
- application_opinions: one row per version of the opinion (strengths, concerns, availability, salary expectation,
  recommendation, comment, author, date). The last version is the current one.
- Existing free-text opinions (applications.finalist_summary) become version 1, with only the comment filled and no
  recommendation; author and date come from the last move to "Enviado ao cliente" when there is one.
  applications.finalist_summary stays (the API keeps a plain-text copy of the current opinion in it).

The API in production keeps working with the migrated database (it ignores the new table).

Revision ID: 0019_application_opinions
Revises: 0018_resume_uploaded_by
Create Date: 2026-11-29
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect


revision: str = "0019_application_opinions"
down_revision: Union[str, None] = "0018_resume_uploaded_by"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "application_opinions"

LAST_FINALIST_MOVE = (
    "from application_stage_history h where h.application_id = a.id and h.to_stage = 'finalist' "
    "order by h.created_at desc, h.id desc limit 1"
)
BACKFILL = (
    f"insert into {TABLE} (application_id, version, comment, author_user_id, created_at) "
    "select a.id, 1, a.finalist_summary, "
    f"(select h.changed_by_user_id {LAST_FINALIST_MOVE}), "
    f"coalesce((select h.created_at {LAST_FINALIST_MOVE}), a.stage_updated_at) "
    "from applications a "
    "where a.finalist_summary is not null and trim(a.finalist_summary) <> '' "
    f"and not exists (select 1 from {TABLE} o where o.application_id = a.id)"
)


def upgrade() -> None:
    if TABLE not in inspect(op.get_bind()).get_table_names():
        op.create_table(
            TABLE,
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
            sa.Column("version", sa.Integer(), nullable=False),
            sa.Column("strengths", sa.Text(), nullable=True),
            sa.Column("concerns", sa.Text(), nullable=True),
            sa.Column("availability", sa.String(120), nullable=True),
            sa.Column("salary_expectation", sa.String(120), nullable=True),
            sa.Column("recommendation", sa.String(30), nullable=True),
            sa.Column("comment", sa.Text(), nullable=True),
            sa.Column("author_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("application_id", "version", name="uq_application_opinions_version"),
        )
        op.create_index("ix_application_opinions_id", TABLE, ["id"])
        op.create_index("ix_application_opinions_application_id", TABLE, ["application_id"])
    op.execute(BACKFILL)


def downgrade() -> None:
    if TABLE in inspect(op.get_bind()).get_table_names():
        op.drop_index("ix_application_opinions_application_id", table_name=TABLE)
        op.drop_index("ix_application_opinions_id", table_name=TABLE)
        op.drop_table(TABLE)
