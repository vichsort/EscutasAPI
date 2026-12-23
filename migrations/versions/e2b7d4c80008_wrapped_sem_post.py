"""wrapped sem post

O wrapped passa a gerar só a playlist. Os posts já criados por ele continuam em blog_posts,
como posts comuns; some apenas a ligação deles com o mês, que o downgrade não recupera.

Revision ID: e2b7d4c80008
Revises: a4c8e2f70007
Create Date: 2026-12-23 18:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'e2b7d4c80008'
down_revision = 'a4c8e2f70007'
branch_labels = None
depends_on = None


def upgrade():
    # A chave estrangeira cai junto com a coluna
    op.drop_column('monthly_wrappeds', 'post_id')
    op.drop_column('monthly_wrappeds', 'post_hash')


def downgrade():
    op.add_column('monthly_wrappeds', sa.Column('post_hash', sa.String(length=64), nullable=True))
    op.add_column('monthly_wrappeds', sa.Column('post_id', sa.UUID(), nullable=True))
    op.create_foreign_key(
        'monthly_wrappeds_post_id_fkey', 'monthly_wrappeds', 'blog_posts', ['post_id'], ['id'], ondelete='SET NULL'
    )
