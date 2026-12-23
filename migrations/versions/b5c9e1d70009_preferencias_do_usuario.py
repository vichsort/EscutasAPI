"""preferencias do usuario

Como uma review nova começa: modo de nota e privacidade. Quem já tem conta fica com os
padrões de sempre (numérico e pública).

Revision ID: b5c9e1d70009
Revises: e2b7d4c80008
Create Date: 2026-12-23 20:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'b5c9e1d70009'
down_revision = 'e2b7d4c80008'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('users', sa.Column('default_rating_mode', sa.String(length=10), nullable=False, server_default='numeric'))
    op.add_column('users', sa.Column('default_review_private', sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    op.drop_column('users', 'default_review_private')
    op.drop_column('users', 'default_rating_mode')
