""""Versão AK Talent" of the résumé, drafted by AI without contact or personal data.

Additive only:
- application_ai_resumes: one row per version (content in JSON, draft/approved, whether it came from the cleaned text
  or from the full image the team chose to send, page count, model and tokens, who generated, edited and approved it,
  and the key of the approved PDF). Nothing existing changes. The new client résumé mode "ak" needs no change (the
  column is a string).

The API in production keeps working with the migrated database (it ignores the new table).

Revision ID: 0023_ai_resumes
Revises: 0022_job_filters
Create Date: 2026-11-30
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect


revision: str = "0023_ai_resumes"
down_revision: Union[str, None] = "0022_job_filters"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "application_ai_resumes"


def _user(column: str) -> sa.Column:
    return sa.Column(column, sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


def upgrade() -> None:
    if TABLE in inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        TABLE,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("source", sa.String(10), nullable=False),
        sa.Column("image_sent", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("model", sa.String(60), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        _user("created_by_user_id"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        _user("edited_by_user_id"),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        _user("approved_by_user_id"),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pdf_key", sa.String(255), nullable=True),
        sa.UniqueConstraint("application_id", "version", name="uq_application_ai_resumes_version"),
    )
    op.create_index("ix_application_ai_resumes_id", TABLE, ["id"])
    op.create_index("ix_application_ai_resumes_application_id", TABLE, ["application_id"])


def downgrade() -> None:
    if TABLE in inspect(op.get_bind()).get_table_names():
        op.drop_index("ix_application_ai_resumes_application_id", table_name=TABLE)
        op.drop_index("ix_application_ai_resumes_id", table_name=TABLE)
        op.drop_table(TABLE)
