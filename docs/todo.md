# Escutas: pendências

Achados da revisão de 22/12/2026 no fluxo real (ouvir → avaliar → enviar → ler → ver avaliações).
Aqui fica só o que falta; o que já foi feito está resumido no fim, e os detalhes estão no histórico do git.
Os itens marcados como _confirmado_ foram reproduzidos. A numeração é a original.

Repositórios, lado a lado na pasta `escuta/` (os caminhos abaixo são relativos a ela):
- `Escutasapi/`: API Flask + SQLAlchemy + Postgres
- `Escutas/`: front Vue 3 + Vite + Pinia

## Ordem de trabalho

Tudo é integrado na branch `integracao/correcoes` de cada repositório, ainda sem merge no `master`.

| Onda | Itens | Situação |
|---|---|---|
| 1 | 9 | feita |
| 2 | 11 a 17 e a parte de blog do 23 | feita |
| 3 | Frente B, com 3, 5, 6 e 8 | feita |
| 4 | 18 a 22 e o restante do 23 | feita |
| 5 | 4, 10 e P3 | |
| Fora do plano atual | 7 | |

## Como trabalhar

- **Testes da API:** os testes apagam as tabelas do banco que usam, por isso só rodam com `TEST_DATABASE_URL`, num Postgres descartável:

  ```bash
  docker run -d --rm --name escutas-test-pg -e POSTGRES_PASSWORD=t -e POSTGRES_DB=escutas_test -p 55432:5432 postgres:16-alpine
  cd Escutasapi
  TEST_DATABASE_URL=postgresql://postgres:t@localhost:55432/escutas_test python -m pytest -q
  docker stop escutas-test-pg
  ```
- **Estado da integração depois da onda 4:** 404 testes passam e 0 falham.
- **Estado entre testes:** o cache e os limites de requisição persistem entre testes do mesmo processo. Use `cache.clear()` e `limiter.enabled = False` quando atrapalharem.
- **Front:** não tem testes; valide com `npx vite build` em `Escutas/`.
- **Bugs:** primeiro o teste que falha, depois a correção. Não altere teste de contrato para fazê-lo passar.
- **Formato das respostas:** datas em ISO 8601 com fuso (`UtcDatetime`, em `Escutasapi/app/serialization.py`); ids sempre como `spotify_artist_id` e `spotify_album_id`; parâmetro desconhecido devolve 400; todo id que a API devolve ela aceita de volta. Ao mudar o formato de algo guardado em cache, troque a versão em `CACHE_KEY_PREFIX` (`Escutasapi/config.py`).
- **Branches e commits:** uma branch por assunto (`fix/<assunto>` ou `feat/<assunto>`); commits de uma linha, conventional commits, sem corpo e sem `Co-Authored-By`.

---

## P0: quebra o uso normal

### 4. Reviews feitas depois das 21h (Brasília) caem no dia seguinte (_confirmado_)
- **Onde:** `Escutasapi/app/schemas/review.py` (`ReviewCreate.listened_date`: default `datetime.now(timezone.utc)`, e `dd/mm/yyyy` vira meia-noite UTC), `Escutasapi/app/services/review_service.py` (`get_calendar_data`, que usa `extract('month'/'year')` e `created_at.day` em UTC), coluna `AlbumReview.created_at` (`db.DateTime` sem fuso).
- **Causa:** tudo em UTC. Uma review de 22/12 às 23h30 em Brasília é gravada como 23/12 02h30 e aparece no dia 23 do calendário. Já uma data escolhida pelo usuário (`15/04/2026`) vira 15/04 00h00 UTC, que é 14/04 21h00 no horário local.
- **Também afeta (a verificar):** streak (`StatsService.calculate_and_update_streak`), estatísticas mensais e o wrapped, se agrupam por dia/mês em UTC.
- **Decidido em 22/12/2026:** o dia é sempre o de Brasília (`America/Sao_Paulo`), para todos os usuários. O banco continua gravando em UTC.
- **Correção:** usar esse fuso ao converter `listened_date`, ao agrupar por dia/mês e ao calcular o "hoje". Uma data escolhida pelo usuário deve ser tratada como data local, não como meia-noite UTC.
- **Também na tela:** até a correção, uma data escolhida à mão aparece um dia antes na página da review ("Ouvido em").
- **Pronto quando:** houver testes cobrindo uma review às 23h30 de Brasília no dia certo e uma data `dd/mm/yyyy` mostrada no mesmo dia.

---

## P1: funcionalidade prometida que não funciona

