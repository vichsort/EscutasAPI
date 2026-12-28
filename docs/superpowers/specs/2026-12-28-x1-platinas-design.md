# X1 de platinas

Data: 2026-12-28. Vale para os dois repositórios: `EscutasAPI` e `Escutas` (front).
Itens com **(proposta)** foram decididos por quem escreveu; os demais vieram da conversa.

## Por quê

O mesmo jogo do x1 de notas, com um artista no lugar do álbum: dizer quem chegou mais perto de platinar.

## Fora do escopo

- Mudanças no jogo do x1 de notas, "esse ou aquele" e a compatibilidade no perfil.
- Misturar notas e platinas na mesma partida.
- Histórico, recorde e placar.
- Sincronizar discografia durante o jogo.

## Abordagens

| | Como é | Troca |
|---|---|---|
| **A. Rota própria, no molde do x1 de notas (escolhida)** | A API sorteia e manda os artistas com os dois valores; o front confere | As respostas aparecem nas ferramentas do navegador, como no de notas |
| B. Mesma rota, com um parâmetro de tipo | `score-duel` passaria a servir os dois | Dois formatos de resposta na mesma rota, e mexe no que já funciona |
| C. Sincronizar os artistas que faltam ao sortear | Mais artistas entram | Início lento e gasto de cota do Spotify |

## Entrada

- O botão "X1" do perfil dos outros vira um dropdown (`BaseDropdown`) com "Notas" e "Platinas".
- A opção sem conteúdo fica desativada. Sem conteúdo nas duas, o botão não aparece.
- O botão passa a aparecer também para quem tem só artistas em comum, sem álbum em comum.
- **(proposta)** "Notas" continua valendo pela compatibilidade não nula. Para "Platinas", o perfil chama a rota abaixo e vê se a lista tem algo. Se a chamada falhar, a opção fica desativada.

## Partida

- Entra o artista em que os dois têm review **pública** de algum disco que conta para a platina. Não precisa ser o mesmo disco.
- Artista com `discography_synced_at` nulo fica fora: o total de discos dele pode estar incompleto. Ele passa a entrar depois que a discografia é sincronizada, ao abrir a página do artista ou pelas sugestões "Para platinar".
- Até 10 artistas sorteados, sem repetir (`DUEL_MAX_ROUNDS`). Com menos, entram todos.
- Pergunta: "Quem chegou mais perto de platinar?". Quem joga à esquerda, a outra pessoa à direita e a foto redonda e o nome do artista no meio.
- O valor é a quantidade de discos concluídos, mostrada como "3/8". O total é o mesmo para os dois, então `=` é a mesma quantidade, inclusive quando os dois platinaram.
- A contagem é a da página do artista (`ArtistService.get_progress_stats`): edições do mesmo disco contam uma vez, os votos da comunidade valem e as reviews **privadas contam**.
- O resto é igual ao x1 de notas: valores escondidos até o palpite, "Acertou" ou "Errou", resultado com a lista dos artistas, os dois valores e o palpite, "Jogar de novo" e confirmação ao sair no meio.
- **(proposta)** Sem artista para jogar, ao abrir o endereço direto: "Vocês ainda não têm artistas em comum para este x1."

### Privadas: consequência aceita

O x1 é o primeiro lugar a mostrar o progresso parcial de outra pessoa. Pela diferença entre o número e as reviews públicas, dá para deduzir que existe uma privada, mas o jogo não diz qual. Em troca, o número bate com a medalha. Um artista em que alguém só tem reviews privadas não entra.

## API

**(proposta)** `GET /api/users/<id>/platinum-duel`, com login. Não há tabela nova nem migração, e a rota não chama o Spotify.

```json
[{ "artist_name": "...", "artist_image_url": "...", "total_required": 8, "my_completed": 3, "their_completed": 5 }]
```

- `artist_image_url` pode ser nulo.
- Lista vazia sem artista em comum ou no próprio perfil. Usuário que não existe: 404.
- O sorteio fica no `DuelService`, com as consultas em lote, sem uma por artista.

## Front

- **(proposta)** Tela nova em `/users/:id/platinum-duel`, reaproveitando `DuelGame.vue`. Os componentes do jogo ganham só a opção de imagem redonda (`roundImage`) e, no `DuelPlayer.vue`, no celular, valores longos como "10/12" usam letra menor, para não invadir a foto do artista.
- **(proposta)** O que `ScoreDuelView.vue` tem de comum (carregar, erro, vazio, sair no meio, jogar de novo) sai para um componente usado pelas duas telas. O x1 de notas continua igual para quem joga.

## Testes

- API: conteúdo da rodada, limite de 10 sem repetir, disco diferente do mesmo artista, privada que conta no valor mas não faz o artista entrar, discografia não sincronizada, disco que não conta para a platina, voto da comunidade, edições, os dois platinados, próprio perfil, 404 e 401.
- Contrato: o formato que o front lê.
- Front, no navegador, em tela larga e no celular: partida inteira de platinas, as combinações do dropdown e uma partida de notas, para confirmar que nada mudou.
