# X1 de notas

Data: 2026-12-28. Vale para os dois repositórios: `EscutasAPI` e `Escutas` (front).
Itens com **(proposta)** foram decididos por quem escreveu; os demais vieram da conversa.

## Por quê

Jogar contra outra pessoa com os álbuns que os dois avaliaram: dizer quem deu a maior nota e, no final, ver quantos acertou.

## Fora do escopo

- X1 de platinas e "esse ou aquele", cada um em outro chat. A tela fica pronta para o de platinas.
- Misturar notas e platinas na mesma partida: as perguntas são diferentes.
- Histórico, recorde e placar.

## Abordagens

| | Como é | Troca |
|---|---|---|
| **A. O front confere (escolhida)** | A API sorteia e manda os álbuns com as notas | As respostas aparecem nas ferramentas do navegador, mas são notas já públicas |
| B. A API confere | Cada palpite vai para a API | Espera a cada clique e exige guardar a partida |
| C. A com histórico | Salva cada resultado | Tabela nova e migração |

## Entrada

- Botão "X1" no cabeçalho do perfil, ao lado de "Tierlist", só no perfil dos outros.
- Só aparece com álbum em comum, que é quando a compatibilidade não é nula.
- Quando o x1 de platinas existir, vira um dropdown (`BaseDropdown`) com "Notas" e "Platinas"; a opção sem conteúdo fica desativada.

## Partida

- Álbuns: os de `CompatibilityService.common_reviews`. Só reviews públicas dos dois lados, a mais recente de cada um, com edições de estúdio contando como o mesmo álbum.
- Até 10 álbuns sorteados, sem repetir. Com menos em comum, entram todos.
- Quem joga fica à esquerda, a outra pessoa à direita e o álbum no meio. `>`: a nota de quem joga é maior; `<`: a da outra pessoa; `=`: notas idênticas, com uma casa.
- As duas notas ficam escondidas até o palpite. Depois aparecem, com "Acertou" ou "Errou" e o botão "Próximo".
- O álbum de "O que nos une" continua no jogo, mesmo com as notas à vista no perfil.
- No final: "Você acertou 7 de 10", a lista dos álbuns com as duas notas e o palpite, e "Jogar de novo", que sorteia outra vez.
- **(proposta)** Nome e capa são os da review de quem joga.
- Sair entre o primeiro palpite e o resultado pede confirmação, e a partida é descartada. Antes ou depois disso, sai direto.

## API

**(proposta)** `GET /api/users/<id>/score-duel`, com login. Não há tabela nova nem migração.

```json
[{ "album_name": "...", "artist_name": "...", "cover_url": "...", "my_score": 9.2, "their_score": 9.1 }]
```

- Lista vazia sem álbum em comum ou no próprio perfil. Usuário que não existe: 404.

## Reaproveitar no x1 de platinas

`components/duel/DuelGame.vue` não sabe o que é álbum ou nota. Recebe a pergunta, as duas pessoas e as rodadas `{ image, title, subtitle, left, right }`, em que cada lado é `{ value, label }`: `value` decide a resposta e `label` é o texto mostrado.

## Testes

- API: conteúdo da rodada, limite de 10 sem repetir, sorteio, privadas, edições, sem álbum em comum, próprio perfil, 404 e 401.
- Contrato: o formato que o front lê.
- Front: partida inteira no navegador, em tela larga e no celular.
