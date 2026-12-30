# Escutas: pendências

Só o que falta fazer. O que já foi feito está no histórico do git.

## Antes de subir para produção

O passo a passo do Railway com o Neon está no README.

- [ ] Rodar `SHOW timezone` no banco. Se não for UTC, as datas já gravadas precisam de conversão.
- [ ] Subir a API e o front juntos: o formato das respostas mudou.
- [ ] Configurar `REDIS_URL` se houver mais de um worker; sem ela, cada processo tem o próprio cache e o próprio limite de requisições.
- [ ] No Railway, definir `TRUST_X_REAL_IP=true`. Atrás de outro proxy, definir `TRUSTED_PROXY_COUNT` com a quantidade exata de proxies; com 0 (padrão), todos dividem a mesma cota de login.
- [ ] Se o PgBouncer não aceitar o parâmetro `options` da conexão, definir `DATABASE_DISABLE_OPTIONS=true`.
- [ ] Rodar `flask db upgrade`: há migrações novas.
