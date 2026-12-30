# Tierlist por período, no perfil e no calendário, com playlist por tier

Data: 2026-12-28. Vale para os dois repositórios: `EscutasAPI` e `Escutas` (front).
Itens com **(proposta)** foram decididos por quem escreveu; os demais vieram da conversa.

## Por quê

Hoje a tierlist completa só aparece como modo da biblioteca. A do mês existe em `/me/tierlist`, mas nenhum
link leva até ela, e não há como ver a dos outros nem ouvir um tier. A pessoa deve abrir a tierlist para ver,
exportar e gerar playlists no mesmo lugar, sem uma tela para cada combinação de pessoa, período e tier.

## Objetivos

1. A biblioteca continua com a tierlist total, como hoje.
2. Um botão "Tierlist" no perfil, no próprio e no dos outros, abre a tela com filtro de período.
3. O calendário mostra a tierlist do mês no fim da página, com as mesmas ações.
4. Na própria tierlist, cada tier vira uma playlist no Spotify. Repetir o mesmo tier e período atualiza a mesma.
5. Exportar em PNG o que está na tela.

## Fora do escopo

- Comparar tierlists (fica para outro chat), tierlist da comunidade e evolução das notas.
- Playlist a partir da tierlist de outra pessoa.
- Atualização automática: a playlist só muda quando a pessoa clica.
- Mudar o Wrapped para quem usa: ele continua igual, com as próprias playlists.

## Abordagens

| | Como é | Troca |
|---|---|---|
| **A. Atualizar a mesma (escolhida)** | O Escutas guarda a playlist de cada tier e período | Exige tabela e sincronização, mas não acumula cópias |
| B. Criar uma nova a cada vez | Nada é guardado | Mais simples, mas enche o Spotify de repetidas |

A foi escolhida porque "Sempre" e o ano atual mudam o tempo todo.

## Como funciona

### Período

| Opção | Na URL (`?period=`) | Nome na tela |
|---|---|---|
| Sempre (inicial) | sem parâmetro | Sempre |
| Ano | `2026` | 2026 |
| Mês | `2026-12` | Dezembro de 2026 |
| Período específico | `2026-12-01_2026-12-07` | 01/12/2026 a 07/12/2026 |

- A semana é um período específico; não há opção própria.
- As datas são dias de Brasília e as duas pontas entram. Vale a data da review, que é a do calendário.
- **(proposta)** O período fica na URL, para o link abrir igual e o voltar do navegador funcionar. Valor inválido vira "Sempre".
- **(proposta)** Um período específico que cobre exatamente um mês ou um ano é tratado como esse mês ou ano, para não gerar duas playlists iguais.
- **(proposta)** Períodos que ainda não começaram não podem ser escolhidos.

### Qual review conta

- Cada álbum aparece uma vez, com a review mais recente **dentro do período**.
- O visitante só recebe reviews públicas, como já acontece.
- No PNG e na playlist, as privadas saem **antes** de escolher a mais recente, como o PNG já faz. Um álbum com uma review privada recente e uma pública antiga entra pela pública, e pode estar em outro tier na tela do dono.

### Tela da tierlist

Rotas: `/me/tierlist` e `/users/:id/tierlist` (a do próprio usuário redireciona para `/me`, como nas outras).

```
← Voltar
Tierlist de Ana
[Sempre] [Ano] [Mês] [Período]     ‹ Dezembro de 2026 ›
[Exportar imagem]
┌─────┬──────────────────────────────
│   ↗ │ ▢ ▢ ▢ ▢ ▢
│  S  │
├─────┼──────────────────────────────
│  A  │ ▢ ▢ ▢
```

- O ícone fica pequeno, no canto superior direito do quadrado do tier. Aparece com o mouse ou o foco do teclado; em telas de toque, fica sempre visível.
- Ele só existe na própria tierlist, em todos os tiers. Não sai no PNG. Em tier sem review pública, o modal explica que não há o que criar; se a playlist já existe, ainda dá para esvaziá-la.
- O PNG também vale na tierlist dos outros, com o nome do dono dela **(proposta)**. Hoje a imagem usa sempre o nome de quem está logado, e isso precisa mudar.
- Período sem reviews mostra um aviso; falha ao carregar mostra "Tentar de novo".

### Calendário

