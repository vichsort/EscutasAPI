import bleach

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

def sanitize_post_html(html: str) -> str:
    """Remove do conteúdo do post tudo que o editor não gera. O front exibe com v-html."""
    return bleach.clean(
        html,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        protocols=ALLOWED_PROTOCOLS,
        strip=True,
        strip_comments=True,
    )
