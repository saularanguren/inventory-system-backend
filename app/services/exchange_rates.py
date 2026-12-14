import logging
from decimal import ROUND_HALF_UP, Decimal

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Currency, ExchangeRate

from collections.abc import Iterable
from zoneinfo import ZoneInfo 
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

DOLARAPI_URL = "https://ve.dolarapi.com/v1"
BINANCE_P2P_URL = "https://p2p.binance.com/bapi/c2c/v2/friendly/c2c/adv/search"
TIMEOUT = httpx.Timeout(10.0)

RATE_PLACES = Decimal("0.00000001")  # 8 decimales, como la columna rate
CENTS = Decimal("0.01")

# Tiempo mínimo antes de volver a consultar la fuente de cada moneda
MIN_INTERVAL = {
    Currency.USD:  timedelta(hours=1),  # el BCV publica una tasa al día
    Currency.EUR:  timedelta(hours=1),
    Currency.USDT: timedelta(minutes=15),  # Binance cambia todo el tiempo
}

CARACAS = ZoneInfo("America/Caracas")


def bcv_mode(now: datetime | None = None) -> str:
    """Qué tasa del BCV se usa en este momento.

    - "oficial": la tasa vigente del día (de lunes a viernes antes de las 5 p. m.).
    - "ultimo": la última publicada por el BCV, que ya trae la fecha valor del
      próximo día hábil (desde el viernes a las 5 p. m. hasta el domingo).
    """
    local = (now or datetime.now(timezone.utc)).astimezone(CARACAS)
    after_friday_close = local.weekday() == 4 and local.hour >= 17
    weekend = local.weekday() in (5, 6)
    return "ultimo" if after_friday_close or weekend else "oficial"


def expected_source(currency: Currency) -> str:
    """Valor de 'source' que debería tener la tasa guardada ahora mismo."""
    if currency == Currency.USDT:
        return "binance"
    return "bcv-ultimo" if bcv_mode() == "ultimo" else "bcv"


def seconds_until_bcv_mode_change(now: datetime | None = None) -> float:
    """Segundos hasta el próximo cambio de regla (viernes 5 p. m. o lunes 12 a. m.)."""
    local = (now or datetime.now(timezone.utc)).astimezone(CARACAS)

    days_to_friday = (4 - local.weekday()) % 7
    friday = (local + timedelta(days=days_to_friday)).replace(
        hour=17, minute=0, second=0, microsecond=0
    )
    days_to_monday = (7 - local.weekday()) % 7 or 7
    monday = (local + timedelta(days=days_to_monday)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )

    # El primero de los dos que todavía no ha pasado
    return (min(t for t in (friday, monday) if t > local) - local).total_seconds()


class RateFetchError(Exception):
    """No se pudo obtener una tasa de la fuente externa."""

# ---------- Fuentes externas ----------

def fetch_bcv_rate(client: httpx.Client, currency: Currency, mode: str) -> Decimal:
    """Tasa del BCV (USD o EUR) desde DolarApi: la del día o la última publicada."""
    path = {Currency.USD: "dolares", Currency.EUR: "euros"}[currency]
    suffix = "/ultimo" if mode == "ultimo" else ""
    try:
        response = client.get(f"{DOLARAPI_URL}/{path}/oficial{suffix}")
        response.raise_for_status()
        # parse_float=Decimal evita pasar por float y perder precisión
        rate = Decimal(str(response.json(parse_float=Decimal)["promedio"]))
    except (httpx.HTTPError, KeyError, TypeError, ValueError, ArithmeticError) as exc:
        raise RateFetchError(f"BCV {currency.value}: {exc}") from exc

    if rate <= 0:
        raise RateFetchError(f"BCV {currency.value}: tasa inválida ({rate})")
    return rate.quantize(RATE_PLACES, rounding=ROUND_HALF_UP)


