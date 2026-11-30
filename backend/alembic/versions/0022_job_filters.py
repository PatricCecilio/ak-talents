"""Job fields for the filters on /vagas and for Google Jobs.

Additive only, all optional:
- jobs.city, jobs.state: structured location. Filled here from the free-text location when it reads
  "Cidade - UF", "Cidade/UF" or "Cidade, UF" with a real UF; anything else stays empty (the location text is kept).
- jobs.area, jobs.level, jobs.workload: fixed options (app/core/job_options.py).
- jobs.pcd: job for people with disabilities (false for existing jobs).
- jobs.valid_through: last day of the posting (empty for existing jobs: they stay listed as today).
The contract type "apprentice" (jovem aprendiz) needs no change (the column is a string).

The API in production keeps working with the migrated database (it ignores the new columns).

Revision ID: 0022_job_filters
Revises: 0021_client_links
Create Date: 2026-11-30
"""

import re
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect


revision: str = "0022_job_filters"
down_revision: Union[str, None] = "0021_client_links"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = (
    ("city", sa.String(120), None),
    ("state", sa.String(2), None),
    ("area", sa.String(40), None),
    ("level", sa.String(30), None),
    ("workload", sa.String(30), None),
    ("pcd", sa.Boolean(), sa.false()),
    ("valid_through", sa.Date(), None),
)
STATES = {
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA", "PB", "PR",
    "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO",
}
# "Campinas - SP", "Campinas/SP", "Campinas, SP", "Campinas – SP"
LOCATION = re.compile(r"^\s*(?P<city>[^,/\-–]+?)\s*[-–/,]\s*(?P<state>[A-Za-z]{2})\s*$")


def split_location(location: str | None) -> tuple[str, str] | None:
    match = LOCATION.match(location or "")
    if not match or match.group("state").upper() not in STATES:
        return None
    return " ".join(match.group("city").split()), match.group("state").upper()


def _columns() -> set[str]:
    return {column["name"] for column in inspect(op.get_bind()).get_columns("jobs")}


def upgrade() -> None:
    existing = _columns()
    missing = [(name, kind, default) for name, kind, default in COLUMNS if name not in existing]
    if missing:
        with op.batch_alter_table("jobs") as batch:
            for name, kind, default in missing:
                if default is None:
                    batch.add_column(sa.Column(name, kind, nullable=True))
                else:
                    batch.add_column(sa.Column(name, kind, server_default=default, nullable=False))

    bind = op.get_bind()
    rows = bind.execute(sa.text("select id, location from jobs where city is null and location is not null")).fetchall()
    for job_id, location in rows:
        parts = split_location(location)
        if parts:
            bind.execute(sa.text("update jobs set city = :city, state = :state where id = :id"), {"city": parts[0], "state": parts[1], "id": job_id})


def downgrade() -> None:
    existing = _columns()
    present = [name for name, _, _ in reversed(COLUMNS) if name in existing]
    if present:
        with op.batch_alter_table("jobs") as batch:
            for name in present:
                batch.drop_column(name)
