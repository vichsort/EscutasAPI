# Escutas: pendências encontradas na revisão de 22/12/2026

Lista do que foi encontrado revisando o fluxo real (ouvir → avaliar → enviar → ler → ver avaliações).
Cada item diz **onde** está, **por que** acontece (causa raiz já confirmada), **como provar** e **quando está pronto**.
Os itens marcados como _confirmado_ foram reproduzidos com teste automatizado contra Postgres.

Repositórios (cada um é um git separado, lado a lado na pasta `escuta/`):
- `Escutasapi/`: API Flask + SQLAlchemy + Postgres (este arquivo está em `Escutasapi/docs/`)
- `Escutas/`: front Vue 3 + Vite + Pinia

Todos os caminhos abaixo são relativos à pasta `escuta/`, que contém os dois repositórios.

---

## Antes de começar (leia)

### Rodando os testes da API com segurança

Os testes apagam as tabelas do banco que usam (`db.drop_all()`). Por isso só rodam com `TEST_DATABASE_URL`: sem ela, ou se ela apontar para o mesmo banco da `DATABASE_URL`, o pytest para antes de conectar (item 9).

Use sempre um Postgres descartável:

```bash
docker run -d --rm --name escutas-test-pg -e POSTGRES_PASSWORD=t -e POSTGRES_DB=escutas_test -p 55432:5432 postgres:16-alpine
cd Escutasapi
TEST_DATABASE_URL=postgresql://postgres:t@localhost:55432/escutas_test python -m pytest -q
docker stop escutas-test-pg
```

Estado em 22/12/2026: **106 testes passando** na branch `fix/busca-rapida`.

Observações:
- O limite `5 per minute` do `POST /api/reviews` acumula entre testes do mesmo módulo. Para testes que criam várias reviews, desligue com `limiter.enabled = False` num fixture.
- O cache (`SimpleCache`) também persiste entre testes: use `cache.clear()` no início de testes que dependem dele.
- O front não tem testes; valide com `npx vite build` em `Escutas/`.

### Convenções
- Uma branch por assunto, no padrão `fix/<assunto>` ou `feat/<assunto>`, criada a partir do `master`.
- Commits seguem o `CLAUDE.md` do usuário: uma linha, conventional commits, sem corpo, sem `Co-Authored-By`.
- Para cada bug: escreva primeiro o teste que falha e só depois corrija.

### Já feito (branch `fix/busca-rapida` nos dois repositórios, ainda sem merge)
- [x] Menção `@` no blog chamava `/search/quick`, rota que nunca existiu → agora usa `searchService.quickSearch` (`/api/search`).
- [x] `test_busca_rapida_formata_dados_do_spotify_corretamente`: mock sem os `id` que o service passou a ler.
- [x] `SearchService.quick_search`: um item malformado derrubava a busca inteira, e falhas do Spotify ficavam 5 min no cache. Agora só a resposta bruta do Spotify bem-sucedida vai para o cache, e cada item é montado isoladamente.

### Já feito (branch `fix/limite-requisicoes` na API, ainda sem merge)
- [x] P0 #1: limite global removido; limites por minuto só nas rotas sensíveis, por usuário (login por IP).

### Já feito (branch `refactor/cache-padrao` na API, ainda sem merge)
- [x] Frente A e P0 #2: padrão único de cache, com versão por usuário; biblioteca, calendário e progresso de platina atualizam na hora.

---

## Diagnóstico geral

Os problemas se agrupam em três causas recorrentes. Vale atacar as causas, não só os sintomas:

1. **Front e API combinando coisas diferentes** (o grupo maior): nomes de campo diferentes, rotas e parâmetros que um lado manda e o outro ignora, formato de data.
2. **Cache sem estratégia de invalidação e com chaves erradas**: memoize limpo com argumentos parciais, objetos na chave, cliente do Spotify cacheado por processo.
3. **Data e fuso**: tudo é gravado e agregado em UTC, sem considerar o horário de Brasília.

Não é preciso reescrever a API: as camadas (controllers / services / schemas) estão bem separadas, e as regras de negócio difíceis (platina, streak, sync de discografia, cota do Spotify) estão cobertas por testes.

---

## Frentes estruturais

As três frentes abaixo atacam as causas recorrentes de cache e de combinados entre front e API. Elas resolvem vários itens de uma vez e impedem que bugs do mesmo tipo voltem.

**Ordem sugerida:**
1. ~~P0 #1 (limite global de requisições)~~: feito na API; falta a parte do front (P1 #10).
2. ~~**Frente A** (cache): resolve o P0 #2~~: feito na branch `refactor/cache-padrao`, falta o merge.
3. ~~**Frente C** (testes de contrato): escrever os testes~~: feito na branch `test/contrato-front-api`; os que falham são a lista de trabalho da Frente B e dos itens 11 a 23.
4. **Frente B** (formato único): faça os testes da Frente C passarem.
5. Os itens P0 a P3 que sobrarem.

