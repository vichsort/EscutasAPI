# Escutas API

![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)
![Python](https://img.shields.io/badge/Testing-Pytest-blue.svg)
![Flask](https://img.shields.io/badge/Flask-3.0-black.svg)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0-orange.svg)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-18-blue.svg)
![Redis](https://img.shields.io/badge/Redis-Cloud-red.svg)

Backend robusto para uma rede social de avaliação de álbuns musicais ("Letterboxd para Música").
Construído com **Flask**, **PostgreSQL** e **Spotify API**, focado em Clean Architecture, performance e escalabilidade.

## Tecnologias

* **Core:** Python 3.10+, Flask, SQLAlchemy.
* **Banco de Dados:** PostgreSQL (com índices otimizados).
* **Autenticação:** OAuth2 (Spotify) + Session Cookies.
* **Validação:** Pydantic (Schemas).
* **Cache:** Redis (ou SimpleCache em dev).
* **Integração:** Spotipy.

---

## Pré-requisitos

Antes de começar, certifique-se de ter instalado:

* [Python 3.11+](https://www.python.org/)
* [PostgreSQL](https://www.postgresql.org/)
* [Redis](https://redis.io/) (Opcional, mas recomendado para performance)

---

## Instalação e Configuração

### 1. Clone e Ambiente Virtual

```bash
# Clone o repositório
git clone https://github.com/seu-usuario/escutas-api.git
cd escutas-api

# Crie e ative o ambiente virtual
python -m venv venv

# Windows
venv\Scripts\activate
# Linux/Mac
source venv/bin/activate

# Instale as dependências
pip install -r requirements.txt

```

### 2. Configuração do Spotify Developer

Para que o login funcione, você precisa criar um app no Spotify:

1. Acesse o [Spotify Developer Dashboard](https://developer.spotify.com/dashboard/).
2. Crie um novo App.
3. Anote o **Client ID** e o **Client Secret**.
4. Nas configurações do App ("Edit Settings"), adicione a Redirect URI do front: `http://127.0.0.1:5173/auth/callback`.
5. Em "User Management", adicione o nome e o e-mail do Spotify de cada pessoa que vai usar o app (até 5, além do dono).



### 3. Variáveis de Ambiente (.env)

Crie um arquivo `.env` na raiz do projeto (use o `.env.example` como base):

```ini
# --- Configurações do App ---
FLASK_APP=run.py
FLASK_CONFIG=development
JWT_SECRET_KEY="uma-chave-aleatoria-com-32-caracteres-ou-mais"

# --- Banco de Dados ---
# Formato: postgresql://usuario:senha@host:porta/nome_banco
DATABASE_URL="postgresql://postgres:suasenha@localhost:5432/escutas"

# --- Spotify Integration ---
SPOTIFY_CLIENT_ID="cole_seu_client_id_aqui"
SPOTIFY_CLIENT_SECRET="cole_seu_client_secret_aqui"
# A mesma VITE_REDIRECT_URL do front
SPOTIFY_REDIRECT_URI="http://127.0.0.1:5173/auth/callback"

# --- Cache (Opcional) ---
# Se não definido, usa memória RAM simples
# REDIS_URL="redis://localhost:6379/0"

# --- Produção (Opcional) ---
# TRUSTED_PROXY_COUNT=1
# TRUST_X_REAL_IP=true
# DATABASE_DISABLE_OPTIONS=true

```

As três últimas dependem de onde a API roda:

* **`TRUSTED_PROXY_COUNT`** (padrão `0`): quantos proxies ficam na frente da API. O limite de tentativas de login é por IP; sem isto, atrás de um proxy todos dividem a mesma cota. Use o número exato: com um valor maior que o real, qualquer um forja o próprio IP no `X-Forwarded-For`. Com `0`, esse cabeçalho é ignorado.
* **`TRUST_X_REAL_IP`** (padrão desligado): usa o `X-Real-IP` como IP de quem chama, no lugar da opção anterior. É a indicada no Railway. Não ligue sem um proxy que defina esse cabeçalho: qualquer um forjaria o próprio IP.
* **`DATABASE_DISABLE_OPTIONS`** (padrão desligado): ligue se o PgBouncer recusar a conexão com `unsupported startup parameter: options`. O fuso UTC, que ia nesse parâmetro, passa a ser definido em cada transação.

---

## Banco de Dados

O projeto usa **Flask-Migrate** (Alembic) para versionamento do banco.

```bash
# 1. Crie o banco de dados no Postgres (caso não exista)
createdb escutas

# 2. Gere as tabelas e índices
flask db upgrade

# (Opcional) Se fizer alterações nos Models no futuro:
# flask db migrate -m "Descrição da mudança"
# flask db upgrade

```

---

## ▶️ Rodando o Projeto

Com tudo configurado:

```bash
python run.py

```

O servidor estará rodando em `http://127.0.0.1:5000`.

### Testando o Fluxo

Rode também o front e clique em "Entrar": o Spotify devolve a pessoa para o front, que termina o login em `/api/auth/callback`.

---

## Publicando no Railway com o Neon

**API** (um serviço, com a pasta deste repositório):

* Start command: `gunicorn "app:create_app('production')" --workers 1 --threads 8 --timeout 120`. O gunicorn usa a `PORT` do Railway.
* Pre-deploy command: `flask --app run.py db upgrade`
* Variáveis:

| Variável | Valor |
|---|---|
| `DATABASE_URL` | A conexão **direta** do Neon (sem `-pooler` no endereço), que é a indicada para as migrações |
| `DATABASE_DISABLE_OPTIONS` | `true` |
| `TRUST_X_REAL_IP` | `true` |
| `JWT_SECRET_KEY` | `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `SPOTIFY_CLIENT_ID` e `SPOTIFY_CLIENT_SECRET` | Do painel do Spotify |
| `SPOTIFY_REDIRECT_URI` | `https://<front>/auth/callback` |

Mantenha um worker só. Com mais de um é preciso definir `REDIS_URL`, para dividirem o cache e os limites de requisição.

**Front** (outro serviço): defina `VITE_API_URL=https://<api>/api` e `VITE_REDIRECT_URL=https://<front>/auth/callback` antes do build, e cadastre a segunda no Spotify. O servidor precisa devolver o `index.html` em qualquer caminho.

---

## Arquitetura do Projeto

O projeto segue princípios de **Clean Architecture** adaptados para Flask:

* **`app/api/` (Controllers):** Recebem requisições HTTP, validam input e chamam serviços. Retornam JSON.
* **`app/models/` (Data Layer):** Definições das tabelas do banco e índices.
* **`app/schemas/` (Data Transfer):** Classes **Pydantic** que definem o contrato de dados (entrada e saída), garantindo segurança e tipagem.
* **`app/services/` (Business Logic):** Contêm toda a regra de negócio. Atuam como serviços e entregam apenas a parte lógica e contratual do sistema.
* **`app/utils/` (Repositórios & Ferramentas):** Isolam o processamento pesado. Aqui vivem os Cientistas de Dados (queries complexas em SQLAlchemy) e geradores de templates.

## Arquitetura de testes

Divididos em três subpastas, os tests efetuados com pytest concluem verificações de controllers, data, services e utils.

* **`tests/infrastructure/` (Infra):** Indiferem do restante do sistema, condizem apenas à aplicabilidade sistemática do projeto. No futuro pode servir para responses e demais características, atualmente aplicados para verificar o cacheamento.
* **`tests/integrations/` (Api):** Análise do fluxo completo que simulam contextos inteiros reais, sem efetuar as chamadas à API do spotify por fazer o sequestro das funções realizadoras. Como cirurgias mais precisas que detalham mais os pontos.
* **`tests/unit/` (Unitários):** Presença e atividade de retorno seguindo o esperado, sem adentrar em camadas complexas de processamento, por exemplo.

### Testando o projeto

A API possui uma suíte de testes de integração e infraestrutura rigorosa, utilizando Mocks para simular a API do Spotify e garantir a segurança das regras de negócio sem consumir cotas de rede.

Os testes apagam as tabelas do banco que usam, por isso só rodam com `TEST_DATABASE_URL` (nunca a `DATABASE_URL`). Use um Postgres descartável:

```bash
docker run -d --rm --name escutas-test-pg -e POSTGRES_PASSWORD=t -e POSTGRES_DB=escutas_test -p 55432:5432 postgres:16-alpine
export TEST_DATABASE_URL=postgresql://postgres:t@localhost:55432/escutas_test

# Rodar todos os testes
python -m pytest

# Rodar testes com log detalhado de falhas
python -m pytest -v

docker stop escutas-test-pg
```

### Principais Otimizações

* **Separação de Responsabilidades (SRP):** Prevenção de "God Objects" delegando matemática de banco de dados para utilitários isolados.
* **Índices e Agregações:** Consultas pesadas de Wrapped e Distribuição de Tiers resolvidas nativamente no PostgreSQL (func.avg, func.count).
* **Eager Loading:** Uso de `joinedload` para eliminar o problema de N+1 queries em listagens.
* **Cache:** Cacheamento e buscas curtas (Omnibox) de buscas do Spotify para economizar cota de API.