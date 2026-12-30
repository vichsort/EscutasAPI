# Compatibilidade no perfil de outra pessoa

Data: 2026-12-28. Vale para os dois repositórios: `EscutasAPI` e `Escutas` (front).
Itens com **(proposta)** foram decididos por quem escreveu; os demais vieram da conversa.

## Por quê

Ao abrir o perfil de alguém, a pessoa quer descobrir o quanto os dois são parecidos nas notas, e qual álbum os une.

## Fora do escopo

- Os três jogos de x1 (esse ou aquele, notas, platinas) e a comparação de tierlists: cada um em outro chat.
- Platinas no percentual.

## Abordagens

| | Como é | Troca |
|---|---|---|
| A. Diferença simples | 1 ponto de diferença média tira 10% | Quase todo mundo ficaria acima de 80% |
| **B. Diferença com mais peso (escolhida)** | 1 ponto tira 25%; 4 ou mais dá 0% | O 4 pode precisar de ajuste |
| C. Notas + gosto | Soma álbuns e artistas em comum | Quem avaliou pouco ficaria sempre com percentual baixo |

## O cálculo

- `percentual = 100 × (1 − diferença média ÷ 4)`, no mínimo 0, arredondado para inteiro. A diferença média é a dos álbuns em comum. O 4 fica em `constants.py`.
- Só entram reviews públicas, dos dois lados: os dois veem o mesmo percentual.
- De cada pessoa, vale a review mais recente do álbum, qualquer que seja a edição.
- Edições diferentes são o mesmo álbum. **(proposta)** Isso vale para álbuns de estúdio (`is_canonical`) do mesmo artista e com o mesmo `clean_name`, como na platina. Ao vivo, single, EP e coletânea só contam como iguais com o mesmo id: "X (Live)" não é "X".
- **(proposta)** Os votos da curadoria não interferem aqui.

## O que nos une

- É o álbum em comum com a menor diferença entre as notas, desde que ela seja de até 1 ponto.
- Empate: o de maior soma das duas notas. **(proposta)** Se ainda empatar, a review mais recente da outra pessoa.
- O clique leva à review da outra pessoa.

## Tela

Uma linha logo abaixo do cabeçalho, só no perfil dos outros:

```
 (Bia)(Você)   82% compatíveis                O que nos une
               em 7 álbuns em comum           [capa] From Mars to Sirius  →
                                              você 9.2 · Bia 9.1
```

- A foto de quem está vendo fica sobreposta à da outra pessoa.
- Sem álbum em comum, a linha não aparece.
- Com álbuns em comum, mas sem nenhum a até 1 ponto, aparece só o percentual.
- **(proposta)** Com um só, o texto é "em 1 álbum em comum". No celular, "O que nos une" desce para baixo do percentual.
- **(proposta)** Enquanto carrega, ou se a busca falhar, a linha não aparece, e o resto do perfil continua normal.

## API

**(proposta)** `GET /api/users/<id>/compatibility`, com login. Não há tabela nova nem migração.

```json
{
  "percentage": 82,
  "common_albums": 7,
  "closest": {
    "review_id": "...", "album_name": "...", "cover_url": "...",
    "my_score": 9.2, "their_score": 9.1
  }
}
```

- `data` é nulo sem álbum em comum ou se o perfil for o próprio. `closest` é nulo sem álbum a até 1 ponto.
- Usuário que não existe: 404.

## Testes

- API: percentual, privadas dos dois lados, review repetida, edições, ao vivo contra estúdio, limite de 1 ponto, desempate, sem álbum em comum, próprio perfil e 404.
- Contrato: o formato da resposta que o front lê.
- Front: conferir a linha no navegador, em tela larga e no celular, e trocando de um perfil para outro.
