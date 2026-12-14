from decimal import ROUND_HALF_UP, Decimal

CENTS = Decimal("0.01")


def money(value: Decimal) -> Decimal:
    """Redondea a 2 decimales, con el criterio habitual (0,005 sube)."""
    return value.quantize(CENTS, rounding=ROUND_HALF_UP)