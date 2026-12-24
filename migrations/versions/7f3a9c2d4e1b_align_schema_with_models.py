"""align schema with models

Revision ID: 7f3a9c2d4e1b
Revises: b58a3e7ac4f6
Create Date: 2026-12-24 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision: str = '7f3a9c2d4e1b'
down_revision: Union[str, None] = 'b58a3e7ac4f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)

    columns = {c["name"] for c in inspector.get_columns("variant_assignments")}
    if "completed_at" not in columns:
        op.add_column(
            "variant_assignments",
            sa.Column("completed_at", sa.DateTime(), nullable=True),
        )

    indexes = {i["name"] for i in inspector.get_indexes("student_groups")}
    if "ix_student_groups_invite_code" not in indexes:
        op.create_index(
            "ix_student_groups_invite_code",
            "student_groups",
            ["invite_code"],
            unique=True,
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)

    indexes = {i["name"] for i in inspector.get_indexes("student_groups")}
    if "ix_student_groups_invite_code" in indexes:
        op.drop_index("ix_student_groups_invite_code", table_name="student_groups")

    columns = {c["name"] for c in inspector.get_columns("variant_assignments")}
    if "completed_at" in columns:
        op.drop_column("variant_assignments", "completed_at")
