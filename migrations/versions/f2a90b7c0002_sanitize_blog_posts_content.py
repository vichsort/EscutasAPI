"""limpa o HTML dos posts já gravados

O content era gravado como vinha e o front exibe com v-html (XSS). As regras são
uma cópia das de app/utils/html_util.py nesta data, de propósito: a migration
não pode mudar se a regra do app mudar.

Revision ID: f2a90b7c0002
Revises: e1b4d15c0001
Create Date: 2026-12-22 10:00:00.000000

"""
from alembic import op
import bleach
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'f2a90b7c0002'
down_revision = 'e1b4d15c0001'
branch_labels = None
depends_on = None

TAGS = {
    'p', 'br', 'strong', 'em', 's', 'u', 'code', 'pre', 'blockquote',
    'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'ul', 'ol', 'li', 'hr', 'a', 'span',
}
ATTRIBUTES = {
    'a': ['href', 'target', 'rel', 'class'],
    'code': ['class'],
    'ol': ['start', 'type'],
    'span': [
        'class', 'data-type', 'data-id', 'data-label', 'data-mention-suggestion-char',
        'data-target-type', 'data-target-id', 'data-spotify-album-id', 'data-spotify-artist-id',
    ],
}
PROTOCOLS = {'http', 'https', 'mailto'}

posts = sa.table('blog_posts', sa.column('id', sa.UUID()), sa.column('content', sa.Text()))


def upgrade():
    conn = op.get_bind()
    for post_id, content in conn.execute(sa.select(posts.c.id, posts.c.content)).all():
        limpo = bleach.clean(
            content, tags=TAGS, attributes=ATTRIBUTES, protocols=PROTOCOLS,
            strip=True, strip_comments=True,
        )
        if limpo != content:
            conn.execute(posts.update().where(posts.c.id == post_id).values(content=limpo))


def downgrade():
    # O texto original não é guardado
    pass
