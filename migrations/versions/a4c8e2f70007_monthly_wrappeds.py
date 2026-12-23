"""monthly_wrappeds

O que já foi gerado no wrapped de cada mês, para gerar de novo não criar outra playlist
nem outro rascunho. Os wrappeds gerados antes desta tabela não são reconhecidos: o rascunho
é um post comum, sem nada que o ligue ao mês.

Revision ID: a4c8e2f70007
Revises: d1f6b8a40006
Create Date: 2026-12-23 15:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'a4c8e2f70007'
down_revision = 'd1f6b8a40006'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'monthly_wrappeds',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('month', sa.Integer(), nullable=False),
        sa.Column('year', sa.Integer(), nullable=False),
        sa.Column('post_id', sa.UUID(), nullable=True),
        sa.Column('post_hash', sa.String(length=64), nullable=True),
        sa.Column('playlist_id', sa.String(length=100), nullable=True),
        sa.Column('playlist_track_ids', sa.JSON(), nullable=False),
        sa.Column('playlist_status', sa.String(length=20), nullable=True),
        sa.Column('generating_since', sa.DateTime(), nullable=True),
        sa.Column('generated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['post_id'], ['blog_posts.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'month', 'year', name='uix_user_month_year_wrapped'),
    )


def downgrade():
    op.drop_table('monthly_wrappeds')
