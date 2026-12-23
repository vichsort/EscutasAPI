# Escutas: pendências

Só o que falta fazer. O que já foi feito está no histórico do git, na branch `integracao/correcoes` dos dois repositórios (ainda sem merge no `master`).

## Antes de subir para produção

- [ ] Rodar `SHOW timezone` no banco. Se não for UTC, as datas já gravadas precisam de conversão.
- [ ] Subir a API e o front juntos: o formato das respostas mudou.
- [ ] Configurar `REDIS_URL` se houver mais de um worker; sem ela, cada processo tem o próprio cache e o próprio limite de requisições.
- [ ] Se a API ficar atrás de proxy, definir `TRUSTED_PROXY_COUNT` com a quantidade exata de proxies; com 0 (padrão), todos dividem a mesma cota de login.
- [ ] Se o PgBouncer não aceitar o parâmetro `options` da conexão, definir `DATABASE_DISABLE_OPTIONS=true`.
- [ ] Rodar `flask db upgrade`: há migrações novas.

## Blog: próximas etapas

- [ ] **Fluxo:** rascunho abre direto no editor; post publicado ganha "Atualizar" e "Voltar para rascunho" (`handleTogglePublish`, em `useBlogPost.js`, não tem botão); cards com título em duas linhas e um trecho do texto.
- [ ] **Ligar aos discos:** "Escrever sobre este disco" no álbum e na review, com capa e menção preenchidas, e "Posts sobre este disco" na página do álbum (`GET /api/blog?album_id=` já existe).
