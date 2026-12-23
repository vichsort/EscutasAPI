"""modo das faixas canonicas

auto_ignore_tracks (sim ou não) vira canonical_tracks_mode: off, smart ou on. O "sim" antigo já
poupava o disco em que todas as faixas seriam desligadas, então passa a ser smart.

Revision ID: e8a5c3d20012
Revises: d6e4b2c10011
Create Date: 2026-12-23 23:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'e8a5c3d20012'
down_revision = 'd6e4b2c10011'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('users', sa.Column('canonical_tracks_mode', sa.String(length=10), nullable=False,
                                     server_default='smart'))
    op.execute("UPDATE users SET canonical_tracks_mode = 'off' WHERE NOT auto_ignore_tracks")
    op.drop_column('users', 'auto_ignore_tracks')


def downgrade():
    op.add_column('users', sa.Column('auto_ignore_tracks', sa.Boolean(), nullable=False, server_default=sa.true()))
    op.execute("UPDATE users SET auto_ignore_tracks = false WHERE canonical_tracks_mode = 'off'")
    op.drop_column('users', 'canonical_tracks_mode')
