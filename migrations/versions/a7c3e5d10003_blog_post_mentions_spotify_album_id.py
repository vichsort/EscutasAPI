"""blog_post_mentions.spotify_album_id

Álbum da faixa mencionada: o link da menção de faixa abre o álbum.

Revision ID: a7c3e5d10003
Revises: f2a90b7c0002
Create Date: 2026-12-22 10:30:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'a7c3e5d10003'
down_revision = 'f2a90b7c0002'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('blog_post_mentions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('spotify_album_id', sa.String(length=255), nullable=True))


def downgrade():
    with op.batch_alter_table('blog_post_mentions', schema=None) as batch_op:
        batch_op.drop_column('spotify_album_id')
