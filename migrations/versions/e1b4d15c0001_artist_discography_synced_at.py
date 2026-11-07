"""artists.discography_synced_at

Marca quando a discografia de estúdio do artista foi sincronizada por inteiro
com o Spotify. Separado do last_synced_at (dados do artista), que é gravado
antes e fazia o sync da discografia nunca rodar.

Revision ID: e1b4d15c0001
Revises: d41b7f03e8a2
Create Date: 2026-11-07 15:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'e1b4d15c0001'
down_revision = 'd41b7f03e8a2'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('artists', schema=None) as batch_op:
        batch_op.add_column(sa.Column('discography_synced_at', sa.DateTime(), nullable=True))


def downgrade():
    with op.batch_alter_table('artists', schema=None) as batch_op:
        batch_op.drop_column('discography_synced_at')
