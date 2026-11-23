"""Esquema inicial: entries, tags y entry_tags (antes de existir usuarios).

Es el mismo esquema que creaba Base.metadata.create_all. Las bases creadas así
se marcan con esta revisión sin re-ejecutarla (ver app/core/migrate.py).

Revision ID: 0001
Revises:
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

difficulty = sa.Enum("beginner", "intermediate", "advanced", name="difficulty")


def upgrade() -> None:
    op.create_table(
        "tags",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(40), nullable=False),
    )
    op.create_index("ix_tags_name", "tags", ["name"], unique=True)

    op.create_table(
        "entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("slug", sa.String(100), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("code_snippet", sa.Text(), nullable=True),
        sa.Column("language", sa.String(30), nullable=True),
        sa.Column("difficulty", difficulty, nullable=False),
        sa.Column("reference_url", sa.String(500), nullable=True),
        sa.Column("learned_on", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_entries_slug", "entries", ["slug"], unique=True)
    op.create_index("ix_entries_language", "entries", ["language"])
    op.create_index("ix_entries_learned_on", "entries", ["learned_on"])

    op.create_table(
        "entry_tags",
        sa.Column("entry_id", sa.Integer(), sa.ForeignKey("entries.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("tag_id", sa.Integer(), sa.ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
    )


def downgrade() -> None:
    op.drop_table("entry_tags")
    op.drop_table("entries")
    op.drop_table("tags")
    difficulty.drop(op.get_bind(), checkfirst=True)
