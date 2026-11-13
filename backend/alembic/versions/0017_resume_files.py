"""Résumé as a file: the uploaded file's data on candidates and the resume_uploads table.

Additive only:
- candidates: resume_file_key (object key in the private bucket, never a public URL), resume_file_name,
  resume_file_type (pdf, doc, docx, jpg, png), resume_file_size and resume_file_uploaded_at. All nullable.
- resume_uploads: each upload attempt (pending -> confirmed | rejected), also used for the per-hour limit.

candidates.resume_url (the résumé link) stays as it is. The API in production keeps working with the migrated
database (it ignores the new columns and table).

Revision ID: 0017_resume_files
Revises: 0016_password_reset
Create Date: 2026-11-13
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect


revision: str = "0017_resume_files"
down_revision: Union[str, None] = "0016_password_reset"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CANDIDATE_COLUMNS = (
    ("resume_file_key", sa.String(length=255)),
    ("resume_file_name", sa.String(length=255)),
    ("resume_file_type", sa.String(length=10)),
    ("resume_file_size", sa.Integer()),
    ("resume_file_uploaded_at", sa.DateTime(timezone=True)),
)


def _columns(table: str) -> set[str]:
    return {column["name"] for column in inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    existing = _columns("candidates")
    for name, column_type in CANDIDATE_COLUMNS:
        if name not in existing:
            op.add_column("candidates", sa.Column(name, column_type, nullable=True))

    if "resume_uploads" in inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "resume_uploads",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("candidate_id", sa.Integer(), sa.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("storage_key", sa.String(length=255), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("declared_size", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_resume_uploads_id", "resume_uploads", ["id"])
    op.create_index("ix_resume_uploads_candidate_id", "resume_uploads", ["candidate_id"])
    op.create_index("ix_resume_uploads_created_at", "resume_uploads", ["created_at"])


def downgrade() -> None:
    if "resume_uploads" in inspect(op.get_bind()).get_table_names():
        op.drop_table("resume_uploads")
    existing = _columns("candidates")
    with op.batch_alter_table("candidates") as batch:
        for name, _ in reversed(CANDIDATE_COLUMNS):
            if name in existing:
                batch.drop_column(name)
