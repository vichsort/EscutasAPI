# Compatibilidade no perfil: plano

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Objetivo:** mostrar, no perfil de outra pessoa, o percentual de compatibilidade e "o que nos une".

**Spec:** `docs/superpowers/specs/2026-12-28-compatibilidade-perfil-design.md`

**Arquitetura:** um serviço novo na API acha os álbuns em comum e faz a conta, lendo só o banco. Uma rota em `users.py` entrega o resultado. No front, o `users_store` busca e um componente novo mostra a linha em `ProfileView.vue`.

**Tecnologias:** Flask, SQLAlchemy, Pydantic e pytest; Vue 3, Pinia e Tailwind. Nenhuma dependência nova.

## Regras gerais

- `percentual = 100 × (1 − diferença média ÷ 4)`, no mínimo 0, em inteiro.
- Só reviews públicas dos dois lados, e a mais recente de cada pessoa por álbum.
- "O que nos une" só com diferença de até 1 ponto.
- Sem migração. O front segue `scripts/check-styles.js`.
- Os testes da API exigem `TEST_DATABASE_URL` com um Postgres descartável (ver README).
- Commits só quando o usuário pedir: um por repositório, em uma linha e sem atribuição.

## Foco da revisão

Cada item tem um teste ou uma conferência na tarefa indicada.

- Notas 9.2 e 8.2: a conta em ponto flutuante passa de 1, mas a diferença é 1 e o álbum une (tarefa 1).
- Nota 0.0 é uma nota válida, não uma ausência (tarefa 1 e tarefa 2).
- Review de álbum personalizado ou sem linha em `albums`: não quebra, e compara pelo id (tarefa 1).
- Review privada mais recente e pública antiga: vale a pública (tarefa 1).
- Trocar depressa de um perfil para outro: a resposta atrasada não aparece na pessoa errada (tarefa 2).

## Tarefa 1: API

**Arquivos**
- Criar: `app/services/compatibility_service.py`, `tests/integrations/test_compatibilidade_api.py`
- Alterar: `app/constants.py`, `app/schemas/user.py`, `app/schemas/__init__.py`, `app/services/__init__.py`, `app/api/users.py`, `tests/contract/test_fluxo_perfil.py`

**Interfaces**
- `COMPATIBILITY_ZERO_DIFF = 4` e `COMPATIBILITY_CLOSE_DIFF = 1` em `constants.py`
- `CompatibilityService.common_reviews(user_id, other_id) -> list[tuple[AlbumReview, AlbumReview]]`: pares (minha, da outra pessoa). O x1 de notas poderá reaproveitar.
- `CompatibilityService.get_compatibility(user_id, other_id) -> CompatibilityOutput | None`
- `CompatibilityOutput(percentage: int, common_albums: int, closest: ClosestAlbum | None)`
- `ClosestAlbum(review_id: UUID4, album_name: str, cover_url: str | None, my_score: float, their_score: float)`, com nome, capa e id da review da outra pessoa
- `GET /api/users/<user_param>/compatibility`

**Passos**
- [x] Escrever os testes de integração. As notas estão na ordem (minha, da outra pessoa):

