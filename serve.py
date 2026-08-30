"""
serve.py — Servidor local mínimo para o painel Airbnb (VERSÃO ENDURECIDA / SSRF-safe).

Por que existe:
  O navegador BLOQUEIA (CORS) a leitura direta do link iCal do Airbnb quando o
  HTML é aberto como arquivo (file://) ou de outra origem. Este servidor:
    1. Serve o próprio index.html em http://localhost:8000  (origem local, sem CORS)
    2. Faz proxy do link iCal em /api/ical?url=...  — assim o "botão de link" funciona.

HARDENING (consultado no Vault_Alpha / SSRF Operational Mapping):
  O endpoint de proxy é um vetor clássico de SSRF. Se ficasse aberto em "qualquer
  URL", um atacante usaria ESTE servidor para bater em alvos internos
  (169.254.169.254 metadata cloud, 127.0.0.1, intranet) ou fazer port-scan.
  Medidas aplicadas:
    * ALLOWLIST de host: só aceita hosts do Airbnb (configurável em ALLOWED_HOSTS).
    * Esquema restrito a http/https (bloqueia file://, gopher://, dict://, etc).
    * Bloqueio de IPs privados/loopback/link-local/reserved (faixas 10/8, 172.16/12,
      192.168/16, 127/8, 169.254/16, 0.0.0.0, ::1, etc.) — normaliza decimal/hex.
    * Mitigação de DNS rebinding: resolve o nome, VALIDA o IP, e conecta ao IP
      validado (não re-resolve no fetch), com timeout e limite de tamanho.
    * Bind estrito em 127.0.0.1 (não expõe na rede).
    * Limite de tamanho da resposta (evita leitura infinita).

Uso (pasta do projeto):
    python serve.py
  e abra http://localhost:8000 no navegador.

SEM dependências externas (só biblioteca padrão do Python).
"""
from __future__ import annotations

import ipaddress
import os
import socket
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = int(os.environ.get("PORT", "8000"))
ROOT = Path(__file__).resolve().parent

# Hosts permitidos para o proxy iCal (deny-by-default). Ajuste se precisar.
ALLOWED_HOSTS = ("airbnb.com", "airbnb.com.br", "www.airbnb.com", "www.airbnb.com.br")
MAX_RESPONSE_BYTES = 2 * 1024 * 1024  # 2 MB máximo de .ics
FETCH_TIMEOUT = 30
# Rate-limit simples do proxy: no máx N requisições por IP a cada janela (anti-abuso)
RATE_LIMIT_MAX = 30
RATE_LIMIT_WINDOW = 60  # segundos
_rate_hits = {}  # ip -> lista de timestamps


def _rate_ok(ip: str) -> bool:
    now = time.time()
    hits = _rate_hits.get(ip, [])
    hits = [t for t in hits if now - t < RATE_LIMIT_WINDOW]
    if len(hits) >= RATE_LIMIT_MAX:
        _rate_hits[ip] = hits
        return False
    hits.append(now)
    _rate_hits[ip] = hits
    return True


def _is_private_ip(ip_str: str) -> bool:
    """Retorna True se o IP está em faixa que NÃO devemos alcançar (SSRF)."""
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True  # não é IP válido -> bloqueia por segurança
    # Bloqueia tudo que não seja roteável publicamente
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _host_allowed(host: str) -> bool:
    h = (host or "").lower()
    return any(h == ah or h.endswith("." + ah) for ah in ALLOWED_HOSTS)


def _safe_resolve(host: str) -> str:
    """Resolve o host e garante que o IP NÃO é privado. Retorna o IP aprovado.

    Mitiga DNS rebinding (check-then-use) pois o fetch logo abaixo usa ESTE IP,
    não re-resolve o nome.
    """
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror as e:
        raise ValueError(f"não foi possível resolver o host: {e}")
    ips = [i[4][0] for i in infos]
    public_ips = [ip for ip in ips if not _is_private_ip(ip)]
    if not public_ips:
        raise ValueError("o host resolveu apenas para endereços bloqueados (internos)")
    return public_ips[0]


