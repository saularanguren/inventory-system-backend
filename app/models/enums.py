import enum


class Currency(enum.StrEnum):
    USD = "USD"
    EUR = "EUR"
    USDT = "USDT"


class SaleStatus(enum.StrEnum):
    EN_ALMACEN = "EN_ALMACEN"
    EN_CAMINO = "EN_CAMINO"
    ENTREGADO = "ENTREGADO"


class SaleChannel(enum.StrEnum):
    PRESENCIAL = "PRESENCIAL"
    ONLINE = "ONLINE"


class PaymentMethod(enum.StrEnum):
    EFECTIVO = "EFECTIVO"
    PAGO_MOVIL = "PAGO_MOVIL"
    TRANSFERENCIA = "TRANSFERENCIA"
    PUNTO = "PUNTO"
    ZELLE = "ZELLE"
    PAYPAL = "PAYPAL"
    BINANCE = "BINANCE"


class PaymentCurrency(enum.StrEnum):
    """Moneda en la que paga el cliente (a diferencia de Currency, incluye el bolívar)."""
    USD  = "USD"
    EUR  = "EUR"
    USDT = "USDT"
    BS   = "BS"


# En qué monedas se admite cada método de pago (la primera es la predeterminada)
ALLOWED_PAYMENT_CURRENCIES = {
    PaymentMethod.EFECTIVO:   (PaymentCurrency.BS, PaymentCurrency.USD, PaymentCurrency.EUR),
    PaymentMethod.PAGO_MOVIL: (PaymentCurrency.BS),
    PaymentMethod.TRANSFERENCIA: (PaymentCurrency.BS, PaymentCurrency.USD, PaymentCurrency.EUR),
    PaymentMethod.PUNTO:   (PaymentCurrency.BS),
    PaymentMethod.ZELLE:   (PaymentCurrency.USD),
    PaymentMethod.PAYPAL:  (PaymentCurrency.USD, PaymentCurrency.EUR),
    PaymentMethod.BINANCE: (PaymentCurrency.USDT),
}