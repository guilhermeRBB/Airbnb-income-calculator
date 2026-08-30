"""
calendar_demo.py — Lê um iCal (ex.: sample.ics) e mostra reservas, bloqueios
e os "buracos" (períodos livres) onde dá pra encaixar reservas.

Usa o parser que já construímos (ical_parser.py). Sem rede, sem login.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from ical_parser import parse_ical


def _as_date(d):
    if isinstance(d, date) and not isinstance(d, __import__("datetime").datetime):
        return d
    return d.date() if hasattr(d, "date") else d


def find_gaps(events: list[dict], window_start: Optional[date] = None,
              window_end: Optional[date] = None) -> list[dict]:
    """Encontra intervalos LIVRES (dias sem reserva nem bloqueio) dentro de uma janela.

    Considera ocupado tudo que for 'booking' ou 'blocked'.
    Retorna lista de {'start': date, 'end': date, 'nights': int} com 'end' exclusivo.
    """
    from datetime import datetime as _dt
    status = {}
    for e in events:
        if e.get("type") in ("booking", "blocked"):
            s = _as_date(e["start"])
            en = _as_date(e["end"])
            cur = s
            while cur < en:
                status[cur] = e["type"]
                cur = cur + timedelta(days=1)

    if window_start is None or window_end is None:
        if not status:
            return []
        keys = sorted(status.keys())
        window_start, window_end = keys[0], keys[-1] + timedelta(days=1)

    gaps = []
    cur = None
    probe = window_start
    while probe <= window_end:
        if probe not in status:  # livre
            if cur is None:
                cur = {"start": probe}
            cur["end"] = probe + timedelta(days=1)
        else:
            if cur is not None:
                cur["nights"] = (cur["end"] - cur["start"]).days
                gaps.append(cur)
                cur = None
        probe = probe + timedelta(days=1)
    if cur is not None:
        cur["nights"] = (cur["end"] - cur["start"]).days
        gaps.append(cur)
    return gaps


def summarize(events: list[dict], window_start=None, window_end=None) -> dict:
    bookings = [e for e in events if e.get("type") == "booking"]
    blocks = [e for e in events if e.get("type") == "blocked"]
    gaps = find_gaps(events, window_start, window_end)
    total_booked_nights = sum(
        (_as_date(e["end"]) - _as_date(e["start"])).days
        for e in bookings + blocks
    )
    return {
        "n_bookings": len(bookings),
        "n_blocks": len(blocks),
        "booked_nights": total_booked_nights,
        "gaps": gaps,
        "free_gap_nights": sum(g["nights"] for g in gaps),
    }


def render_text(events: list[dict], window_start=None, window_end=None) -> str:
    s = summarize(events, window_start, window_end)
    lines = []
    lines.append(f"Reservas: {s['n_bookings']} | Bloqueios: {s['n_blocks']}")
    lines.append(f"Noites ocupadas (reserva+bloqueio): {s['booked_nights']}")
    lines.append(f"Noites livres na janela: {s['free_gap_nights']}")
    if s["gaps"]:
        lines.append("\nPeríodos livres (dá pra encaixar reserva):")
        for g in s["gaps"]:
            lines.append(f"  {g['start']} -> {g['end']}  ({g['nights']} noites livre)")
    else:
        lines.append("\nSem período livre na janela.")
    return "\n".join(lines)


if __name__ == "__main__":
    from datetime import date
    with open("sample.ics", encoding="utf-8") as f:
        txt = f.read()
    events = parse_ical(txt)
    # mesma janela do painel HTML: set/out de 2026
    print(render_text(events, window_start=date(2026, 9, 1), window_end=date(2026, 10, 31)))