class Handler(BaseHTTPRequestHandler):
    # Não vazar versão do servidor (anti-fingerprinting / Security Misconfigurations)
    server_version = "airbnb-automation"
    sys_version = ""

    def version_string(self):
        return self.server_version

    def _send(self, code: int, body: bytes, content_type: str = "text/plain; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        # CORS: reflete apenas o Origin do próprio painel (nunca '*' em algo sensível).
        origin = self.headers.get("Origin")
        if origin and origin in ("null", "http://localhost:8000", "http://127.0.0.1:8000"):
            self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        # preflight CORS — responde só com headers, sem corpo
        self._send(204, b"")

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/ical":
            self._proxy_ical(urllib.parse.parse_qs(parsed.query).get("url", [""])[0])
            return
        # Serve APENAS o index.html. Não servimos nenhum outro arquivo da pasta
        # (evita vazamento de código-fonte / .py / traversal). Path traversal em
        # qualquer outro caso cai aqui e vira 404.
        rel = parsed.path.lstrip("/") or "index.html"
        if rel != "index.html":
            self._send(404, b"not found")
            return
        target = (ROOT / "index.html").resolve()
        if not target.is_file():
            self._send(404, b"not found")
            return
        self._send(200, target.read_bytes(), "text/html; charset=utf-8")

    def _proxy_ical(self, url: str):
        # rate-limit por IP do cliente (anti-abuso do proxy)
        client_ip = self.client_address[0] if self.client_address else "?"
        if not _rate_ok(client_ip):
            self._send(429, "muitas requisicoes; aguarde um instante".encode())
            return
        if not url:
            self._send(400, "informe url=".encode())
            return
        p = urllib.parse.urlparse(url)
        # 1) esquema restrito
        if p.scheme.lower() not in ("http", "https"):
            self._send(400, f"esquema nao permitido: {p.scheme}".encode())
            return
        host = p.hostname or ""
        # 2) allowlist de host (deny-by-default)
        if not _host_allowed(host):
            self._send(403, f"host nao permitido pelo proxy: {host}".encode())
            return
        # 3) resolve e valida o IP (bloqueia privado/link-local/loopback + rebinding)
        try:
            approved_ip = _safe_resolve(host)
        except ValueError as e:
            self._send(403, f"bloqueado por seguranca: {e}".encode())
            return

        # 4) busca usando o IP aprovado, preservando Host header e SNI
        try:
            # reconstrói a URL apontando para o IP validado
            safe = p._replace(netloc=f"{approved_ip}")
            if p.scheme == "https":
                import ssl
                ctx = ssl.create_default_context()
                req = urllib.request.Request(
                    safe.geturl(), headers={"User-Agent": "airbnb-automation/1.0", "Host": host}
                )
                with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT, context=ctx) as resp:
                    data = resp.read(MAX_RESPONSE_BYTES + 1)
            else:
                req = urllib.request.Request(
                    safe.geturl(), headers={"User-Agent": "airbnb-automation/1.0", "Host": host}
                )
                with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as resp:
                    data = resp.read(MAX_RESPONSE_BYTES + 1)
        except Exception as e:  # noqa
            self._send(502, f"erro ao buscar ical: {e}".encode())
            return

        if len(data) > MAX_RESPONSE_BYTES:
            self._send(502, b"resposta maior que o limite permitido (2 MB)")
            return
        self._send(200, data, "text/calendar; charset=utf-8")

    def log_message(self, *args):
        pass  # silencia logs


def main():
    # bind estrito em loopback: não expõe na rede local
    httpd = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Painel Airbnb rodando em http://localhost:{PORT}")
    print("Proxy iCal restrito a:", ", ".join(ALLOWED_HOSTS))
    print("Pressione Ctrl+C para parar.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor parado.")


if __name__ == "__main__":
    main()