Depois de `CalendarActions`, uma seção "Tierlist do mês" com os dados que o calendário já carregou, sem nova busca. Tem o PNG e, no próprio calendário, as playlists. Não tem seletor: acompanha o mês do calendário. No de outra pessoa, a seção aparece sem playlists.

### Biblioteca

Não ganha nada novo: continua com o formato, os filtros e o PNG de hoje.

### Modal da playlist

```
Playlist do tier S · Dezembro de 2026
Nome  [ S · Dezembro de 2026 - Escutas ]
A melhor faixa de cada álbum. A playlist é pública; reviews privadas ficam de fora.
Abrir no Spotify ↗                    [Fechar] [Atualizar playlist]
```

- Ao abrir, consulta se a playlist já existe. Se existe, mostra o nome guardado, o link e "Atualizar playlist"; se não, "Criar playlist".
- O nome é obrigatório, com até 100 caracteres **(proposta)**. Mudar o nome ao atualizar renomeia a playlist.
- Durante a geração o botão fica bloqueado. Se o Spotify falhar, o modal avisa e tentar de novo continua de onde parou.

### Conteúdo da playlist

- A faixa de maior nota de cada álbum, pela mesma regra do Wrapped (`_best_track_ids`): sem faixas ignoradas, sem álbuns customizados, sem repetir.
- **(proposta)** Na criação, a ordem é da maior nota de álbum para a menor. Nas atualizações, as novas entram no fim.
- Só entra e sai a diferença. O que a pessoa adicionou à mão no Spotify permanece.
- Se foi apagada no Spotify, volta para a biblioteca da pessoa; se não existe mais, é criada outra.
- Se o tier ficou vazio, atualizar esvazia a playlist existente. Sem playlist anterior, a API responde com erro explicando o motivo.
- Uma review que virou privada só sai da playlist quando a pessoa a atualiza, como no Wrapped.

## API

**Reviews por período:** `GET /api/users/<id>/reviews` ganha `start_date` e `end_date` (`aaaa-mm-dd`), opcionais e inclusivos. Início depois do fim é erro. O front junta as páginas, como a biblioteca já faz.

**Playlists:** só do usuário logado; a rota não recebe id de usuário.

- `GET /api/tier-playlists?tier=S&period=2026-12`: situação da playlist, sem consultar o Spotify.
- `POST /api/tier-playlists` com `{tier, period, name}`: cria ou atualiza. Mesmo limite do Wrapped, 5 por minuto.

O `period` aceita os formatos da URL, e `all` para "Sempre". A API valida e normaliza. As respostas trazem `tier`, `period`, `name`, `playlist_url`, `playlist_status`, `is_generating` e `generated_at`. O servidor escolhe as faixas; o front nunca as envia.

**Tabela `tier_playlists`:** `user_id`, `tier`, `period` (texto normalizado), `name`, e as colunas de playlist que `monthly_wrappeds` já tem (`playlist_id`, `playlist_track_ids`, `playlist_status`, `generating_since`, `generated_at`). Única por usuário, tier e período. O Wrapped mantém a tabela dele.

**Sincronização compartilhada:** a trava contra gerações simultâneas e a atualização por diferença saem do `WrappedService` para um serviço usado pelos dois. Renomear é um método novo no `SpotifyService`. O escopo atual, `playlist-modify-public`, já cobre isso: ninguém precisa entrar de novo.

**Conta:** a exportação de dados passa a incluir essas playlists, e excluir a conta apaga os registros. As playlists ficam no Spotify.

## Testes

- **API:** limites do período no fuso de Brasília; normalização de mês e ano; review mais recente no período; privadas fora; criar, atualizar, renomear e esvaziar; playlist apagada; falha no meio e nova tentativa; duas gerações simultâneas; exportar e excluir a conta.
- **Wrapped:** os testes atuais passam sem mudar o que verificam.
- **Front:** não há testes automatizados. Rodar `npm run build` e conferir no navegador o próprio perfil, o de outra pessoa, o calendário, a biblioteca, o PNG e uma tela de toque.

## Ordem de entrega

1. Período na API, tela nova e botão no perfil
2. Seção no calendário
3. Sincronização compartilhada, tabela, rotas e modal da playlist

## Livre para quem implementar

Nomes de componentes, visual do seletor de período dentro do estilo atual e divisão interna do serviço de sincronização.
