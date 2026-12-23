"""album_reviews.rating_mode

Como a review foi avaliada: 'numeric' ou 'legacy'. A nota gravada é sempre numérica;
o front usa o modo para mostrar o símbolo do legado. As reviews antigas ficam como 'numeric'.

Revision ID: b8d4f6e20004
Revises: a7c3e5d10003
Create Date: 2026-12-23 09:30:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'b8d4f6e20004'
down_revision = 'a7c3e5d10003'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('album_reviews', schema=None) as batch_op:
        batch_op.add_column(sa.Column('rating_mode', sa.String(length=10), nullable=False, server_default='numeric'))


def downgrade():
    with op.batch_alter_table('album_reviews', schema=None) as batch_op:
        batch_op.drop_column('rating_mode')
