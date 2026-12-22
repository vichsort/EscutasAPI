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
| 4 | 18 a 22 e o restante do 23 | |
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
- **Estado da integração depois da onda 3:** 359 testes passam e 13 falham. Todas as falhas são de `Escutasapi/tests/contract/` e correspondem aos itens abaixo.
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
- **Correção sugerida:** decidir um fuso de referência (`America/Sao_Paulo`, ou o fuso enviado pelo front) e usá-lo ao converter `listened_date` e ao agrupar por dia/mês. Uma data escolhida pelo usuário deve ser tratada como data local, não como meia-noite UTC.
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

## Achados em outros fluxos

Os itens de API têm teste que falha em `Escutasapi/tests/contract/`. Dados errados e casos de borda.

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
- A nota sai como "10.0 / 5.0". Teste: `test_wrapped_mostra_a_nota_na_escala_de_0_a_10`.
- Com álbum customizado no mês, o id `custom:` vai para o Spotify e dá erro 500. Teste: `test_wrapped_com_album_customizado` (a recusa do Spotify é simulada).
- **Regra da playlist (definida pelo usuário):** a playlist do mês leva a **melhor faixa de cada álbum avaliado**, sem nota de corte, na ordem em que foram avaliados. Hoje a API pega a primeira faixa, e só dos álbuns com nota 4,0 ou mais. Exemplo, com um álbum por dia:

  | Álbum | Notas das faixas | Faixa na playlist |
  |---|---|---|
  | A | 2, 5, 3 | A.2 |
  | B | 5, 1, 2 | B.1 |
  | C | 4, 3, 1 | C.1 |

  Empate: a primeira faixa do álbum entre as empatadas. Faixa ignorada e álbum customizado (que não existe no Spotify) ficam de fora da playlist.

### 23. Casos de borda na API
- `/api/users/<id>` com id que não é UUID dá 500 em vez de 404. Teste: `test_perfil_com_id_que_nao_e_uuid_devolve_404`.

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
- `Escutas/src/views/blog/WriteView.vue`: depois do primeiro salvamento, um post novo continua em `/blog/write` (recarregar abre o editor vazio, com o rascunho salvo na lista), e sair em menos de 1,5 s perde o último trecho digitado.
- `SpotifyService.maybe_refresh_token` grava no log os 10 primeiros caracteres do refresh token.
- `AlbumReview.tracks` não tem `order_by`: a ordem das faixas pode mudar depois de editar notas.
- `Escutas/src/components/layout/SidebarRecentReviews.vue` e `Escutas/src/stores/interaction_store.js` ainda tentam mais de um envelope de resposta.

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
