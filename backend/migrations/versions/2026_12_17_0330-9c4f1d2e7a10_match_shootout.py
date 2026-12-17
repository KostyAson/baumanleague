"""match shootout and archive-compatible constraints

Revision ID: 9c4f1d2e7a10
Revises: 8705eb1aec6c
Create Date: 2026-12-17 03:30:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '9c4f1d2e7a10'
down_revision: str | None = '8705eb1aec6c'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Серия пенальти поигроково (кто бил и забил ли)
    op.create_table(
        'match_shootout',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('match_id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('player_id', sa.Integer(), nullable=False),
        sa.Column('order', sa.Integer(), nullable=False),
        sa.Column('scored', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['match_id'], ['match.id'], name=op.f('fk_match_shootout_match_id_match'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['player_id'], ['player.id'], name=op.f('fk_match_shootout_player_id_player')),
        sa.ForeignKeyConstraint(['team_id'], ['team.id'], name=op.f('fk_match_shootout_team_id_team')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_match_shootout')),
        sa.UniqueConstraint('match_id', 'player_id', name='uq_match_shootout_match_player'),
    )
    op.create_index(op.f('ix_match_shootout_match_id'), 'match_shootout', ['match_id'], unique=False)
    op.create_index(op.f('ix_match_shootout_player_id'), 'match_shootout', ['player_id'], unique=False)

    # 2. Минута события: снимаем верхнюю границу 60 (в архиве встречаются 500+)
    op.drop_constraint(op.f('ck_match_event_minute_range'), 'match_event', type_='check')
    op.create_check_constraint(
        op.f('ck_match_event_minute_range'), 'match_event', 'minute IS NULL OR minute >= 1'
    )

    # 3. Ослабляем ограничения турниров для архивных данных:
    #    несколько кубков и лиг на дивизион в сезоне, стыковые турниры типа league без дивизиона
    op.drop_index('uq_tournament_one_cup_per_season', table_name='tournament')
    op.drop_index('uq_tournament_one_supercup_per_season', table_name='tournament')
    op.drop_constraint(op.f('uq_tournament_season_id_division_id'), 'tournament', type_='unique')
    op.drop_constraint(op.f('ck_tournament_league_has_division'), 'tournament', type_='check')


def downgrade() -> None:
    op.create_check_constraint(
        'ck_tournament_league_has_division', 'tournament', "(type = 'league') = (division_id IS NOT NULL)"
    )
    op.create_unique_constraint(
        'uq_tournament_season_id_division_id', 'tournament', ['season_id', 'division_id']
    )
    op.create_index(
        'uq_tournament_one_supercup_per_season',
        'tournament',
        ['season_id'],
        unique=True,
        postgresql_where=sa.text("type = 'supercup'"),
    )
    op.create_index(
        'uq_tournament_one_cup_per_season',
        'tournament',
        ['season_id'],
        unique=True,
        postgresql_where=sa.text("type = 'cup'"),
    )

    op.drop_constraint('ck_match_event_minute_range', 'match_event', type_='check')
    op.create_check_constraint(
        'ck_match_event_minute_range', 'match_event', 'minute IS NULL OR minute BETWEEN 1 AND 60'
    )

    op.drop_index(op.f('ix_match_shootout_player_id'), table_name='match_shootout')
    op.drop_index(op.f('ix_match_shootout_match_id'), table_name='match_shootout')
    op.drop_table('match_shootout')
