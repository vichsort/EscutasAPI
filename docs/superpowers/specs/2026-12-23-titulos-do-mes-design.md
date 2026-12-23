# Títulos sorteados do mês

**Por quê:** o Spotify não devolve mais gênero (0 de 70 artistas sincronizados), então todo mês caía em dez moldes de artista ("Vibe X", "Modo X"). O título deve parecer escrito pela própria pessoa.

**Voz:** curta (até 4 palavras, fora o artista), em minúsculas, sincera, sem deboche. Frases escritas à mão, que não supõem o gênero gramatical do artista.

**Abordagens:** ampliar os moldes (continuaria genérico); mostrar os números do mês (vira relatório); **escolhida:** os dados do mês só decidem quais frases podem sair.

**Sorteio:** primeiro o grupo, entre os que combinam com o mês, depois a frase. Não repete a anterior nem passa de 30 caracteres. As frases e os limites ficam em `app/constants.py`; as regras, em `app/utils/title_builder.py`.

**Fora:** a tela, a coluna de gênero no banco e as etiquetas de gênero na página do artista.
