"""
Padrão de cache do projeto. Todo `@cache.memoize` segue estas regras:

1. Na chave, só valores primitivos (str, int, bool ou tuplas deles). Nunca objetos (cliente do
   Spotify, User, models): o repr muda a cada processo ou token. Receba o `user_id` e carregue
   o usuário e o cliente dentro da função (ver `SpotifyService._get_now_playing_cached`).
2. Leitura que o usuário altera é invalidada pela versão do usuário, nunca com `delete_memoized`
   de argumentos parciais (que não apaga nada). O método público lê `get_user_cache_version` e
   passa a versão para a função memoizada; toda escrita chama `bump_user_cache_version` logo
   depois do commit.
3. Falha não vai para o cache: a função memoizada deixa a exceção subir, e o tratamento ou
   fallback fica fora dela (ver `SearchService.quick_search`).
4. Dado estável e dado mutável ficam separados: a função memoizada guarda o estável (catálogo do
   Spotify), e o mutável (votos da curadoria, reviews do usuário) é aplicado fora dela.
5. Cliente com token não é guardado em memória do processo: `SpotifyService.get_client` cria um
   a cada uso.
6. Leitura global (igual para todos, como o explorar) não tem versão por usuário: quando um
   conteúdo público é criado, muda ou deixa de ser público, limpe com `cache.delete_memoized(func)` SEM argumentos, que
   apaga todas as entradas, depois do commit (ver `ExploreService.invalidate_public_reviews`).

Com mais de um worker é preciso usar Redis (REDIS_URL): o SimpleCache é local a cada processo,
então a nova versão não chegaria aos outros.
"""
import time
from app.extensions import cache

# Precisa ser maior que o timeout de qualquer função memoizada que receba a versão
USER_VERSION_TIMEOUT = 86400


def _version_key(user_id, namespace: str) -> str:
    return f"ver:{namespace}:{user_id}"


def get_user_cache_version(user_id, namespace: str) -> int:
    """Versão atual das leituras do usuário no namespace (0 se nunca houve escrita)."""
    return cache.get(_version_key(user_id, namespace)) or 0


def bump_user_cache_version(user_id, namespace: str) -> None:
    """
    Avança a versão; as entradas antigas deixam de ser lidas e expiram sozinhas.
    Usa o relógio em vez de somar 1 para a versão não se repetir quando o cache descarta
    a chave ou quando duas escritas acontecem ao mesmo tempo.
    """
    version = max(time.time_ns(), get_user_cache_version(user_id, namespace) + 1)
    cache.set(_version_key(user_id, namespace), version, timeout=USER_VERSION_TIMEOUT)
