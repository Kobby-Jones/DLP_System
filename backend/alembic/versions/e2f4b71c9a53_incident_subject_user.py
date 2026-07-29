"""incident subject user + human-readable titles

Auto-opened incidents used to be grouped by matching on their title string, so
the title had to be machine-stable and read "Data-loss risk for user #2". This
adds a proper `subject_user_id` column to group on, which frees the title to
carry the person's real name.

The upgrade also repairs history: it parses the user id out of existing titles,
stores it in the new column, and rewrites those titles with the user's name so
incidents already in the database stop showing raw ids on the Alerts and
Incidents pages.

Revision ID: e2f4b71c9a53
Revises: c7d1e93af408
"""
from typing import Sequence, Union

import re

import sqlalchemy as sa
from alembic import op

revision: str = "e2f4b71c9a53"
down_revision: Union[str, None] = "c7d1e93af408"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_LEGACY_TITLE = re.compile(r"^Data-loss risk for user #(\d+)$")
_TITLE_PREFIX = "Data-loss risk: "


def upgrade() -> None:
    # SQLite cannot add a constrained column in place, so use batch mode; it is
    # a no-op wrapper on PostgreSQL.
    with op.batch_alter_table("incidents") as batch:
        batch.add_column(sa.Column("subject_user_id", sa.Integer(), nullable=True))
        batch.create_index("ix_incidents_subject_user_id", ["subject_user_id"])
        batch.create_foreign_key(
            "fk_incidents_subject_user_id_users", "users", ["subject_user_id"], ["id"]
        )

    connection = op.get_bind()
    incidents = sa.table(
        "incidents",
        sa.column("id", sa.Integer),
        sa.column("title", sa.String),
        sa.column("subject_user_id", sa.Integer),
    )
    users = sa.table(
        "users",
        sa.column("id", sa.Integer),
        sa.column("full_name", sa.String),
        sa.column("email", sa.String),
    )

    names = {
        row.id: (row.full_name or row.email or f"User #{row.id}")
        for row in connection.execute(sa.select(users.c.id, users.c.full_name, users.c.email))
    }

    for row in connection.execute(sa.select(incidents.c.id, incidents.c.title)):
        match = _LEGACY_TITLE.match(row.title or "")
        if not match:
            continue
        user_id = int(match.group(1))
        connection.execute(
            incidents.update()
            .where(incidents.c.id == row.id)
            .values(
                subject_user_id=user_id,
                title=f"{_TITLE_PREFIX}{names.get(user_id, f'User #{user_id}')}",
            )
        )


def downgrade() -> None:
    connection = op.get_bind()
    incidents = sa.table(
        "incidents",
        sa.column("id", sa.Integer),
        sa.column("title", sa.String),
        sa.column("subject_user_id", sa.Integer),
    )
    # Restore the machine-readable titles the old grouping logic depends on.
    for row in connection.execute(
        sa.select(incidents.c.id, incidents.c.subject_user_id).where(
            incidents.c.subject_user_id.isnot(None)
        )
    ):
        connection.execute(
            incidents.update()
            .where(incidents.c.id == row.id)
            .values(title=f"Data-loss risk for user #{row.subject_user_id}")
        )

    with op.batch_alter_table("incidents") as batch:
        batch.drop_constraint("fk_incidents_subject_user_id_users", type_="foreignkey")
        batch.drop_index("ix_incidents_subject_user_id")
        batch.drop_column("subject_user_id")