| Teste | Cenário | Esperado |
|---|---|---|
| `test_percentual_pela_diferenca_media` | (9, 9) e (8, 6) | `percentage` 75, `common_albums` 2 |
| `test_notas_iguais_dao_100` | (0.0, 0.0) | 100, e `closest` com as notas 0.0 |
| `test_diferenca_de_4_ou_mais_da_0` | (10, 3) | 0, `closest` nulo |
| `test_limite_de_um_ponto` | (9.2, 8.2); depois (9.2, 8.1) | `closest` presente; depois nulo |
| `test_empate_fica_com_a_maior_soma` | (6, 6) e (9, 9) | `closest` é o de 9 |
| `test_segundo_empate_fica_com_a_review_mais_recente_dela` | dois (9, 9) em dias diferentes | o mais recente da outra pessoa |
| `test_privadas_ficam_de_fora` | privada minha; depois, privada dela | `data` nulo nos dois casos |
| `test_privada_recente_nao_esconde_a_publica_antiga` | dela: pública 9 antiga, privada 2 recente; minha: 9 | 100 |
| `test_vale_a_review_mais_recente` | minha: 2 antiga, 9 recente; dela: 9 | 100, `common_albums` 1 |
| `test_deluxe_e_normal_sao_o_mesmo_album` | ids diferentes, mesmo artista e `clean_name`, canônicos | `common_albums` 1 |
| `test_mais_recente_vale_entre_edicoes` | minha: normal 2 antiga, deluxe 9 recente; dela: normal 9 | 100, `common_albums` 1 |
| `test_nao_canonico_so_casa_pelo_id` | "X (Live)" e "X", mesmo `clean_name`; depois, o mesmo id ao vivo | nulo; depois, 1 em comum |
| `test_mesmo_nome_de_artistas_diferentes` | mesmo `clean_name`, artistas diferentes | nulo |
| `test_album_sem_linha_no_banco` | mesmo id, sem `Album` | 1 em comum |
| `test_os_dois_veem_o_mesmo_percentual` | consulta dos dois lados | mesmo `percentage`, `my_score` e `their_score` trocados |
| `test_sem_album_em_comum`, `test_proprio_perfil` | também com `me` | 200 e `data` nulo |
| `test_usuario_inexistente`, `test_exige_login` | UUID sem usuário; sem token | 404; 401 |

- [x] Escrever o teste de contrato `test_compatibilidade` em `test_fluxo_perfil.py`, com os campos e tipos do JSON da spec
- [x] Rodar `python -m pytest tests/integrations/test_compatibilidade_api.py tests/contract/test_fluxo_perfil.py`: os novos falham com 404
- [x] Criar constantes, schemas, serviço e rota. A chave do álbum é `(artist_spotify_id, clean_name)` quando a linha em `albums` é canônica e tem artista; senão, é o `spotify_album_id`. A escolha da mais recente vem depois de agrupar pela chave. As diferenças são arredondadas para uma casa antes de comparar. Reviews sem média ficam de fora.
- [x] Rodar `python -m pytest`: tudo passa

## Tarefa 2: front

**Arquivos**
- Criar: `src/components/users/UserCompatibility.vue`
- Alterar: `src/services/user_service.js`, `src/stores/users_store.js`, `src/views/users/ProfileView.vue`

**Interfaces**
- Usa: `GET /users/<id>/compatibility`, da tarefa 1
- `userService.getCompatibility(userParam)`
- No store: `currentCompatibility` e `fetchCompatibility(userParam)`. `switchProfile` limpa o valor, a resposta de outra pessoa é descartada e um erro deixa nulo.
- Props de `UserCompatibility`: `profile` (a outra pessoa) e `compatibility`

**Passos**
- [x] Criar o método no serviço e no store. `ProfileView` o chama junto de `fetchFullDashboard`, que não muda, para `/me` não fazer a busca
- [x] Criar o componente e colocá-lo logo abaixo do `UserHeader`, com `v-if="userStore.currentCompatibility"`
  - Fotos com `getUserAvatar`: a da outra pessoa à esquerda, e a de quem vê (`authStore.user`) por cima, à direita
  - Textos: `82% compatíveis`, `em 7 álbuns em comum` (ou `em 1 álbum em comum`), `O que nos une`, `você 9.2 · Bia 9.1`. O nome vem de `getUserName`, e as notas saem com uma casa
  - "O que nos une" só com `closest`. O bloco inteiro é um `RouterLink` para `review-details`. Nome longo é cortado com reticências; sem capa, usa a mesma imagem de `ReviewCard.vue`
  - No celular, "O que nos une" fica abaixo do percentual
- [x] Rodar `npm run build`: estilos conferidos e build sem erro
- [x] Rodar `python -m pytest tests/contract/test_rotas_do_front.py` na API: a rota nova é encontrada
- [x] Conferir no navegador, com dados de teste: com e sem `closest`, sem álbum em comum, nota 0.0, nome longo, tema claro e escuro, tela larga e celular, clique que abre a review, troca rápida de perfil, busca com erro e `/me` sem a linha