### 7. Não existe como ver as avaliações de um álbum
- Nenhum endpoint lista reviews por álbum, nem do próprio usuário nem da comunidade (públicas).
- `Escutas/src/components/albums/AlbumDetailsSidebar.vue` ainda mostra "Mais informações sobre o artista e outras métricas virão aqui em breve...".
- **Sugestão:** `GET /api/albums/<spotify_id>/reviews` (só públicas, paginado, mais as do próprio usuário mesmo se privadas), com média da comunidade; exibir na sidebar e/ou numa página do álbum.
- **Pronto quando:** dá para ver, a partir de um álbum, as próprias reviews dele e as públicas da comunidade.

### 10. Front: debounce na menção `@` e tratamento do 429
- **Onde:** `Escutas/src/composables/useMentionSuggestion.js` (`items`) e `Escutas/src/stores/search_store.js` (`performQuickSearch`).
- **Causa:** a menção `@` do blog chama `/api/search` a cada letra digitada (a partir da 2ª), sem debounce, e a rota agora aceita 60 requisições por minuto por usuário. Ao passar do limite, o `catch` devolve `[]` e a lista aparece vazia, como se não houvesse resultado. Nenhum ponto de `Escutas/src` trata o status 429.
- **Correção sugerida:** debounce de 300 ms na menção, como em `Escutas/src/composables/useLibrary.js`, descartando respostas de buscas antigas; e tratar o 429 num ponto só (interceptor do cliente HTTP), mostrando a `message` que a API já devolve ("Você está indo rápido demais!"). Vale para todas as rotas limitadas: login, buscas, reviews, comentários e votos.
- **Também:** um título curto demais no editor do blog mostra só "Erro de validação nos dados enviados."; o detalhe por campo já vem em `errors`.
- **Pronto quando:** digitar um nome sem pausas gerar uma única busca, e um 429 em qualquer rota limitada mostrar um aviso ao usuário em vez de falhar em silêncio.

---

## P3: menores

- `Escutas/src/components/review/ReviewListItem.vue` lê `review.score`, mas a API devolve `average_score`: a nota nunca aparece na biblioteca em modo lista. Achado na Frente C; os testes de contrato não pegam, porque o erro está só no front.
- `Escutas/src/stores/albums_store.js` (`submitCuration`) compara `currentAlbum.spotify_id`, que não existe (o campo é `id`): a tela não reflete o voto de curadoria na hora.
- "Ouvindo agora" (`Escutas/src/views/HomeView.vue`) é carregado uma vez só, ao abrir a home; não atualiza quando a música muda.
- `Escutas/src/views/review/CreateView.vue`: `AlbumDetailsSidebar` e `ReviewHeader` recebem `fullAlbum || tracks[0]`, e o fallback é uma faixa, não um álbum.
- `HomeView.vue`: `onReviewSuccess` está vazio (sem toast nem atualização após publicar pelo modal).
- `Escutas/src/views/SearchView.vue:34`: TODO de redirecionar para o slug do artista.
- `Escutas/README.md` ainda é o template do Vite.
- `GET /api/reviews/<id>` usa `verify_jwt_in_request(optional=True)`: um token **expirado** dá 401 mesmo em review pública.
- `AlbumReview.query.get(...)` (legado no SQLAlchemy 2.0) em `app/api/reviews.py`; trocar por `db.session.get(...)`.
- `Escutas/src/views/blog/WriteView.vue`: depois do primeiro salvamento, um post novo continua em `/blog/write` (recarregar abre o editor vazio, com o rascunho salvo na lista), e sair em menos de 1,5 s perde o último trecho digitado.
- `SpotifyService.maybe_refresh_token` grava no log os 10 primeiros caracteres do refresh token.
- `AlbumReview.tracks` não tem `order_by`: a ordem das faixas pode mudar depois de editar notas.
- `Escutas/src/components/layout/SidebarRecentReviews.vue` e `Escutas/src/stores/interaction_store.js` ainda tentam mais de um envelope de resposta.
- Voto de curadoria não reavalia as platinas na hora: a medalha só muda quando a pessoa abre a página do artista ou cria ou apaga uma review dele.
- Wrapped: se a playlist é criada mas adicionar as faixas falha, o post aponta para uma playlist vazia ou incompleta.
- Wrapped: em álbum com mais de um disco, o empate entre faixas pode escolher a errada, porque o número do disco não é gravado (precisa de coluna nova).

---

## Código pronto que ninguém chama

Levantado em 22/12/2026, comparando as rotas da API com `Escutas/src`. Decisão: **fica tudo como está**; esta lista é só registro. Quem for criar uma dessas telas deve começar pelo que já existe.

**Rotas da API sem nenhuma chamada no front:**

| Rota | O que faz |
|---|---|
| `POST /api/albums/custom` | cria um álbum que não está no Spotify |
| `GET /api/me/suggestions/platinums` | sugere os álbuns que faltam para platinar os artistas favoritos |
| `GET /api/explore/bubble` | álbuns bem avaliados pela comunidade que o usuário ainda não avaliou |

**Rotas com função pronta no front, mas que nenhuma tela usa:**

