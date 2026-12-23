"""nome de exibicao proprio

Nome escolhido nas configurações. A coluna display_name continua guardando o do Spotify,
que cada login regrava; nulo aqui usa esse.

Revision ID: c1d7f3a90010
Revises: b5c9e1d70009
Create Date: 2026-12-23 21:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'c1d7f3a90010'
down_revision = 'b5c9e1d70009'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('users', sa.Column('custom_display_name', sa.String(length=50), nullable=True))


def downgrade():
    op.drop_column('users', 'custom_display_name')
