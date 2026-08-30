"""
notifier.py — Saída de relatórios e notificações.

Backend padrão: terminal (sempre funciona).
Backend opcional: Telegram (se AIRBNB_TG_TOKEN e AIRBNB_TG_CHAT_ID definidos).
Sem dependências externas (usa urllib).
"""
from __future__ import annotations

import os
import urllib.request
import urllib.parse


def send_telegram(message: str) -> bool:
    token = os.environ.get("AIRBNB_TG_TOKEN")
    chat_id = os.environ.get("AIRBNB_TG_CHAT_ID")
    if not token or not chat_id:
        return False
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    data = urllib.parse.urlencode(
        {"chat_id": chat_id, "text": message, "parse_mode": "Markdown"}
    ).encode()
    try:
        req = urllib.request.Request(url, data=data, method="POST")
        urllib.request.urlopen(req, timeout=15)
        return True
    except Exception as e:  # noqa
        print(f"[telegram] falha ao enviar: {e}")
        return False


def report(lines: list[str], use_telegram: bool = False) -> None:
    """Imprime o relatório no terminal e, se configurado, manda no Telegram."""
    body = "\n".join(lines)
    print(body)
    if use_telegram:
        # Telegram tem limite de 4096 chars; quebra se precisar
        for i in range(0, len(body), 4000):
            send_telegram(body[i:i + 4000])