Cada frente vai numa branch própria (`refactor/cache-padrao`, `test/contrato-front-api`, `refactor/formato-resposta`).

### Frente A: [x] padrão único de cache (_feito em 22/12/2026_)

- **Feito:** commit `6ff502c`, branch `refactor/cache-padrao`. Regras no docstring de `Escutasapi/app/utils/cache_util.py`; testes em `Escutasapi/tests/integrations/test_cache_invalidation_api.py` e `Escutasapi/tests/infrastructure/test_cache_util.py`. O inventário abaixo descreve o estado anterior à correção.
- **Antes de produção:** configurar `REDIS_URL` se houver mais de um worker (sem ela, cada processo tem o próprio cache e a lista pode ficar velha por até 120 s nos outros).

**Problema:** cada service usa `@cache.memoize` do seu jeito. O cache é pensado na hora de guardar, mas não na hora de limpar nem de montar a chave.

**Regras a adotar** (escreva-as num docstring de `app/utils/cache_util.py` ou no README):
1. **Na chave, só valores primitivos** (`str`, `int`, `bool`, tupla deles). Nunca objetos: cliente do Spotify (`sp`), `User`, models. O `repr` de um objeto inclui o endereço de memória, então a chave muda a cada processo ou a cada token renovado. O padrão certo já existe em `SpotifyService._get_now_playing_cached`: recebe o `user_id` e carrega o usuário e o cliente **dentro** da função.
2. **Leitura que o usuário altera é invalidada por versão do usuário**, nunca com `delete_memoized` de argumentos parciais. Crie em `app/utils/cache_util.py`:
   - `get_user_cache_version(user_id, namespace) -> int`, que lê `cache.get(f"ver:{namespace}:{user_id}")` (padrão 0);
   - `bump_user_cache_version(user_id, namespace)`, que incrementa essa versão.

   O método público lê a versão e a passa como argumento para a função memoizada; toda escrita (criar, editar ou apagar review) chama `bump_user_cache_version`. As entradas antigas expiram sozinhas pelo `timeout`.
3. **Nunca cachear falha.** A função memoizada deve deixar a exceção subir (assim o memoize não guarda nada), e o tratamento ou fallback fica fora dela. Foi o que se fez em `SearchService._spotify_search` (branch `fix/busca-rapida`).
4. **Separar dado estável de dado mutável.** Exemplo: os detalhes do álbum (nome, faixas) podem ficar 7 dias no cache; o veredito da curadoria (`is_canonical` com votos) não, e deve ser aplicado fora da função cacheada.
5. **Nada de clientes com token em dicionário do processo.** `SpotifyService._client_cache` guarda o cliente com o `access_token` do momento; depois de renovar o token, `maybe_refresh_token` e `auth_service` só fazem `pop` no processo atual. Com mais de um worker (gunicorn), os outros ficam com o token vencido até reiniciar. Crie o cliente a cada uso (é barato) ou chaveie por `(spotify_id, access_token)`.

**Inventário (todos os `@cache.memoize` em 22/12/2026):**

