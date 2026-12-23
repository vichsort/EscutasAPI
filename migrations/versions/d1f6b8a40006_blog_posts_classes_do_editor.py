"""tira dos posts já gravados as classes que o editor não gera

A limpeza da f2a90b7c0002 aceitava qualquer class, e com as do Tailwind um link
podia cobrir a tela. As regras são uma cópia das de app/utils/html_util.py nesta
data, de propósito: a migration não pode mudar se a regra do app mudar.

Revision ID: d1f6b8a40006
Revises: c9e5a7f30005
Create Date: 2026-12-23 10:00:00.000000

"""
import re

from alembic import op
import bleach
from bleach.html5lib_shim import Filter
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'd1f6b8a40006'
down_revision = 'c9e5a7f30005'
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
CLASSES = {
    'a': re.compile(r'text-primary|underline|cursor-pointer'),
    'span': re.compile(r'mention-chip'),
    'code': re.compile(r'language-\S+'),
}

class ClassFilter(Filter):
    def __iter__(self):
        for token in super().__iter__():
            attrs = token.get('data')
            if token['type'] in ('StartTag', 'EmptyTag') and (None, 'class') in attrs:
                allowed = CLASSES[token['name']]
                classes = [c for c in attrs[(None, 'class')].split() if allowed.fullmatch(c)]
                if classes:
                    attrs[(None, 'class')] = ' '.join(classes)
                else:
                    del attrs[(None, 'class')]
            yield token

posts = sa.table('blog_posts', sa.column('id', sa.UUID()), sa.column('content', sa.Text()))


def upgrade():
    conn = op.get_bind()
    cleaner = bleach.Cleaner(
        tags=TAGS, attributes=ATTRIBUTES, protocols=PROTOCOLS,
        strip=True, strip_comments=True, filters=[ClassFilter],
    )
    for post_id, content in conn.execute(sa.select(posts.c.id, posts.c.content)).all():
        limpo = cleaner.clean(content)
        if limpo != content:
            conn.execute(posts.update().where(posts.c.id == post_id).values(content=limpo))


def downgrade():
    # O texto original não é guardado
    pass
