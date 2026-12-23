"""Migration que tira dos posts já gravados as classes que o editor não gera."""
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory

from app.models import BlogPost

REVISAO = "d1f6b8a40006"
DO_EDITOR = (
    '<p><a class="text-primary underline cursor-pointer" href="https://exemplo.com">a</a> '
    '<span class="mention-chip" data-type="mention">@b</span></p><pre><code class="language-js">c</code></pre>'
)


def test_limpa_so_as_classes_de_fora(test_db, user_mock):
    conteudos = {
        "malicioso": '<p><a class="fixed inset-0 z-50 underline" href="https://exemplo.com">oi</a></p>',
        "do-editor": DO_EDITOR,
    }
    for slug, content in conteudos.items():
        test_db.session.add(BlogPost(user_id=user_mock.id, title="Um título", slug=slug, content=content))
    test_db.session.commit()

    migration = ScriptDirectory("migrations").get_revision(REVISAO).module
    with Operations.context(MigrationContext.configure(test_db.session.connection())):
        migration.upgrade()
    test_db.session.expire_all()

    gravados = {post.slug: post.content for post in BlogPost.query.all()}
    assert gravados == {
        "malicioso": '<p><a class="underline" href="https://exemplo.com">oi</a></p>',
        "do-editor": DO_EDITOR,
    }
