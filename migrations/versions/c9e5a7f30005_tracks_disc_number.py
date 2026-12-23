"""album_tracks.disc_number e track_reviews.disc_number

Número do disco da faixa. O Spotify recomeça a numeração a cada disco: álbum ou review
sem número de faixa repetido tem um disco só e recebe 1. Com número repetido não dá para
saber o disco, e a coluna fica nula.

Revision ID: c9e5a7f30005
Revises: b8d4f6e20004
Create Date: 2026-12-23 14:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'c9e5a7f30005'
down_revision = 'b8d4f6e20004'
branch_labels = None
depends_on = None


def upgrade():
    for tabela, dono in (('album_tracks', 'album_spotify_id'), ('track_reviews', 'album_review_id')):
        with op.batch_alter_table(tabela, schema=None) as batch_op:
            batch_op.add_column(sa.Column('disc_number', sa.Integer(), nullable=True))

        op.execute(f"""
            UPDATE {tabela} SET disc_number = 1
            WHERE {dono} NOT IN (
                SELECT {dono} FROM {tabela} GROUP BY {dono}, track_number HAVING count(*) > 1
            )
        """)


def downgrade():
    for tabela in ('track_reviews', 'album_tracks'):
        with op.batch_alter_table(tabela, schema=None) as batch_op:
            batch_op.drop_column('disc_number')
