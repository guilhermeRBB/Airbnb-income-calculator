"""
revenue.py — Cálculos de projeção de renda (puro, sem dependências).

Tudo testável: project_monthly() e project_year() recebem números e devolvem
dicionários. Sem I/O, sem rede.
"""
from __future__ import annotations

from typing import Optional

# Fatores de sazonalidade padrão (multiplicador da ocupação por mês).
# Ajuste livremente. Ex.: verão no Brasil (dez-fev) costuma ter mais demanda.
DEFAULT_SEASONALITY = {
    1: 1.10, 2: 1.15, 3: 0.95, 4: 0.90, 5: 0.90, 6: 0.95,
    7: 1.05, 8: 1.05, 9: 0.95, 10: 0.95, 11: 1.00, 12: 1.20,
}


def _nights_in_month(month: int, year: int) -> int:
    import calendar
    return calendar.monthrange(year, month)[1]


def project_monthly(
    price_per_night: float,
    cleaning_fee: float,
    occupancy_rate: float,          # 0..1 (fração de ocupação)
    avg_stay_nights: float = 3.0,   # estadia média em dias
    month: int = 1,
    year: int = 2026,
    airbnb_commission: float = 0.03,  # ~3% cobrado do anfitrião
    seasonal_factor: Optional[float] = None,
) -> dict:
    """Projeta a receita de um mês.

    occupancy_rate é a fração de NOITES ocupadas (ex.: 0.6 = 60%).
    """
    if occupancy_rate < 0 or occupancy_rate > 1:
        raise ValueError("occupancy_rate deve estar entre 0 e 1")
    if avg_stay_nights <= 0:
        raise ValueError("avg_stay_nights deve ser > 0")

    nights_total = _nights_in_month(month, year)
    if seasonal_factor is None:
        seasonal_factor = DEFAULT_SEASONALITY.get(month, 1.0)

    occ_eff = min(occupancy_rate * seasonal_factor, 1.0)
    nights_booked = round(nights_total * occ_eff)
    n_bookings = max(1, round(nights_booked / avg_stay_nights)) if nights_booked > 0 else 0

    gross_nightly = nights_booked * price_per_night
    gross_cleaning = n_bookings * cleaning_fee
    gross = gross_nightly + gross_cleaning
    commission = gross * airbnb_commission
    net = gross - commission

    return {
        "month": month,
        "year": year,
        "nights_total": nights_total,
        "occupancy_rate": occ_eff,
        "nights_booked": nights_booked,
        "nights_free": nights_total - nights_booked,
        "n_bookings": n_bookings,
        "gross_nightly": round(gross_nightly, 2),
        "gross_cleaning": round(gross_cleaning, 2),
        "gross": round(gross, 2),
        "commission": round(commission, 2),
        "net": round(net, 2),
        "seasonal_factor": seasonal_factor,
    }


def project_year(
    price_per_night: float,
    cleaning_fee: float,
    occupancy_rate: float,
    avg_stay_nights: float = 3.0,
    year: int = 2026,
    airbnb_commission: float = 0.03,
    seasonality: Optional[dict] = None,
) -> dict:
    """Projeta o ano inteiro somando os 12 meses com sazonalidade."""
    seasonality = seasonality or DEFAULT_SEASONALITY
    months = [
        project_monthly(
            price_per_night, cleaning_fee, occupancy_rate, avg_stay_nights,
            month=m, year=year, airbnb_commission=airbnb_commission,
            seasonal_factor=seasonality.get(m, 1.0),
        )
        for m in range(1, 13)
    ]
    return {
        "year": year,
        "months": months,
        "nights_booked": sum(m["nights_booked"] for m in months),
        "n_bookings": sum(m["n_bookings"] for m in months),
        "gross": round(sum(m["gross"] for m in months), 2),
        "commission": round(sum(m["commission"] for m in months), 2),
        "net": round(sum(m["net"] for m in months), 2),
    }


if __name__ == "__main__":
    import json
    r = project_year(price_per_night=250.0, cleaning_fee=120.0,
                     occupancy_rate=0.6, avg_stay_nights=3.0)
    print(json.dumps(r, indent=2, default=str))