def _binance_prices(client: httpx.Client, trade_type: str) -> list[Decimal]:
    payload = {
        "page": 1,
        "rows": 10,
        "payTypes": [],
        "asset": "USDT",
        "fiat": "VES",
        "tradeType": trade_type,
        "publisherType": None,
        "merchantCheck": False,
    }
    response = client.post(BINANCE_P2P_URL, json=payload)
    response.raise_for_status()
    ads = response.json().get("data") or []
    return [Decimal(ad["adv"]["price"]) for ad in ads]


def fetch_binance_usdt_rate(client: httpx.Client) -> Decimal:
    """USDT/VES de Binance P2P: promedio entre el maximo de los 10 mejores
    anuncios de compra y la de los 10 mejores de venta."""
    try:
        buy = _binance_prices(client, "BUY")
        sell = _binance_prices(client, "SELL")
    except (httpx.HTTPError, KeyError, TypeError, ValueError, ArithmeticError) as exc:
        raise RateFetchError(f"Binance USDT: {exc}") from exc

    if not buy or not sell:
        raise RateFetchError("Binance USDT: no devolvió anuncios")

    # para obtener el promedio de la media de compra y venta
    # rate = (statistics.median(buy) + statistics.median(sell)) / 2

    rate = (max(buy) + max(sell)) / 2
    return rate.quantize(RATE_PLACES, rounding=ROUND_HALF_UP)


def _fetch(client: httpx.Client, currency: Currency) -> tuple[str, Decimal]:
    """Devuelve (fuente, tasa) de una moneda."""
    if currency == Currency.USDT:
        return "binance", fetch_binance_usdt_rate(client)
    mode = bcv_mode()  # se calcula una sola vez: la fuente anotada coincide con la consulta
    source = "bcv-ultimo" if mode == "ultimo" else "bcv"
    return source, fetch_bcv_rate(client, currency, mode)

# ---------- Guardar y leer ----------

def refresh_rates(
    db: Session, currencies: Iterable[Currency] = tuple(Currency)
) -> dict[str, str]:
    """Consulta las fuentes y guarda cada tasa obtenida.

    Si una fuente falla, las demás se guardan igual y la moneda que falló
    conserva su última tasa guardada. Devuelve "ok" o "error" por moneda.
    """
    results: dict[str, str] = {}

    with httpx.Client(timeout=TIMEOUT) as client:
        for currency in currencies:
            try:
                source, rate = _fetch(client, currency)
            except RateFetchError as exc:
                logger.warning("No se pudo actualizar %s: %s", currency.value, exc)
                results[currency.value] = "error"
                continue

            db.add(ExchangeRate(currency=currency, rate=rate, source=source))
            results[currency.value] = "ok"

    db.commit()
    return results


def get_latest_rate(db: Session, currency: Currency) -> ExchangeRate | None:
    """La tasa más reciente guardada de una moneda (None si aún no hay)."""
    return db.scalar(
        select(ExchangeRate)
        .where(ExchangeRate.currency == currency)
        .order_by(ExchangeRate.fetched_at.desc(), ExchangeRate.id.desc())
        .limit(1)
    )

def get_latest_rates(db: Session) -> dict[Currency, ExchangeRate]:
    """La tasa más reciente guardada de cada moneda."""
    latest: dict[Currency, ExchangeRate] = {}
    for currency in Currency:
        row = get_latest_rate(db, currency)
        if row is not None:
            latest[currency] = row
    return latest


def due_currencies(db: Session) -> list[Currency]:
    """Monedas cuya tasa guardada hay que volver a consultar."""
    now = datetime.now(timezone.utc)
    latest = get_latest_rates(db)

    due = []
    for currency in Currency:
        row = latest.get(currency)
        if (
            row is None
            # la tasa guardada vino de otra regla (por ejemplo, ahora toca "ultimo")
            or row.source != expected_source(currency)
            or now - row.fetched_at >= MIN_INTERVAL[currency]
        ):
            due.append(currency)
    return due

# ---------- Conversión ----------

def to_bs(amount: Decimal, rate: Decimal) -> Decimal:
    """Convierte un monto en moneda extranjera a bolívares (2 decimales)."""
    return (amount * rate).quantize(CENTS, rounding=ROUND_HALF_UP)