# Escutas: pendências

O que falta fazer. O que já foi feito está no histórico do git, na branch `integracao/correcoes` dos dois repositórios (ainda sem merge no `master`).

## Antes de subir para produção

- [x] Testar no navegador com a API ligada: editor do blog (criar, sair, voltar, publicar), menção `@`, calendário e "Ouvindo agora".
- [ ] Fazer backup do banco antes do `flask db upgrade`: a limpeza do HTML dos posts antigos não tem volta.
- [ ] Rodar `SHOW timezone` no banco. Se não for UTC, as datas já gravadas precisam de conversão.
- [ ] Subir a API e o front juntos: o formato das respostas mudou.
- [ ] Configurar `REDIS_URL` se houver mais de um worker; sem ela, cada processo tem o próprio cache e o próprio limite de requisições.
- [ ] Configurar `ProxyFix` se a API ficar atrás de proxy; sem ele, todos dividem a mesma cota de login.
- [ ] Se usar PgBouncer, conferir se ele aceita o parâmetro `options` da conexão (`SQLALCHEMY_ENGINE_OPTIONS`, em `config.py`).

## Funcionalidade que falta

- [ ] **Ver as avaliações de um álbum** (antigo item 7). Nenhuma rota lista as reviews de um álbum, e a barra lateral dele ainda diz "virão aqui em breve". Sugestão: `GET /api/albums/<spotify_id>/reviews`, com as públicas, as do próprio usuário e a média da comunidade.

## Problemas conhecidos

**Perda de texto no editor do blog**
- [x] Sair de um post novo sem título perde o texto sem aviso.
- [x] Sair da edição de um post publicado sem salvar perde o texto sem aviso.
- [x] Fechar ou recarregar a aba em menos de 1,5 s perde o último trecho.

**Menores**
- [x] A medalha de platina pode sumir por até 1 h, e voltar com outra data, quando um álbum novo do artista entra no banco (`app/services/artist_service.py`).
- [x] Filtrar a biblioteca troca também as "Recentes" da barra lateral: as duas usam `currentReviews`.
- [x] "Ouvindo agora" mantém esse título com a música pausada; a API já manda `is_playing`.
- [x] As sugestões da home não tiram álbuns já avaliados e ficam 10 minutos em cache.
- [x] Álbum com mais de um disco: as faixas saem intercaladas (1, 1, 2, 2) e o wrapped pode desempatar errado. Precisa de coluna nova para o número do disco.
- [x] O HTML dos posts aceita qualquer `class`, então um link pode cobrir a tela inteira (`app/utils/html_util.py`). Não executa script.
- [ ] O voto de curadoria não recalcula as platinas na hora; resolver quando houver tela para ele.
- [ ] `VITE_APP_NAME` está no `.env.example` do front, mas nenhum código lê.

## Código pronto que ninguém chama

Levantado em 22/12/2026, comparando as rotas da API com `Escutas/src`. Fica tudo como está; ao criar uma dessas telas, comece pelo que já existe.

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

## Rodar os testes da API

Eles apagam as tabelas do banco que usam, por isso só rodam com `TEST_DATABASE_URL`, num Postgres descartável:

```bash
docker run -d --rm --name escutas-test-pg -e POSTGRES_PASSWORD=t -e POSTGRES_DB=escutas_test -p 55432:5432 postgres:16-alpine
TEST_DATABASE_URL=postgresql://postgres:t@localhost:55432/escutas_test python -m pytest -q
docker stop escutas-test-pg
```
