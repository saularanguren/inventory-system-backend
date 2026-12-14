import asyncio
import logging
from datetime import datetime, timezone

from app.database import SessionLocal
from app.models import Currency
from app.services.exchange_rates import (
    expected_source,
    get_latest_rates,
    refresh_rates,
    seconds_until_bcv_mode_change,
)

logger = logging.getLogger(__name__)

RETRY_SECONDS = 5 * 60  # si algo falla, reintenta pronto

# (nombre, monedas, cada cuántos segundos, función que dice cuándo cambia la regla)
JOBS = [
    ("BCV", (Currency.USD, Currency.EUR), 60 * 60, seconds_until_bcv_mode_change),
    ("Binance", (Currency.USDT,), 15 * 60, None),
]


def _seconds_until_due(currencies, interval: int) -> float:
    """Segundos que faltan para que toque actualizar (0 si ya toca)."""
    with SessionLocal() as db:
        latest = get_latest_rates(db)

    if any(c not in latest for c in currencies):
        return 0
    # La tasa guardada vino de otra regla distinta a la de ahora: toca actualizar ya
    if any(latest[c].source != expected_source(c) for c in currencies):
        return 0
    oldest = min(latest[c].fetched_at for c in currencies)
    age = (datetime.now(timezone.utc) - oldest).total_seconds()
    return max(0.0, interval - age)


def _refresh(currencies) -> dict[str, str]:
    with SessionLocal() as db:
        return refresh_rates(db, currencies)


async def _run_job(name, currencies, interval: int, next_rule_change):
    # Al arrancar: si las tasas guardadas siguen frescas, esperamos lo que falte
    try:
        wait = await asyncio.to_thread(_seconds_until_due, currencies, interval)
    except Exception:
        logger.exception("No se pudo calcular la espera de %s", name)
        wait = 0
    if next_rule_change:
        wait = min(wait, next_rule_change() + 5)
    await asyncio.sleep(wait)

    while True:
        delay = interval
        try:
            results = await asyncio.to_thread(_refresh, currencies)
            logger.info("Actualización automática %s: %s", name, results)
            if "error" in results.values():
                delay = min(interval, RETRY_SECONDS)
        except Exception:
            logger.exception("Falló la actualización automática de %s", name)
            delay = min(interval, RETRY_SECONDS)

        # Despierta justo cuando cambia la regla (viernes 5 p. m. o lunes 12 a. m.)
        if next_rule_change:
            delay = min(delay, next_rule_change() + 5)
        await asyncio.sleep(delay)


def start_scheduler() -> list[asyncio.Task]:
    return [asyncio.create_task(_run_job(*job)) for job in JOBS]