# Calendário: gerar wrapped e exportar

**Objetivo:** juntar no calendário as ações do mês: criar a playlist (wrapped) e baixar uma imagem para postar.

## Decidido
- Dois botões abaixo do próprio calendário (não no dos outros), para o mês aberto: "Gerar wrapped" e "Exportar".
- O wrapped só cria ou atualiza a playlist no Spotify. Não cria mais rascunho no blog.
- Exportar tem dois formatos: vertical, para o Instagram, e a grade como está hoje.
- Reviews privadas ficam fora da imagem e da playlist.
- Vertical em 1080x1920. Dia com mais de um álbum mostra a capa de maior nota.
- Saem a tela `/me/wrapped` e os atalhos; o endereço antigo leva ao calendário.
- Migration remove `post_id` e `post_hash` de `monthly_wrappeds`. Os posts já gerados continuam no blog.
- Testes que tratam só do rascunho saem; os demais são ajustados.

## Abordagens
- **Cards próprios para a imagem, com o gerador do card de review (escolhida):** resultado igual em qualquer aparelho e sem reviews privadas.
- Capturar o calendário da tela: menos código, mas leva as privadas e muda com o tamanho da tela.
- Gerar a imagem na API: exigiria outra ferramenta de desenho e repetiria o visual do front.

## Fora do escopo
Exportar o calendário de outra pessoa, publicar direto no Instagram e mudar o calendário em si.
