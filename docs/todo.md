# Escutas: pendências

Só o que falta fazer. O que já foi feito está no histórico do git, na branch `integracao/correcoes` dos dois repositórios (ainda sem merge no `master`).

## Antes de subir para produção

- [ ] Rodar `SHOW timezone` no banco. Se não for UTC, as datas já gravadas precisam de conversão.
- [ ] Subir a API e o front juntos: o formato das respostas mudou.
- [ ] Configurar `REDIS_URL` se houver mais de um worker; sem ela, cada processo tem o próprio cache e o próprio limite de requisições.
- [ ] Configurar `ProxyFix` se a API ficar atrás de proxy; sem ele, todos dividem a mesma cota de login.
- [ ] Se usar PgBouncer, conferir se ele aceita o parâmetro `options` da conexão (`SQLALCHEMY_ENGINE_OPTIONS`, em `config.py`).

## Telas que faltam

Em ordem sugerida. "Já existe" é código pronto que nenhuma tela usa: comece por ele.

### 1. Perfil público

- [ ] Tela `/users/:id`, com os componentes de `components/me/`. Alguns têm texto fixo do dono ("Meu Perfil", "Seu Calendário").
- [ ] Platinas de outro usuário: `/me/platinums` só abre as próprias.
- [ ] Busca de usuários. Já existe: `GET /api/users/search` e `search` em `users_store.js`.
- [ ] Posts de um usuário: falta a rota na API.
- [ ] Ligar ao perfil o nome do autor, que já aparece na review e no post.
- Já existe: as rotas `/api/users/<id>` (perfil, reviews, calendário, platinas, estatísticas e título do mês) aceitam qualquer usuário; o front só as chama com o próprio.

### 2. Página do álbum

- [ ] Rota `GET /api/albums/<spotify_id>/reviews`, com as públicas, as do próprio usuário e a média da comunidade.
- [ ] Tela do álbum. Hoje um álbum só abre em "criar review", e a barra lateral dessa tela ainda diz "virão aqui em breve".

### 3. Explorar

- [ ] Tela com em alta, hall da fama, feed e top avaliadores. Já existe: `explore_store.js` e as rotas `GET /api/explore/trending`, `/hall-of-fame`, `/feed` e `/top-reviewers`.
- [ ] Álbuns aclamados que o usuário ainda não avaliou. Já existe só na API: `GET /api/explore/bubble`.
- [ ] Resolver o nome no menu: "Explorar" hoje é a tela de busca (`/search`).

### 4. Posts públicos

- [ ] Lista de posts da comunidade; `/blog` só mostra os do próprio usuário. Já existe: `GET /api/blog` e `fetchPosts` em `blog_store.js`.
- [ ] Ordenar a lista pela data de publicação; hoje é pela de criação.
- [ ] Abrir `/blog` sem login: a tela busca os posts do usuário, recebe 401 e volta para a home.

### 5. Comentários e votos

- [ ] Bloco dentro de review e de post. Já existe: `interaction_store.js` e as rotas `/api/interactions`.
- [ ] A API precisa dizer qual foi o voto do próprio usuário; hoje só devolve os totais.

### 6. Wrapped

- [ ] Tela para escolher o mês, gerar e abrir o rascunho. Já existe: `wrapped_store.js` e `POST /api/wrapped/generate-monthly`.
- [ ] Gerar de novo o mesmo mês cria outra playlist e outro rascunho.

## Outras funções prontas sem tela

| Função | API | Front |
|---|---|---|
| Sugestões de álbuns para platinar | `GET /api/me/suggestions/platinums` | nada |
| Criar álbum que não está no Spotify | `POST /api/albums/custom` | nada |
| Voto de curadoria | `POST /api/albums/<id>/curate` | `submitCuration`, em `albums_store.js` |
| Progresso de platina de um artista | `GET /api/artists/<id>/progress` | `fetchPlatinumProgress`, em `artists_store.js` |
| Escrever ou gerar o título do mês | `POST /api/me/monthly-title` e `/generate` | `updateMonthlyTitle` e `generateTitle`, em `me_store.js` |
| Mostrar o título do mês | `GET /api/users/<id>/monthly-title` | já é buscado ao abrir o perfil, mas não aparece |

Só no front, sem uso: `search_store.js`, `toggleViewMode` em `preferences_store.js`, `components/review/DraftConflictModal.vue`, `components/review/ReviewsList.vue` e `components/ui/BaseCard.vue`.

## Problemas conhecidos

- [ ] O voto de curadoria não recalcula as platinas na hora; resolver quando houver tela para ele.
- [ ] `VITE_APP_NAME` está no `.env.example` do front, mas nenhum código lê.
