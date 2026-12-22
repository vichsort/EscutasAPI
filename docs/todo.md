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
| 5 | 4, 10 e P3 | feita |
| Fora do plano atual | 7 | |

## Como trabalhar

- **Testes da API:** os testes apagam as tabelas do banco que usam, por isso só rodam com `TEST_DATABASE_URL`, num Postgres descartável:

  ```bash
  docker run -d --rm --name escutas-test-pg -e POSTGRES_PASSWORD=t -e POSTGRES_DB=escutas_test -p 55432:5432 postgres:16-alpine
  cd Escutasapi
  TEST_DATABASE_URL=postgresql://postgres:t@localhost:55432/escutas_test python -m pytest -q
  docker stop escutas-test-pg
  ```
- **Estado da integração depois da onda 5:** 457 testes passam e 0 falham.
- **Estado entre testes:** o cache e os limites de requisição persistem entre testes do mesmo processo. Use `cache.clear()` e `limiter.enabled = False` quando atrapalharem.
- **Front:** não tem testes; valide com `npx vite build` em `Escutas/`.
- **Bugs:** primeiro o teste que falha, depois a correção. Não altere teste de contrato para fazê-lo passar.
- **Dia e mês:** são sempre os de Brasília, para todos os usuários; o banco grava em UTC. Use `Escutasapi/app/utils/date_util.py` na API e `Escutas/src/utils/formatters.js` no front, nunca `date.today()` nem `extract` direto. Em teste, grave a review ao meio-dia: meia-noite UTC ainda é o dia anterior em Brasília.
- **Formato das respostas:** datas em ISO 8601 com fuso (`UtcDatetime`, em `Escutasapi/app/serialization.py`); ids sempre como `spotify_artist_id` e `spotify_album_id`; parâmetro desconhecido devolve 400; todo id que a API devolve ela aceita de volta. Ao mudar o formato de algo guardado em cache, troque a versão em `CACHE_KEY_PREFIX` (`Escutasapi/config.py`).
- **Branches e commits:** uma branch por assunto (`fix/<assunto>` ou `feat/<assunto>`); commits de uma linha, conventional commits, sem corpo e sem `Co-Authored-By`.

---

## P1: funcionalidade prometida que não funciona

### 7. Não existe como ver as avaliações de um álbum
- Nenhum endpoint lista reviews por álbum, nem do próprio usuário nem da comunidade (públicas).
- `Escutas/src/components/albums/AlbumDetailsSidebar.vue` ainda mostra "Mais informações sobre o artista e outras métricas virão aqui em breve...".
- **Sugestão:** `GET /api/albums/<spotify_id>/reviews` (só públicas, paginado, mais as do próprio usuário mesmo se privadas), com média da comunidade; exibir na sidebar e/ou numa página do álbum.
- **Pronto quando:** dá para ver, a partir de um álbum, as próprias reviews dele e as públicas da comunidade.

---

## P3: menores

- Voto de curadoria não reavalia as platinas na hora: a medalha só muda quando a pessoa abre a página do artista ou cria ou apaga uma review dele. Resolver quando houver tela para o voto.
- Álbum com mais de um disco: o número do disco não é gravado (precisa de coluna nova). As faixas aparecem intercaladas (1, 1, 2, 2), e o empate do wrapped pode escolher a faixa errada.
- A biblioteca e as "Recentes" da barra lateral usam a mesma lista (`currentReviews` em `Escutas/src/stores/users_store.js`): filtrar a biblioteca troca as recentes.
- "Ouvindo agora" continua com esse título quando a música está pausada; a API já manda `is_playing`.
- As sugestões da home ficam 10 minutos em cache e não tiram os álbuns já avaliados.
- Editor do blog: sair de um post novo sem título perde o texto sem aviso (a API exige título), e fechar ou recarregar a aba em menos de 1,5 s perde o último trecho.
- Editor do blog: sair da edição de um post já publicado com alterações não salvas perde o texto sem aviso (falta um "quer sair sem salvar?").
- Platina (`Escutasapi/app/services/artist_service.py`): quando um álbum novo do artista entra no banco, a medalha pode sumir por até 1 h e voltar com outra data de conquista.
- HTML dos posts (`Escutasapi/app/utils/html_util.py`): a limpeza aceita qualquer `class`, então um link pode cobrir a tela inteira. Não executa script.
- `VITE_APP_NAME` está em `Escutas/.env.example`, mas nenhum código lê.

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
- Fazer backup antes do `flask db upgrade`: a limpeza do HTML dos posts antigos não tem volta. Subir API e front juntos, porque o formato das respostas mudou.
- Conferir `SHOW timezone` no banco. A API agora força UTC em cada conexão, mas linhas gravadas antes num banco em outro fuso continuam em hora local e precisam de conversão.
- Se usar PgBouncer, conferir se ele aceita o parâmetro `options` da conexão (`SQLALCHEMY_ENGINE_OPTIONS`, em `Escutasapi/config.py`).
- Configurar `ProxyFix` se a API estiver atrás de proxy. Sem ele, todos os usuários dividem a mesma cota de login.

## Feito

- [x] **1.** Limite global de requisições trocado por limites nas rotas sensíveis (`c7d2e6e`). A parte do front foi o item 10.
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
- [x] **4.** Calendário, streak, estatísticas, título do mês, wrapped e telas usam o dia de Brasília (`1673b5e`; front `6fe5379`).
- [x] **10.** Menção `@` espera 300 ms e descarta busca antiga; 429 mostra um aviso só, tratado no `api_service.js`; título curto explica o erro (front `0a79771`, `b08dcc1`, `d028c2c`).
- [x] **P3, API.** Token vencido não bloqueia review pública; tokens do Spotify fora do log; ordem das faixas estável; wrapped sem link quando a playlist falha (`52829ad`, `df092b8`, `4c648fb`, `7172236`, `ba536b7`).
- [x] **P3, front.** Nota na biblioteca em lista, "Ouvindo agora" a cada 30 s, aviso após publicar review, clique no artista na busca, tela de review sem dados de faixa, editor do blog com URL de edição e gravação ao sair, README (`f7dcb60` a `4bf3cf0`).
- [x] **Revisão geral.** Conexão com o banco sempre em UTC (`4d0ef01`); falha temporária do Spotify devolve 503 e não desloga ninguém (`09b4fc8`).
