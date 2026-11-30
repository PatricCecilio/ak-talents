"""Candidate summary for the client, drafted by AI and approved by the AK team.

Additive only:
- application_ai_summaries: one row per version (text, draft/approved, what the AI received, model and tokens, who
  generated, edited and approved it, and when). Nothing existing changes.

The API in production keeps working with the migrated database (it ignores the new table).

Revision ID: 0020_ai_summaries
Revises: 0019_application_opinions
Create Date: 2026-11-29
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect


revision: str = "0020_ai_summaries"
down_revision: Union[str, None] = "0019_application_opinions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "application_ai_summaries"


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
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("origin", sa.String(10), nullable=False),
        sa.Column("opinion_version", sa.Integer(), nullable=True),
        sa.Column("resume_use", sa.String(20), nullable=True),
        sa.Column("model", sa.String(60), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        _user("created_by_user_id"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        _user("edited_by_user_id"),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        _user("approved_by_user_id"),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("application_id", "version", name="uq_application_ai_summaries_version"),
    )
    op.create_index("ix_application_ai_summaries_id", TABLE, ["id"])
    op.create_index("ix_application_ai_summaries_application_id", TABLE, ["application_id"])


def downgrade() -> None:
    if TABLE in inspect(op.get_bind()).get_table_names():
        op.drop_index("ix_application_ai_summaries_application_id", table_name=TABLE)
        op.drop_index("ix_application_ai_summaries_id", table_name=TABLE)
        op.drop_table(TABLE)
