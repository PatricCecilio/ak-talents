"""Presentation link for the client: links, access log, panel notices and the résumé shown to the client.

Additive only:
- client_share_links: one row per link of a job (SHA-256 of the token, expiry, revocation, views).
- client_link_events: views, résumé openings, decisions and invalid attempts (keyed hash of the IP, never the IP).
- panel_notifications: notices for the AK team (the client decided on the link).
- applications.client_resume_*: what the client sees of the résumé (the candidate's checked file or a version
  without contacts attached by the team).
- resume_uploads.application_id: uploads of that version without contacts.
The new stage "client_rejected" needs no change (the stage column is a string).

The API in production keeps working with the migrated database (it ignores the new tables and columns).

Revision ID: 0021_client_links
Revises: 0020_ai_summaries
Create Date: 2026-11-30
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect


revision: str = "0021_client_links"
down_revision: Union[str, None] = "0020_ai_summaries"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

APPLICATION_COLUMNS = (
    ("client_resume_mode", sa.String(20)),
    ("client_resume_key", sa.String(255)),
    ("client_resume_name", sa.String(255)),
    ("client_resume_type", sa.String(10)),
    ("client_resume_size", sa.Integer()),
    ("client_resume_set_at", sa.DateTime(timezone=True)),
)
APPLICATION_USER_FK = ("client_resume_set_by_user_id", "fk_applications_client_resume_set_by_user_id")
UPLOAD_FK = ("application_id", "fk_resume_uploads_application_id")


def _tables() -> set[str]:
    return set(inspect(op.get_bind()).get_table_names())


def _columns(table: str) -> set[str]:
    return {column["name"] for column in inspect(op.get_bind()).get_columns(table)}


def _user(column: str) -> sa.Column:
    return sa.Column(column, sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


def upgrade() -> None:
    tables = _tables()
    if "client_share_links" not in tables:
        op.create_table(
            "client_share_links",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
            sa.Column("token_hash", sa.String(64), nullable=False),
            _user("created_by_user_id"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            _user("revoked_by_user_id"),
            sa.Column("view_count", sa.Integer(), server_default="0", nullable=False),
            sa.Column("last_viewed_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_client_share_links_id", "client_share_links", ["id"])
        op.create_index("ix_client_share_links_job_id", "client_share_links", ["job_id"])
        op.create_index("ix_client_share_links_token_hash", "client_share_links", ["token_hash"], unique=True)
    if "client_link_events" not in tables:
        op.create_table(
            "client_link_events",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("link_id", sa.Integer(), sa.ForeignKey("client_share_links.id", ondelete="CASCADE"), nullable=True),
            sa.Column("kind", sa.String(20), nullable=False),
            sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="SET NULL"), nullable=True),
            sa.Column("ip_hash", sa.String(64), nullable=False),
            sa.Column("user_agent", sa.String(200), nullable=True),
            sa.Column("is_bot", sa.Boolean(), server_default=sa.false(), nullable=False),
            sa.Column("detail", sa.String(300), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_client_link_events_id", "client_link_events", ["id"])
        op.create_index("ix_client_link_events_link_id", "client_link_events", ["link_id"])
        op.create_index("ix_client_link_events_ip_hash", "client_link_events", ["ip_hash"])
        op.create_index("ix_client_link_events_created_at", "client_link_events", ["created_at"])
    if "panel_notifications" not in tables:
        op.create_table(
            "panel_notifications",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("kind", sa.String(30), nullable=False),
            sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=True),
            sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=True),
            sa.Column("message", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
            _user("read_by_user_id"),
        )
        op.create_index("ix_panel_notifications_id", "panel_notifications", ["id"])
        op.create_index("ix_panel_notifications_job_id", "panel_notifications", ["job_id"])
        op.create_index("ix_panel_notifications_created_at", "panel_notifications", ["created_at"])

    existing = _columns("applications")
    missing = [(name, kind) for name, kind in APPLICATION_COLUMNS if name not in existing]
    add_user = APPLICATION_USER_FK[0] not in existing
    if missing or add_user:
        with op.batch_alter_table("applications") as batch:
            for name, kind in missing:
                batch.add_column(sa.Column(name, kind, nullable=True))
            if add_user:
                batch.add_column(sa.Column(APPLICATION_USER_FK[0], sa.Integer(), nullable=True))
                batch.create_foreign_key(APPLICATION_USER_FK[1], "users", [APPLICATION_USER_FK[0]], ["id"], ondelete="SET NULL")
    if UPLOAD_FK[0] not in _columns("resume_uploads"):
        with op.batch_alter_table("resume_uploads") as batch:
            batch.add_column(sa.Column(UPLOAD_FK[0], sa.Integer(), nullable=True))
            batch.create_foreign_key(UPLOAD_FK[1], "applications", [UPLOAD_FK[0]], ["id"], ondelete="CASCADE")


def _foreign_key_name(table: str, column: str) -> str | None:
    for foreign_key in inspect(op.get_bind()).get_foreign_keys(table):
        if foreign_key["constrained_columns"] == [column]:
            return foreign_key["name"]
    return None


def _drop_column(table: str, column: str) -> None:
    if column not in _columns(table):
        return
    foreign_key = _foreign_key_name(table, column)
    with op.batch_alter_table(table) as batch:
        if foreign_key:
            batch.drop_constraint(foreign_key, type_="foreignkey")
        batch.drop_column(column)


def downgrade() -> None:
    _drop_column("resume_uploads", UPLOAD_FK[0])
    _drop_column("applications", APPLICATION_USER_FK[0])
    for name, _ in reversed(APPLICATION_COLUMNS):
        _drop_column("applications", name)
    tables = _tables()
    for table in ("panel_notifications", "client_link_events", "client_share_links"):
        if table in tables:
            op.drop_table(table)
