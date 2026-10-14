"""Password recovery: one-time reset links.

Additive only: a new table password_reset_tokens (who asked, the SHA-256 of the link token, when it expires and
when it was used). Nothing existing changes; ending the old sessions after a new password uses the existing
users.sessions_valid_after.

The API in production keeps working with the migrated database (it ignores the new table).

Revision ID: 0016_password_reset
Revises: 0015_panel_data
Create Date: 2026-10-13
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect


revision: str = "0016_password_reset"
down_revision: Union[str, None] = "0015_panel_data"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if "password_reset_tokens" in inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "password_reset_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False, server_default="reset"),
        sa.Column("token_hash", sa.String(length=64), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_password_reset_tokens_id", "password_reset_tokens", ["id"])
    op.create_index("ix_password_reset_tokens_user_id", "password_reset_tokens", ["user_id"])
    op.create_index("ix_password_reset_tokens_token_hash", "password_reset_tokens", ["token_hash"], unique=True)


def downgrade() -> None:
    if "password_reset_tokens" in inspect(op.get_bind()).get_table_names():
        op.drop_table("password_reset_tokens")
