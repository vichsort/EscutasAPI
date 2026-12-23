"""albums.artists: todos os artistas do album

Nula nos álbuns já sincronizados: quem tem um artista só usa os campos antigos, e os de
vários são completados na próxima vez em que a página do álbum for aberta.

Revision ID: f3a8c2d9b010
Revises: c1d7f3a90010
Create Date: 2026-12-23 21:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'f3a8c2d9b010'
down_revision = 'c1d7f3a90010'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('albums', sa.Column('artists', sa.JSON(), nullable=True))


def downgrade():
    op.drop_column('albums', 'artists')
