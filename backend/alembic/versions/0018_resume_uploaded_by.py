"""Résumé attached by the AK team: who sent the current file and who started each upload.

Additive only:
- candidates.resume_uploaded_by_user_id: the team member who attached the current file (NULL when the candidate
  sent it, on the site or in the public form). If that user is deleted, it becomes NULL.
- resume_uploads.uploaded_by_user_id: the same for each upload attempt (also used for the team's per-hour limit).

The API in production keeps working with the migrated database (it ignores the new columns).

Revision ID: 0018_resume_uploaded_by
Revises: 0017_resume_files
Create Date: 2026-11-29
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect


revision: str = "0018_resume_uploaded_by"
down_revision: Union[str, None] = "0017_resume_files"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (table, column, foreign key name)
COLUMNS = (
    ("candidates", "resume_uploaded_by_user_id", "fk_candidates_resume_uploaded_by_user_id"),
    ("resume_uploads", "uploaded_by_user_id", "fk_resume_uploads_uploaded_by_user_id"),
)


def _columns(table: str) -> set[str]:
    return {column["name"] for column in inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    for table, column, foreign_key in COLUMNS:
        if column in _columns(table):
            continue
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column(column, sa.Integer(), nullable=True))
            batch.create_foreign_key(foreign_key, "users", [column], ["id"], ondelete="SET NULL")


def _foreign_key_name(table: str, column: str) -> str | None:
    """The real name of the column's foreign key (None when the database created it without a name)."""
    for foreign_key in inspect(op.get_bind()).get_foreign_keys(table):
        if foreign_key["constrained_columns"] == [column]:
            return foreign_key["name"]
    return None


def downgrade() -> None:
    for table, column, _ in reversed(COLUMNS):
        if column not in _columns(table):
            continue
        foreign_key = _foreign_key_name(table, column)
        with op.batch_alter_table(table) as batch:
            if foreign_key:
                batch.drop_constraint(foreign_key, type_="foreignkey")
            batch.drop_column(column)
