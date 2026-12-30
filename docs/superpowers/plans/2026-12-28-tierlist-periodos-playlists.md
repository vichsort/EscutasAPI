# Tierlist por período e playlist por tier: plano

**Spec:** `docs/superpowers/specs/2026-12-28-tierlist-periodos-playlists-design.md`

**Arquitetura:** o período é um texto normalizado (`all`, `2026`, `2026-12`, `2026-12-01_2026-12-07`) na URL do front e na tabela nova. A sincronização com o Spotify sai do `WrappedService` para um serviço comum. A tela da tierlist e o calendário usam o mesmo painel.

**Regras gerais:** dias de Brasília; privadas saem antes de escolher a review mais recente do álbum; o Wrapped não muda; o front segue `scripts/check-styles.js`.

## Tarefa 1: período na API

- [x] `tests/unit/test_period_util.py`: formatos, normalização de mês e ano, inválidos
- [x] `tests/integrations/test_reviews_por_periodo_api.py`: pontas inclusivas em Brasília, início depois do fim (400), privadas ocultas ao visitante
- [x] `app/utils/period_util.py`: `parse_period(text) -> Period(key, start, end, label)`, `ValueError` se inválido
- [x] `app/utils/date_util.py`: `in_brasilia_days(column, start, end)`, com pontas opcionais
- [x] `ReviewHistoryQuery` com `start_date` e `end_date`, usados em `ReviewService`

## Tarefa 2: sincronização comum

- [x] `app/models/playlist_record.py`: `PlaylistRecordMixin` com as colunas de playlist
- [x] `app/services/playlist_sync_service.py`: `start`, `finish`, `sync`, tirados do `WrappedService`
- [x] Os testes do Wrapped passam sem alteração

## Tarefa 3: playlist por tier

- [x] `tests/integrations/test_tier_playlists_api.py`: criar, atualizar, renomear, esvaziar, privadas, reavaliação, falha, trava, limite, login
- [x] `tests/contract/test_fluxo_tierlist.py`, e exportar/excluir em `test_fluxo_conta.py`
- [x] Modelo `TierPlaylist`, migração, schemas, `TierPlaylistService`, `SpotifyService.rename_playlist`, rotas e `AccountService`
- [x] Migração sobe, desce e bate com o modelo

## Tarefa 4: front

- [x] `utils/period.js`, `PeriodPicker.vue`, filtro de datas em `useLibrary`
- [x] `TierlistPanel.vue` (PNG, quadro e modal), `TierPlaylistModal.vue`, ícone em `TierlistRow.vue`
- [x] `TierlistView.vue` para o próprio usuário e os outros, rota `user-tierlist`, botão em `UserHeader.vue`
- [x] Seção no fim de `CalendarView.vue`

## Foco da revisão

- Trocar de período depressa: a resposta atrasada não pode aparecer no período errado.
- Álbum que mudou de tier entre duas atualizações: sai de uma playlist e entra na outra.
- `?period=` inválido ou futuro: abre em "Sempre".
- Nome só com espaços: recusado.
- Renomear falha no Spotify: o nome guardado continua o antigo e tentar de novo funciona.
