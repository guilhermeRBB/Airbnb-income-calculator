"""
ical_parser.py — Parser leve de iCal (sem dependências externas).

Focado no formato que a Airbnb usa no feed de calendário do anfitrião
(VEVENTs com DTSTART/DTEND do tipo DATE, SUMMARY "Reserved"/"Blocked").
Funciona também com qualquer outro iCal padrão.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Optional


def _parse_dt(value: str, is_date: bool):
    value = value.strip()
    if is_date or len(value) == 8:
        return datetime.strptime(value[:8], "%Y%m%d").date()
    # datetime: 20260901T120000Z ou 20260901T120000
    if value.endswith("Z"):
        return datetime.strptime(value, "%Y%m%dT%H%M%SZ")
    return datetime.strptime(value, "%Y%m%dT%H%M%S")


def _prop(line: str):
    """Split 'DTSTART;VALUE=DATE:20260901' -> ('DTSTART', '20260901', {'VALUE':'DATE'}')."""
    if ":" not in line:
        return None
    head, _, value = line.partition(":")
    parts = head.split(";")
    name = parts[0]
    params = {}
    for p in parts[1:]:
        if "=" in p:
            k, _, v = p.partition("=")
            params[k] = v
    return name, value, params


def parse_ical(text: str) -> list[dict]:
    """Retorna lista de reservas/ocupações ordenadas por data de início."""
    events = []
    # normaliza quebras de linha e continuações (linhas começando com espaço)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = []
    for raw in text.split("\n"):
        if raw.startswith(" ") or raw.startswith("\t"):
            if lines:
                lines[-1] += raw.strip()
            continue
        lines.append(raw)

    current = None
    in_event = False
    for line in lines:
        line = line.rstrip("\n")
        if line == "BEGIN:VEVENT":
            in_event = True
            current = {}
            continue
        if line == "END:VEVENT":
            in_event = False
            if current and current.get("start") and current.get("end"):
                events.append(current)
            current = None
            continue
        if not in_event or current is None:
            continue
        parsed = _prop(line)
        if not parsed:
            continue
        name, value, params = parsed
        if name == "UID":
            current["uid"] = value
        elif name == "SUMMARY":
            current["summary"] = value
        elif name == "DTSTART":
            is_date = params.get("VALUE") == "DATE"
            current["start"] = _parse_dt(value, is_date)
        elif name == "DTEND":
            is_date = params.get("VALUE") == "DATE"
            end = _parse_dt(value, is_date)
            # Airbnb usa DATE exclusivo (end = dia da saída, não conta)
            if isinstance(end, date) and not isinstance(end, datetime):
                from datetime import timedelta
                end = end - timedelta(days=0)  # mantém data exclusiva
            current["end"] = end
        elif name == "DTSTAMP":
            is_date = params.get("VALUE") == "DATE"
            current["stamp"] = _parse_dt(value, is_date)

    # classifica tipo
    for e in events:
        summary = (e.get("summary") or "").lower()
        if "block" in summary or "not available" in summary or "unavailable" in summary:
            e["type"] = "blocked"      # bloqueio do anfitrião
        elif "reserved" in summary or "book" in summary:
            e["type"] = "booking"      # reserva paga
        else:
            e["type"] = "other"

    # ordena por início
    events.sort(key=lambda e: e["start"])
    return events


def fetch_ical(url: str, timeout: int = 30) -> str:
    """Busca o conteúdo do iCal via HTTP (urllib, sem deps)."""
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "airbnb-automation/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def nights_between(start, end) -> int:
    """Número de diárias (end é exclusivo)."""
    if isinstance(start, datetime):
        start = start.date()
    if isinstance(end, datetime):
        end = end.date()
    return (end - start).days


if __name__ == "__main__":
    import sys
    src = sys.argv[1] if len(sys.argv) > 1 else "sample.ics"
    if src.startswith("http"):
        txt = fetch_ical(src)
    else:
        with open(src, encoding="utf-8") as f:
            txt = f.read()
    for ev in parse_ical(txt):
        print(ev["start"], "->", ev["end"], ev["type"], ev.get("summary", ""))
