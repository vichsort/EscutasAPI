import re

import bleach
from bleach.html5lib_shim import Filter

# Só o que o editor do front gera (tiptap: StarterKit + Link + Mention)
ALLOWED_TAGS = {
    'p', 'br', 'strong', 'em', 's', 'u', 'code', 'pre', 'blockquote',
    'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'ul', 'ol', 'li', 'hr', 'a', 'span',
}
ALLOWED_ATTRIBUTES = {
    'a': ['href', 'target', 'rel', 'class'],
    'code': ['class'],
    'ol': ['start', 'type'],
    # Os data-* são da menção e foram combinados com o front
    'span': [
        'class', 'data-type', 'data-id', 'data-label', 'data-mention-suggestion-char',
        'data-target-type', 'data-target-id', 'data-spotify-album-id', 'data-spotify-artist-id',
    ],
}
ALLOWED_PROTOCOLS = {'http', 'https', 'mailto'}
# As classes definidas no PostEditor.vue. Qualquer outra do Tailwind (fixed, inset-0)
# deixaria um link do post cobrir a tela
ALLOWED_CLASSES = {
    'a': re.compile(r'text-primary|underline|cursor-pointer'),
    'span': re.compile(r'mention-chip'),
    'code': re.compile(r'language-\S+'),
}

class ClassFilter(Filter):
    """Tira as classes fora de ALLOWED_CLASSES, e o atributo quando não sobra nenhuma."""
    def __iter__(self):
        for token in super().__iter__():
            attrs = token.get('data')
            if token['type'] in ('StartTag', 'EmptyTag') and (None, 'class') in attrs:
                allowed = ALLOWED_CLASSES[token['name']]
                classes = [c for c in attrs[(None, 'class')].split() if allowed.fullmatch(c)]
                if classes:
                    attrs[(None, 'class')] = ' '.join(classes)
                else:
                    del attrs[(None, 'class')]
            yield token

def sanitize_post_html(html: str) -> str:
    """Remove do conteúdo do post tudo que o editor não gera. O front exibe com v-html."""
    # Um Cleaner por chamada: ele não pode ser dividido entre threads
    return bleach.Cleaner(
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        protocols=ALLOWED_PROTOCOLS,
        strip=True,
        strip_comments=True,
        filters=[ClassFilter],
    ).clean(html)
