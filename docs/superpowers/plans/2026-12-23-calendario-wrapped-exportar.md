# Plano: calendário com wrapped e exportar

**Spec:** `docs/superpowers/specs/2026-12-23-calendario-wrapped-exportar-design.md`
Execução na própria sessão. Cada repositório fica com a sua mudança.

- [x] **1. API só com a playlist.** Ajustar os testes de wrapped (resposta sem `post_*`, `BlogPost.query.count() == 0`), ver falhar, tirar de `wrapped_service.py` tudo que é do post, com `WrappedUtil`, template, `WrappedResult` e as colunas `post_id` e `post_hash` (migration `e2b7d4c80008`). O teste de disputa de slug passa a usar `POST /api/blog`.
- [x] **2. Ações no calendário.** `components/me/CalendarActions.vue` (mês, ano, calendário) com "Gerar wrapped" e a situação da playlist. Remover `WrappedView.vue` e `WrappedLink.vue`; `/me/wrapped` redireciona.
- [x] **3. Exportar.** `components/me/CalendarExportCard.vue` com `format`: `vertical` (540x960 em escala 2 = 1080x1920) ou `grid` (usa `CalendarMonth`). Só reviews públicas.
- [x] **4. Conferir.** Pytest completo, migration para cima e para baixo, `npm run build` e os dois PNGs no navegador, em tema claro e escuro.

## Casos a conferir
- Troca rápida de mês: a resposta atrasada não pode aparecer sob o mês errado.
- Mês só com privadas: exportar desativado.
- Mês de 6 semanas cabe na vertical.
- Capa ausente e nome de usuário longo não quebram a imagem.
- Mês futuro: os dois botões desativados.