| Função | Timeout | Problema |
|---|---|---|
| `ReviewService._get_reviews_cached` | 120 s | invalidação com argumentos parciais (P0 #2) → regra 2 |
| `ReviewService.get_calendar_data` | 120 s | idem (P0 #2) → regra 2 |
| `AlbumService._search_albums_cached` | 1 h | `sp` na chave → regra 1 |
| `AlbumService._get_album_details_cached` | 7 dias | `sp` na chave; curadoria congelada → regras 1 e 4 |
| `ArtistService._search_artists_cached` | 1 h | `sp` na chave → regra 1 |
| `ArtistService._get_platinum_progress_cached` | 1 h | `sp` **e** `user` na chave; nunca invalidado ao criar ou apagar review, então o progresso de platina do artista provavelmente fica desatualizado (a verificar) → regras 1 e 2 |
| `SpotifyService._get_now_playing_cached` | 15 s | ok (modelo a seguir) |
| `SpotifyService._get_suggestions_cached` | 10 min | ok |
| `SpotifyService._get_user_top_artists_cached` | 10 min | ok |
| `SpotifyService._get_artist_genres_cached` | 2 dias | ok |
| `SearchService._spotify_search` | 5 min | ok (já corrigido) |
| `ExploreService.get_trending_albums`, `get_global_feed`, `get_top_reviewers` | 5 min | sem invalidação; aceitável por ser global e com TTL curto |
| `ExploreService.get_hall_of_fame` | 10 min | idem |

**Pronto quando:** todas as funções da tabela seguirem as regras; houver, para cada leitura que o usuário altera (lista, calendário, progresso de platina), um teste "escreve → lê → vê a mudança na hora", como dono e como visitante; e `SpotifyService._client_cache` não existir mais (ou estiver chaveado pelo token).

### Frente B: formato único de resposta

**Problema:** front e API não seguem um formato comum. Cada um usa nomes e formatos diferentes para a mesma coisa, e parâmetros desconhecidos são ignorados em silêncio.

**Regras a adotar:**
1. **Datas sempre em ISO 8601 com fuso** (`2026-12-23T02:30:00+00:00`). Hoje 12 controllers usam `.model_dump()` sem `mode='json'` e o `jsonify` serializa `datetime` no formato HTTP (`Wed, 23 Dec 2026 02:30:00 GMT`); outros 10 já usam `mode='json'`. Resolva num ponto só: um `JSONProvider` customizado em `create_app` (subclasse de `flask.json.provider.DefaultJSONProvider` que serializa `datetime` com `isoformat()`, tratando datetime sem fuso como UTC), mais `mode='json'` nos `model_dump` que ainda não usam. Resolve o P0 #3 e é pré-requisito do P0 #4.
2. **Um nome por conceito, em snake_case, igual nos dois lados.** O front não renomeia campos da API para camelCase. Hoje o id do artista aparece como `artist_id` (`AlbumBase`), `spotify_artist_id` (`ReviewSummary`, `SearchResult`, platina) e `artist_spotify_id` (colunas dos models e prop no front). Na saída da API, padronize em `spotify_artist_id` e `spotify_album_id`, usando `validation_alias` do Pydantic para ler das colunas `artist_spotify_id`. Resolve o P0 #5.
3. **Todo id que a API devolve é aceito de volta por ela.** Resolve o P1 #8.
4. **Parâmetro desconhecido é erro, não silêncio.** Use `model_config = ConfigDict(extra='forbid')` nos schemas de query (`ReviewHistoryQuery`, `CalendarQuery`...), para que um parâmetro que a API não conhece devolva 400. Isso teria revelado o P1 #6 na hora. **Atenção:** o front já manda `sort_by`, `sort_order`, `genre` e `is_private`; implemente-os (P1 #6) ou pare de mandá-los **antes** de ligar o `forbid`, senão a biblioteca quebra.
5. **Um envelope só.** As respostas já seguem `success_response` (`status`, `message`, `data`) e `paginated_response` (`data` + `meta.total_items`, `meta.total_pages`...). O front ainda tenta vários formatos (`Escutas/src/composables/useLibrary.js`: `responseData.items || responseData.data`, `total_items ?? meta?.total_items`...); deixe-o ler apenas o formato real.

**Pronto quando:** os testes da Frente C passarem e nenhum controller devolver `datetime` sem passar pela serialização ISO.

### Frente C: testes de contrato entre front e API (_testes escritos em 22/12/2026; ficam prontos com a Frente B_)

- **Feito:** `Escutasapi/tests/contract/`, branch `test/contrato-front-api` (criada a partir de `fix/limite-requisicoes`). Resultado: 107 passam e 56 falham, com as mesmas falhas sobre a `refactor/cache-padrao`. Todas as rotas que o front chama existem.
- **Onde está cada falha:** 29 são da Frente B (tabela abaixo) e 27 são dos itens 11 a 23, achados ao estender os testes (`test_fluxo_*.py`) a login, artista, platinas, perfil, blog, wrapped, comentários e explorar.
- **Lista de trabalho para a Frente B** (o que falha hoje):

| Correção | Testes que falham |
|---|---|
| Datas em ISO 8601 com fuso (regra 1, P0 #3). O `joined_at` do `/api/me` já é ISO, mas sai **sem fuso** | `test_me`, `test_lista_de_reviews`, `test_calendario` e, junto com a linha de baixo, `test_criar_review`, `test_detalhes_da_review`, `test_editar_review` (2) |
| `spotify_artist_id` preenchido na review (regra 2, P0 #5) | `test_review_devolve_o_artista_enviado` e os 4 da linha de cima |
| Datas com fuso nos outros fluxos (regra 1) | `test_perfil`, `test_criar_rascunho`, `test_publicar`, `test_meus_posts` (2), `test_posts_publicos`, `test_ler_post_publicado`, `test_comentar`, `test_lista_de_comentarios`, `test_feed_global`. As listas de posts também precisam incluir `created_at`: hoje o rascunho aparece sem data |
| `album_id` vira `spotify_album_id` na página do artista e no explorar (regra 2); mudar junto `ArtistsView.vue` e `DiscographyGrid.vue`. A página do artista também precisa devolver `artist.genres`, que o `ArtistHeader.vue` lê | `test_pagina_do_artista`, `test_albuns_em_alta`, `test_hall_da_fama` |
| `artist_id` do álbum vira `spotify_artist_id` (regra 2); mudar junto o `drafts_store.js`, que lê `artist_id` | `test_detalhes_do_album` |
| PUT aceita o id de faixa que a API devolve (regra 3, P1 #8) | `test_editar_nota_com_o_id_devolvido_pela_api` |
| `sort_by`, `sort_order` e `is_private` com efeito (P1 #6) | `test_ordenacao` (3), `test_filtro_apenas_privadas` |
| Parâmetro desconhecido devolve 400 (regra 4); fazer **depois** da linha de cima | `test_parametro_desconhecido_e_recusado` (2) |

- **Sobre o `genre`:** o front não chega a mandá-lo. Ele existe no estado do `useLibrary.js`, mas nenhuma tela o preenche, e filtros nulos são removidos.

**Problema:** a maior parte dos bugs foi front e API combinando coisas diferentes, sem nenhum teste capaz de perceber.

**O que fazer:**
1. **Pasta `Escutasapi/tests/contract/`** com um teste por resposta usada no fluxo principal. Cada teste faz a requisição real e confere **presença e tipo** de cada campo que o front lê. Levante os campos com `grep` no front (`Escutas/src`); por exemplo, a tela da review lê `id`, `user_id`, `spotify_album_id`, `spotify_artist_id`, `album_name`, `artist_name`, `cover_url`, `review_text`, `average_score`, `tier`, `created_at`, `is_private` e `tracks[].{id, track_name, track_number, score, is_ignored}`. Respostas a cobrir, no mínimo:
   - `GET /api/me`
   - `GET /api/me/now-playing`
   - `GET /api/me/suggestions`
   - `GET /api/albums/<id>`
   - `POST /api/reviews`
   - `GET /api/reviews/<id>`
   - `PUT /api/reviews/<id>`
   - `GET /api/users/me/reviews`
   - `GET /api/users/me/calendar`
   - `GET /api/search`
2. **Formato de data:** um helper `assert_iso_datetime(valor)` usado em todo campo de data dos testes de contrato.
3. **Rotas que o front chama precisam existir.** Um teste (ou script em `Escutasapi/scripts/`) que extrai as URLs chamadas em `Escutas/src` (`api.get/post/put/delete('...')`, trocando `${...}` por um valor qualquer) e confere cada uma contra `app.url_map` (combinação de método e caminho). Esse teste teria pegado o `/search/quick`. Como os dois repositórios ficam lado a lado, o teste pode ler `../Escutas/src` e ser pulado (`pytest.skip`) quando a pasta não existir.
4. **Parâmetros que o front manda precisam ser aceitos.** Para cada tela com filtros (biblioteca), um teste que manda exatamente os parâmetros que o front manda e confere que eles têm efeito (cobre o P1 #6).

**Pronto quando:** os testes existirem e passarem. Até lá, os que falharem são a lista de trabalho da Frente B.

---

## P0: quebra o uso normal

### 1. [x] Limite global de requisições derruba qualquer sessão (_feito em 22/12/2026_)
- **Feito:** commit `c7d2e6e`, branch `fix/limite-requisicoes`. Sem limite global. Limites por minuto: criar review 5, comentar 30, votar 30, buscas (`/api/search`, `/api/albums/search`, `/api/artists/search`) 60 cada, todos por usuário; login (`/api/auth/callback`) 20 por IP. Testes em `Escutasapi/tests/integrations/test_rate_limit_api.py`.
- **Falta no front:** debounce e tratamento do 429, ver P1 #10.
- **Antes de produção:** configurar `REDIS_URL` se houver mais de um worker (sem ela, cada processo conta separado) e `ProxyFix` se a API estiver atrás de proxy (senão todos dividem a cota de login).
- **Onde:** `Escutasapi/config.py`, `RATELIMIT_DEFAULT = "200 per day; 50 per hour"`, com `key_func=get_remote_address` em `app/extensions.py`.
- **Causa:** o Flask-Limiter aplica esse limite a **todas** as rotas, por IP. Da 51ª requisição na mesma hora em diante, qualquer rota responde 429. Só a home já faz várias chamadas (`/me`, `/me/now-playing`, `/me/suggestions`...). Usuários atrás do mesmo NAT dividem a mesma cota.
- **Prova:** 52 GETs seguidos em qualquer rota → as duas últimas respostas são 429.
- **Pronto quando:** não houver limite global baixo. Mantenha limites específicos só nas rotas sensíveis (o `POST /reviews` já tem `5 per minute`), e de preferência por usuário (`get_jwt_identity`) em vez de por IP nas rotas autenticadas. Inclua um teste que faça mais de 50 requisições numa rota comum sem receber 429.

### 2. [x] Biblioteca e calendário não atualizam após criar, editar ou apagar uma review (_feito em 22/12/2026_)
- **Feito:** commit `6ff502c`, branch `refactor/cache-padrao` (ver Frente A).
- **Onde:** `Escutasapi/app/services/review_service.py`, nas chamadas `cache.delete_memoized(ReviewService._get_reviews_cached, str(user.id))` e `cache.delete_memoized(ReviewService.get_calendar_data, str(user.id))` (em `create_review`, `update_review` e `delete_review`).
- **Causa:** com argumentos, o `delete_memoized` apaga só a chave **exatamente** com aqueles argumentos. As funções cacheadas têm mais parâmetros (`page, per_page, filters_tuple, request_user_id` / `month, year, request_user_id`), então a chave real nunca é apagada. O resultado fica velho por até 120 s. Uma review apagada continua na lista, e clicar nela dá 404 e manda o usuário para a home.
- **Prova:** `GET /api/users/me/reviews` → `POST /api/reviews` → `GET` de novo continua com `total_items` 0. O mesmo acontece com `/api/users/me/calendar`.
- **Correção sugerida:** ver Frente A, regra 2. A solução mínima é guardar uma "versão" por usuário (`cache.get/set('reviews_ver:<user_id>')`), incluí-la na chave e incrementá-la a cada escrita. Também afeta visitantes, porque `request_user_id` faz parte da chave.
- **Pronto quando:** os testes de criar, editar e apagar seguidos de GET (lista e calendário, como dono e como visitante) refletirem a mudança na hora.

### 3. A página da review mostra a data crua no lugar do ano (_confirmado_)
- **Onde:** `Escutas/src/views/review/DetailsView.vue` (prop `album`, `release_date: review.created_at`), `Escutas/src/components/review/ReviewHeader.vue` (`releaseYear`) e `Escutas/src/utils/formatters.js` (`getReleaseYear` faz `split('-')[0]`).
- **Causa:** os controllers chamam `.model_dump()` sem `mode='json'`, e o `jsonify` serializa `datetime` no formato HTTP (`"Wed, 23 Dec 2026 02:30:00 GMT"`). Essa string não tem `-`, e aparece inteira na tela.
- **Correção sugerida:** ver Frente B, regra 1 (datas em ISO 8601 com fuso em toda a API). Na tela da review, mostrar a data em que o usuário ouviu o álbum como data, não como "ano de lançamento".
- **Pronto quando:** todas as datas da API saírem em ISO 8601 com fuso, e a tela da review mostrar uma data legível.

### 4. Reviews feitas depois das 21h (Brasília) caem no dia seguinte (_confirmado_)
- **Onde:** `Escutasapi/app/schemas/review.py` (`ReviewCreate.listened_date`: default `datetime.now(timezone.utc)`, e `dd/mm/yyyy` vira meia-noite UTC), `Escutasapi/app/services/review_service.py` (`get_calendar_data`, que usa `extract('month'/'year')` e `created_at.day` em UTC), coluna `AlbumReview.created_at` (`db.DateTime` sem fuso).
- **Causa:** tudo em UTC. Uma review de 22/12 às 23h30 em Brasília é gravada como 23/12 02h30 e aparece no dia 23 do calendário. Já uma data escolhida pelo usuário (`15/04/2026`) vira 15/04 00h00 UTC, que é 14/04 21h00 no horário local.
- **Também afeta (a verificar):** streak (`StatsService.calculate_and_update_streak`), estatísticas mensais e o wrapped, se agrupam por dia/mês em UTC.
- **Correção sugerida:** decidir um fuso de referência (`America/Sao_Paulo`, ou o fuso enviado pelo front) e usá-lo ao converter `listened_date` e ao agrupar por dia/mês. Uma data escolhida pelo usuário deve ser tratada como data local, não como meia-noite UTC.
- **Pronto quando:** houver testes cobrindo uma review às 23h30 de Brasília no dia certo e uma data `dd/mm/yyyy` mostrada no mesmo dia.

### 5. O link para o artista nunca aparece na review (_confirmado_)
Quebrado nos dois lados:
- **API:** `ReviewSummary.spotify_artist_id` (`app/schemas/review.py`) não existe no model: a coluna se chama `AlbumReview.artist_spotify_id` (`app/models/review.py`), e o `create_review` nunca a preenche (nem a `album_spotify_id_fk`), embora receba `album.artist_id` do front. Resultado: sempre `null`.
  - Cuidado: `artist_spotify_id` é FK para `artists.spotify_artist_id`, então só dá para gravar se o artista existir na tabela (sincronize com `SpotifySyncService.sync_artist` antes, ou deixe nulo se falhar). Verifique também se `user_service.get_user_platinums` e as estatísticas dependem dessas FKs (elas nunca foram preenchidas).
- **Front:** `Escutas/src/components/review/ReviewHeader.vue` lê `album.artistSpotifyId` (camelCase; existe também uma prop `artistSpotifyId` que ninguém passa), mas o `DetailsView.vue` passa `artist_spotify_id` e o `CreateView.vue` passa o álbum com `artist_id`.
- **Nome do campo:** ver Frente B, regra 2.
- **Pronto quando:** `GET /api/reviews/<id>` devolver o id do artista de uma review criada com `album.artist_id`, e o nome do artista virar link tanto na tela de avaliar quanto na de ler.

---

## P1: funcionalidade prometida que não funciona

### 6. Ordenação e filtros da biblioteca são ignorados (_confirmado_)
- **Onde:** front em `Escutas/src/composables/useLibrary.js` e `Escutas/src/constants/filter_constants.js` (manda `sort_by`, `sort_order`, `genre`, `is_private`); API em `Escutasapi/app/schemas/review.py` (`ReviewHistoryQuery` declara `album_id`, `start_date` e `end_date`, mas não tem `sort_*`, `genre` nem `is_private`) e `ReviewService._get_reviews_cached` (só aplica `tier` e `search`).
- **Causa:** só `tier` e `search` foram implementados. "Mais antigos", "Maior nota" e "Menor nota" sempre devolvem os mais recentes.
- **Atenção:** o front manda `sort_by=created_at` mais `sort_order=desc`, mas as opções do select estão no formato `created_at-desc`; confira em `LibraryFilters.vue` como o valor é separado antes de implementar.
- **Também:** `TIER_OPTIONS` só tem S/A/B/C; confira os tiers possíveis em `app/constants.py` (`TIER_THRESHOLDS`).
- **Pronto quando:** cada filtro e ordenação que o front oferece tiver um teste na API, e os parâmetros declarados no schema forem aplicados ou removidos.

### 7. Não existe como ver as avaliações de um álbum
- Nenhum endpoint lista reviews por álbum, nem do próprio usuário nem da comunidade (públicas). O filtro `album_id` existe no schema, mas é ignorado (item 6).
- `Escutas/src/components/albums/AlbumDetailsSidebar.vue` ainda mostra "Mais informações sobre o artista e outras métricas virão aqui em breve...".
- **Sugestão:** `GET /api/albums/<spotify_id>/reviews` (só públicas, paginado, mais as do próprio usuário mesmo se privadas), com média da comunidade; exibir na sidebar e/ou numa página do álbum.
- **Pronto quando:** dá para ver, a partir de um álbum, as próprias reviews dele e as públicas da comunidade.

### 8. Editar notas pela API responde 200 e não altera nada (_confirmado_)
- **Onde:** `Escutasapi/app/schemas/review.py` (`TrackOutput.id` é o UUID interno do `TrackReview`; `TrackUpdate.id` é comparado com `spotify_track_id`) e `ReviewService.update_review`.
- **Causa:** usando o `id` que o próprio GET devolve, nenhuma faixa bate e o update é silenciosamente ignorado. Faixas de álbum customizado não têm `spotify_track_id`, então nem com o id do Spotify daria para editar.
- **Impacto hoje:** baixo. O front só edita texto e privacidade (o botão de editar notas foi escondido porque criava review duplicada; o `handleEdit` em `useReviewDetails.js` ainda manda para `create-review`).
- **Pronto quando:** o PUT aceitar o `id` que o GET devolve (ou o GET expuser o id que o PUT espera), um id que não bate devolver 400/404 em vez de 200, e houver teste cobrindo os dois casos.

### 10. Front: debounce na menção `@` e tratamento do 429
- **Onde:** `Escutas/src/composables/useMentionSuggestion.js` (`items`) e `Escutas/src/stores/search_store.js` (`performQuickSearch`).
- **Causa:** a menção `@` do blog chama `/api/search` a cada letra digitada (a partir da 2ª), sem debounce, e a rota agora aceita 60 requisições por minuto por usuário. Ao passar do limite, o `catch` devolve `[]` e a lista aparece vazia, como se não houvesse resultado. Nenhum ponto de `Escutas/src` trata o status 429.
- **Correção sugerida:** debounce de 300 ms na menção, como em `Escutas/src/composables/useLibrary.js`, descartando respostas de buscas antigas; e tratar o 429 num ponto só (interceptor do cliente HTTP), mostrando a `message` que a API já devolve ("Você está indo rápido demais!"). Vale para todas as rotas limitadas: login, buscas, reviews, comentários e votos.
- **Pronto quando:** digitar um nome sem pausas gerar uma única busca, e um 429 em qualquer rota limitada mostrar um aviso ao usuário em vez de falhar em silêncio.

---

## Achados em outros fluxos (22/12/2026)

Os itens de API têm teste que falha em `Escutasapi/tests/contract/`. Os de front foram reproduzidos montando os componentes numa cópia temporária do projeto (o front não tem testes).

**Graves: 11 a 17. Dados errados e casos de borda: 18 a 23.**

### 11. O editor do blog nunca salva (front, _confirmado_)
- **Onde:** `Escutas/src/views/blog/WriteView.vue`, `onEditorReady`: `postEditorRef.value.editor.value`.
- **Causa:** o Vue já desembrulha o ref exposto pelo `PostEditor`, então o `.value` extra dá `undefined`. Sem editor, o `buildPayload` devolve `null` e "Salvar", "Publicar" e o autosave não fazem nada, sem avisar.
- **Correção:** usar `postEditorRef.value.editor`. Testada na cópia: o salvar passa a chamar a API.
- **Ao corrigir, atenção (lido no código, não reproduzido):** recarregar `/blog/write/<id>` perde o post, porque ele só vem do `blogStore.currentPost`. O editor abre vazio, e salvar sobrescreveria o texto original. Falta também uma rota para buscar o post por id.

### 12. Post com menção é recusado pela API (front, _confirmado_)
- **Onde:** `Escutas/src/components/blog/PostEditor.vue`, `Mention.configure`.
- **Causa:** a extensão do tiptap só guarda `id` e `label`; `targetType`, `targetId`, `spotifyAlbumId` e `spotifyArtistId` são descartados. O front manda a menção sem `target_type`, que é obrigatório, e a API devolve 400. Hoje o item 11 esconde este.
- **Correção sugerida:** `Mention.extend({ addAttributes() { ... } })` com esses atributos.
- **Menção de faixa:** o link usa `mention.spotify_album_id`, que o front não envia e a API não guarda (precisa de coluna nova). Teste: `test_mencao_de_faixa_devolve_o_album`.

### 13. O autor não consegue abrir o próprio rascunho
- **Onde:** `Escutasapi/app/api/blog.py`, `get_post` (`public_only=True` sempre).
- **Efeito:** o rascunho aparece em "Seus Posts", mas o clique dá 404 e volta para a lista. Os rascunhos do wrapped também ficam inacessíveis.
- **Teste:** `test_autor_abre_o_proprio_rascunho` (o rascunho continua 404 para os outros).

### 14. HTML perigoso no blog (XSS)
- **Onde:** `Escutasapi/app/services/blog_service.py` grava o `content` como veio, e `PostView.vue` exibe com `v-html`. O `bleach` está no `requirements.txt`, mas não é usado.
- **Efeito:** um post pode executar código no navegador de quem lê e roubar o token de login, que fica no `localStorage`.
- **Correção sugerida:** limpar com `bleach` ao criar e editar, permitindo as tags do editor e o `span` das menções. Limpar também os posts já gravados.
- **Teste:** `test_conteudo_perigoso_e_removido` (3).

### 15. A busca mostra reviews privadas de outras pessoas
- **Onde:** `Escutasapi/app/services/search_service.py`, consulta de `AlbumReview` sem filtro de `is_private`. Vale também para as branches de busca e de cache.
- **Efeito:** a menção `@` revela o id e o nome do álbum. O conteúdo continua protegido.
- **Teste:** `test_busca_nao_mostra_review_privada_de_outro_usuario`.
- **Relacionado, a decidir:** o feed do explorar tem cache de 5 min, então uma review tornada privada pode continuar visível nele por esse tempo.

### 16. O token do Spotify não é renovado em algumas rotas
- **Onde:** `/api/artists/<id>/progress`, `/api/artists/<id>/discography`, `POST /api/reviews` e `/api/wrapped/generate-monthly` não têm `@ensure_spotify_token`, e o `get_client` promete renovar, mas não renova.
- **Efeito:** com o token vencido, se for preciso ir ao Spotify, a página do artista dá 502, a review é salva sem gêneros (e a lista vazia fica 2 dias no cache) e o wrapped sai sem playlist, com link genérico.
- **Teste:** `test_token_vencido_e_renovado` (2), `test_review_com_token_vencido_guarda_os_generos`, `test_wrapped_com_token_vencido_cria_a_playlist`.

### 17. O link "Blog" do menu leva a uma página em branco (front, _confirmado_)
- **Onde:** `Escutas/src/constants/link_constants.js` aponta para `/blog-home`, mas a rota é `/blog` (`blog-home` é o nome dela).

### 18. Platinas desatualizadas ou com progresso errado
- **Onde:** a medalha só é dada ou retirada em `ArtistService._handle_platinum_medal`, ao abrir a página do artista; `UserService.get_user_platinums` recalcula o progresso com outra regra.
- **Efeito:** completar a discografia não dá a platina na hora; apagar a review não a tira; edição deluxe conta como outro álbum (100% na página, 50% nas platinas); avaliar o mesmo álbum duas vezes dá 200%.
- **Teste:** `test_completar_a_discografia_da_a_platina`, `test_apagar_a_review_tira_a_platina`, `test_platina_e_pagina_do_artista_mostram_o_mesmo_progresso`, `test_avaliar_o_mesmo_album_duas_vezes_nao_passa_de_100_por_cento`.

### 19. Reviews de tier E somem das estatísticas
- **Onde:** `get_tier_distribution` em `Escutasapi/app/utils/stats_util.py` conta "F", mas o tier mais baixo é "E" (`app/constants.py` e front).
- **Teste:** `test_estatisticas`, `test_distribuicao_por_tier_conta_todas_as_reviews`.

### 20. A streak não zera sozinha
- **Causa:** só é recalculada ao criar ou apagar review. Quem para de avaliar continua vendo a streak antiga.
- **Teste:** `test_streak_zera_depois_de_dias_sem_avaliar`.

### 21. Título automático do mês
- Gênero de nome longo (ex.: "new wave of british heavy metal") passa dos 30 caracteres da coluna e dá erro 500. Teste: `test_titulo_automatico_com_genero_de_nome_longo`.
- Falta uma vírgula em `MONTH_TITLE_PRESETS` (`app/constants.py`), o que gera "Intensivo de RockRock on fire". Teste: `test_modelo_de_titulo_cita_o_genero_uma_vez`.

### 22. Wrapped (ainda sem tela no front)
- O texto é Markdown, mas o blog exibe HTML: apareceriam `**` e `###`. Teste: `test_rascunho_do_wrapped_e_html`.
- A nota sai como "10.0 / 5.0". O corte "4.0 ou mais" da playlist também parece pensado para uma escala de 0 a 5. Teste: `test_wrapped_mostra_a_nota_na_escala_de_0_a_10`.
- Com álbum customizado no mês, o id `custom:` vai para o Spotify e dá erro 500. Teste: `test_wrapped_com_album_customizado` (a recusa do Spotify é simulada).

### 23. Casos de borda na API
- Autor sem `display_name` (o Spotify pode devolver nulo) derruba a listagem pública do blog inteira com 400. Teste: `test_blog_funciona_com_autor_sem_nome`.
- Título sem letras latinas gera slug vazio, e o post não abre. Teste: `test_titulo_sem_letras_latinas_gera_slug`.
- Editar post aceita título vazio e qualquer `status`. Teste: `test_edicao_invalida_e_recusada` (2).
- `/api/users/<id>` com id que não é UUID dá 500 em vez de 404. Teste: `test_perfil_com_id_que_nao_e_uuid_devolve_404`.

---

## P2: infraestrutura de testes

O cache e o contrato entre front e API, que antes ficavam aqui, agora estão nas Frentes A e C.

### 9. [x] Banco dos testes (_feito em 22/12/2026_)
- **Feito:** commit `38c0ab7`, branch `integracao/correcoes`. Config `testing` em `Escutasapi/config.py`, que também ignora a `REDIS_URL`; testes em `Escutasapi/tests/infrastructure/test_banco_de_testes.py`.
- Ajustar o `conftest.py` para que os testes **nunca** usem a `DATABASE_URL` de desenvolvimento: por exemplo, exigir `TEST_DATABASE_URL` e passar a config para o `create_app` antes de criar o engine. Remover o comentário que promete SQLite.
- Documentar no README como rodar (Postgres descartável, como na seção "Antes de começar").

---

## P3: menores

- `Escutas/src/components/review/ReviewListItem.vue` lê `review.score`, mas a API devolve `average_score`: a nota nunca aparece na biblioteca em modo lista. Achado na Frente C; os testes de contrato não pegam, porque o erro está só no front.
- `Escutas/src/stores/albums_store.js` (`submitCuration`) compara `currentAlbum.spotify_id`, que não existe (o campo é `id`): a tela não reflete o voto de curadoria na hora.
- "Ouvindo agora" (`Escutas/src/views/HomeView.vue`) é carregado uma vez só, ao abrir a home; não atualiza quando a música muda.
- `Escutas/src/views/review/CreateView.vue`: `AlbumDetailsSidebar` e `ReviewHeader` recebem `fullAlbum || tracks[0]`, e o fallback é uma faixa, não um álbum.
- `HomeView.vue`: `onReviewSuccess` está vazio (sem toast nem atualização após publicar pelo modal).
- `Escutas/src/views/SearchView.vue:34`: TODO de redirecionar para o slug do artista.
- Endpoints da API sem uso no front: `/api/explore/bubble`, `/api/me/suggestions/platinums`, `/api/users/<id>` e afins (não há página de perfil público). Decidir se entram no front ou saem da API.
- `Escutas/README.md` ainda é o template do Vite.
- `GET /api/reviews/<id>` usa `verify_jwt_in_request(optional=True)`: um token **expirado** dá 401 mesmo em review pública.
- `AlbumReview.query.get(...)` (legado no SQLAlchemy 2.0) em `app/api/reviews.py`; trocar por `db.session.get(...)`.
