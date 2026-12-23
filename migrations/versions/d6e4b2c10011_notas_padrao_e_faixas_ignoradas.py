"""notas padrao e faixas ignoradas

Mais preferências de como uma review nova começa: a nota inicial das faixas em cada modo e se
as faixas demo, instrumental, ao vivo etc. já vêm ignoradas. Os padrões são o comportamento de sempre.

Revision ID: d6e4b2c10011
Revises: f3a8c2d9b010
Create Date: 2026-12-23 22:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'd6e4b2c10011'
down_revision = 'f3a8c2d9b010'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('users', sa.Column('auto_ignore_tracks', sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column('users', sa.Column('default_numeric_score', sa.Float(), nullable=False, server_default='5'))
    op.add_column('users', sa.Column('default_legacy_score', sa.Float(), nullable=False, server_default='6.5'))


def downgrade():
    op.drop_column('users', 'default_legacy_score')
    op.drop_column('users', 'default_numeric_score')
    op.drop_column('users', 'auto_ignore_tracks')
