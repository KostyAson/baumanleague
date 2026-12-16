"""match lineup shirt number range

Revision ID: 8705eb1aec6c
Revises: b413e72459a3
Create Date: 2026-12-16 15:05:17.205098

"""
from collections.abc import Sequence

from alembic import op


revision: str = '8705eb1aec6c'
down_revision: str | None = 'b413e72459a3'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Номер на футболке в составе матча: 0..999, как у squad_membership.shirt_number (задача 4.6)."""
    op.create_check_constraint(
        op.f('ck_match_lineup_shirt_number_range'),
        'match_lineup',
        'shirt_number IS NULL OR shirt_number BETWEEN 0 AND 999',
    )


def downgrade() -> None:
    op.drop_constraint(
        'ck_match_lineup_shirt_number_range', 'match_lineup', type_='check'
    )