| Rota | Função no front (`Escutas/src/stores/`) | O que faz |
|---|---|---|
| `GET /api/explore/trending`, `/hall-of-fame`, `/feed`, `/top-reviewers` | `explore_store.js` (inteiro) | página "explorar" |
| `POST /api/interactions/comment`, `DELETE /api/interactions/comment/<id>`, `GET /api/interactions/<tipo>/<id>/comments` | `interaction_store.js` (inteiro) | comentários |
| `POST /api/interactions/vote`, `GET /api/interactions/<tipo>/<id>/votes` | `interaction_store.js` (inteiro) | votos |
| `POST /api/wrapped/generate-monthly` | `wrapped_store.js` (inteiro) | gera o wrapped do mês |
| `POST /api/me/monthly-title` e `/generate` | `me_store.js`: `updateMonthlyTitle`, `generateTitle` | escreve ou gera o título do mês |
| `POST /api/albums/<id>/curate` | `albums_store.js`: `submitCuration` | voto de curadoria |
| `GET /api/artists/<id>/progress` | `artists_store.js`: `fetchPlatinumProgress` | progresso de platina de um artista |
| `GET /api/users/search` | `users_store.js`: `search` | busca de usuários |
| `GET /api/blog` | `blog_store.js`: `fetchPosts` | lista de posts públicos |

**Só no front:** `search_store.js` (a menção `@` chama o `searchService` direto), `toggleViewMode` em `preferences_store.js` e os componentes `components/review/DraftConflictModal.vue`, `components/review/ReviewsList.vue` e `components/ui/BaseCard.vue`.

O título do mês (`GET /api/users/<id>/monthly-title`) é buscado ao abrir o perfil, mas nenhuma tela o mostra.

As rotas `/api/users/<id>` são usadas, mas só com o próprio usuário: não há página de perfil público.

---

## Antes de produção

- Configurar `REDIS_URL` se houver mais de um worker. Sem ela, cada processo tem o próprio cache (dados velhos por até 120 s nos outros) e conta os limites de requisição separadamente.
- Configurar `ProxyFix` se a API estiver atrás de proxy. Sem ele, todos os usuários dividem a mesma cota de login.

## Feito

- [x] **1.** Limite global de requisições trocado por limites nas rotas sensíveis (`c7d2e6e`). A parte do front é o item 10.
- [x] **2 e Frente A.** Padrão único de cache; biblioteca, calendário e progresso de platina atualizam na hora (`6ff502c`). As regras estão no docstring de `Escutasapi/app/utils/cache_util.py`.
- [x] **Frente C.** Testes de contrato entre front e API (`ba9ef9f`).
- [x] **9.** Testes nunca usam o banco nem o Redis de desenvolvimento (`38c0ab7`).
- [x] **Busca rápida.** Item malformado não derruba a busca, e falha do Spotify não vai para o cache (`503ff55`); a menção `@` usa a rota certa (`95f43ee`, no front).
- [x] **11, 12 e 17.** Editor do blog salva, publica e recarrega o post; menções vão completas; link do menu corrigido (`2109269`, `45a6e1b`, `dfff8d9`, no front).
- [x] **13, 14 e blog do 23.** Rascunho abre para o autor; HTML limpo com `bleach`, inclusive nos posts já gravados (migration); slug, edição e autor sem nome (`fix/blog-api`).
- [x] **15.** Busca sem reviews privadas de outros; review que vira privada ou é apagada some do explorar na hora (`6dd2772`).
- [x] **16.** Token do Spotify renovado nas rotas de artista, review e wrapped (`d030e3b`).
- [x] **Frente B, 3 e 5.** Datas em ISO com fuso; ids com nome único; a review mostra a data em que o álbum foi ouvido e o link do artista (`2218888`, `42f36ae`, `145c825`; front `62af91f`, `342ca5b`).
- [x] **6.** Ordenação, filtro de privadas e tiers D e E na biblioteca (`4401e7c`, `807746e`; front `1d656b4`, `05d9e23`).
- [x] **8.** Notas editadas pelo id que a API devolve; faixa inválida devolve 400 e nada é gravado (`24e5720`).
- [x] **Autosave** desligado em post publicado (`57f6ffa`, no front).
- [x] **18.** Platina dada e retirada na hora, com o mesmo progresso em todas as telas (`ecebb3f`).
- [x] **20.** Streak zera sozinha na leitura (`dbf70ba`).
- [x] **19, 21 e 23.** Tier E nas estatísticas (`8878ced`), título do mês em até 30 caracteres (`ccaf857`) e id inválido de usuário devolve 404 (`941341a`).
- [x] **22.** Wrapped em HTML, na escala de 0 a 10 e com álbum customizado. A playlist leva a melhor faixa de cada álbum avaliado, sem nota de corte (`8a12639`).
