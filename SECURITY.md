# SECURITY.md — Endurecimento do Painel Airbnb antes de publicar na web

Este documento descreve as medidas de segurança aplicadas e o que NÃO fazer ao
publicar. O `index.html` em si é estático e roda no navegador do usuário (sem
backend próprio, sem storage, sem auth) — o único backend é o `serve.py`, cujo
endpoint `/api/ical` é um proxy e, portanto, o principal vetor de ataque.

## Vulnerabilidades tratadas (consultado: Vault_Alpha / SSRF Operational Mapping,
Security Misconfigurations)

### 1. SSRF no proxy iCal — CORRIGIDO
O endpoint `/api/ical?url=...` buscava QUALQUER URL. Isso permitia usá-lo para
bater em alvos internos (metadata cloud `169.254.169.254`, `127.0.0.1`, intranet)
ou fazer port-scan. Agora:
- **Allowlist de host (deny-by-default):** só aceita hosts do Airbnb
  (`ALLOWED_HOSTS` em `serve.py`).
- **Esquema restrito:** só `http`/`https`. `file://`, `gopher://`, `dict://` etc.
  são bloqueados.
- **Bloqueio de IP privado/link-local/loopback:** o host é resolvido e o IP
  resultante é validado contra faixas privadas (`10/8`, `172.16/12`, `192.168/16`,
  `127/8`, `169.254/16`, `0.0.0.0`, etc.). Ob fuscação decimal/hex é normalizada
  pela biblioteca `ipaddress`.
- **Mitigação de DNS rebinding:** o IP é resolvido UMA vez e a requisição é feita
  DIRETAMENTO a esse IP aprovado (não re-resolve o nome), quebrando o ataque de
  "check-then-use" com TTL curto.
- **Limite de tamanho da resposta** (2 MB) e **timeout** (30 s).

### 2. Vazamento de código-fonte / path traversal — CORRIGIDO
O servidor de arquivos estáticos servia qualquer arquivo da pasta (incluindo
`serve.py`, `ical_parser.py`). Agora serve **APENAS** `index.html`. Qualquer outro
path (ou `../`) retorna 404.

### 3. Vazamento de versão / fingerprinting — CORRIGIDO
O cabeçalho `Server` não vaza mais `BaseHTTP/0.6 Python/...`. Headers de segurança
adicionados: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
`Referrer-Policy: no-referrer`.

### 4. CORS — RESTRITO
O `Access-Control-Allow-Origin` só é refletido para o `Origin` do próprio painel
(`http://localhost:8000` / `http://127.0.0.1:8000`). Nunca `*`.

### 5. Rate-limit — APLICADO
Máximo de 30 requisições/proxy por IP a cada 60 s (HTTP 429 se exceder). Protege
contra abuso/DoS do proxy.

## O que NÃO fazer ao publicar
- **NÃO** expor o `serve.py` em `0.0.0.0` (rede) sem proteção. Ele faz bind em
  `127.0.0.1` por padrão — mantenha assim para uso local.
- **NÃO** commitar segredos (`.env`, tokens) na pasta. O `.gitignore` deve ignorar
  `venv/`, pesos de modelo e afins.
- **NÃO** remova a allowlist de host nem o bloqueio de IP privado do proxy — é o
  que impede SSRF.
- Se for disponibilizar pela web, coloque um **proxy reverso (nginx/Caddy) com
  TLS** na frente, com autenticação (ex.: rede privada/VPN) e mantenha o
  `serve.py` apenas em localhost atrás dele.
- Mantenha o `index.html` servido com `X-Frame-Options: DENY` / CSP se possível.

## Como verificar (testes manuais)
Suba o servidor em uma porta qualquer e confira:
- `curl "http://localhost:PORTA/api/ical?url=http://169.254.169.254/"` → 403
- `curl "http://localhost:PORTA/api/ical?url=http://127.0.0.1:9000/"` → 403
- `curl "http://localhost:PORTA/api/ical?url=http://evil.com/x.ics"` → 403
- `curl "http://localhost:PORTA/api/ical?url=file:///etc/passwd"` → 400
- `curl "http://localhost:PORTA/serve.py"` → 404 (sem vazamento de código)

Se algum desses NÃO retornar o código esperado, há um servidor antigo ainda rodando
na porta — mate todos os processos `python ... serve.py` antes de testar.
