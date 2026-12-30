"""tier_playlists

A playlist do Spotify de cada tier e período da tierlist, para gerar de novo atualizar a mesma.

Revision ID: a9d2f6b10013
Revises: e8a5c3d20012
Create Date: 2026-12-28 17:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'a9d2f6b10013'
down_revision = 'e8a5c3d20012'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'tier_playlists',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('tier', sa.String(length=1), nullable=False),
        sa.Column('period', sa.String(length=21), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('playlist_id', sa.String(length=100), nullable=True),
        sa.Column('playlist_track_ids', sa.JSON(), nullable=False),
        sa.Column('playlist_status', sa.String(length=20), nullable=True),
        sa.Column('generating_since', sa.DateTime(), nullable=True),
        sa.Column('generated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'tier', 'period', name='uix_user_tier_period_playlist'),
    )


def downgrade():
    op.drop_table('tier_playlists')
