from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Product,
    Sale,
    SaleChannel,
    SaleItem,
    SalePayment,
    SaleStatus,
    SaleStatusHistory,
    User,
    Currency,
    PaymentCurrency
)
from app.schemas.sale import SaleCreate
from app.services.exchange_rates import get_latest_rate, get_latest_rates
from app.services.inventory_config import get_config
from app.services.money import money


class SaleError(Exception):
    """Un problema de negocio al registrar la venta (el router lo convierte en HTTP)."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


# Margen por redondeo al comparar lo pagado con el total, en bolívares
BS_TOLERANCE = Decimal("0.01")


@dataclass(frozen=True)
class Totals:
    subtotal: Decimal
    discount_amount: Decimal
    tax: Decimal
    total: Decimal


def calculate_totals(
    subtotal: Decimal, discount_percent: Decimal, tax_rate: Decimal
) -> Totals:
    """subtotal -> descuento -> IVA sobre lo que queda -> total."""
    discount_amount = money(subtotal * discount_percent / 100)
    base = subtotal - discount_amount
    tax = money(base * tax_rate / 100)  # un solo redondeo, sobre la base
    return Totals(subtotal, discount_amount, tax, base + tax)


def create_sale(db: Session, user: User, data: SaleCreate) -> Sale:
    config = get_config(db)

    if data.apply_discount and not config.discount_enabled:
        raise SaleError("Los descuentos no están activados en la configuración")

    rate_row = get_latest_rate(db, config.preferred_currency)
    if rate_row is None:
        raise SaleError(
            f"No hay una tasa guardada para {config.preferred_currency.value}. "
            "Actualiza las tasas antes de vender.",
            409,
        )
    rate = rate_row.rate

    # Tasa de cada moneda en este momento, para los reportes por moneda
    snapshot = {c: row.rate for c, row in get_latest_rates(db).items()}
    snapshot[config.preferred_currency] = rate

    # Cantidad pedida por producto (si un producto viene repetido, se suman)
    quantities: dict[int, int] = defaultdict(int)
    for item in data.items:
        quantities[item.product_id] += item.quantity

    # Bloquea las filas de esos productos hasta el commit: si dos ventas piden
    # el mismo producto a la vez, la segunda espera a que termine la primera.
    products = db.scalars(
        select(Product)
        .where(Product.id.in_(list(quantities)))
        .order_by(Product.id)  # mismo orden siempre: evita bloqueos cruzados
        .with_for_update()
    ).all()
    by_id = {p.id: p for p in products}

    unavailable = [str(pid) for pid in quantities if pid not in by_id or not by_id[pid].is_active]
    if unavailable:
        raise SaleError(
            "Estos productos no existen o están inactivos (id): " + ", ".join(unavailable)
        )

    short = [
        f"{p.name} (disponible: {p.stock_quantity}, pedido: {quantities[p.id]})"
        for p in products
        if p.stock_quantity < quantities[p.id]
    ]
    if short:
        raise SaleError("Stock insuficiente: " + "; ".join(short), 409)

    # Líneas de la venta, con copia de los datos del producto, y descuento de stock
    items: list[SaleItem] = []
    subtotal = Decimal("0")
    for product in products:
        quantity = quantities[product.id]
        line_subtotal = money(product.price * quantity)
        subtotal += line_subtotal
        items.append(
            SaleItem(
                product_id=product.id,
                product_name=product.name,
                product_sku=product.sku,
                quantity=quantity,
                unit_price=product.price,
                subtotal=line_subtotal,
            )
        )
        product.stock_quantity -= quantity

    discount_percent = config.discount_percent if data.apply_discount else Decimal("0")
    totals = calculate_totals(subtotal, discount_percent, config.tax_rate)

    # Tasa (Bs por unidad) de cada moneda en que se paga; el bolívar vale 1
    pay_rates: dict[PaymentCurrency, Decimal] = {PaymentCurrency.BS: Decimal("1")}
    for payment in data.payments:
        code = payment.currency
        if code in pay_rates:
            continue
        if code.value == config.preferred_currency.value:
            pay_rates[code] = rate  # misma moneda de la venta: la misma tasa
            continue
        pay_row = get_latest_rate(db, Currency(code.value))
        if pay_row is None:
            raise SaleError(
                f"No hay una tasa guardada para {code.value}. "
                "Actualiza las tasas antes de vender.",
                409,
            )
        pay_rates[code] = pay_row.rate

    # Los pagos, llevados a bolívares, deben cubrir el total (con un margen de redondeo)
    total_bs = money(totals.total * rate)
    paid_bs = sum(
        (p.amount * pay_rates[p.currency] for p in data.payments), Decimal("0")
    )
    difference = paid_bs - totals.total * rate
    if abs(difference) > BS_TOLERANCE:
        if difference < 0:
            raise SaleError(
                f"Faltan {money(-difference):.2f} Bs para completar el pago "
                f"(total: {total_bs:.2f} Bs)"
            )
        raise SaleError(
            f"Los pagos exceden el total en {money(difference):.2f} Bs "
            f"(total: {total_bs:.2f} Bs)"
        )

    # Bs de cada pago. El redondeo puede dejar unos centavos de desfase: lo absorbe
    # un pago en divisa (su equivalente en Bs es el menos exacto) o, si no hay, el último.
    amounts_bs = [money(p.amount * pay_rates[p.currency]) for p in data.payments]
    adjust = next(
        (
            i
            for i in reversed(range(len(amounts_bs)))
            if data.payments[i].currency != PaymentCurrency.BS
        ),
        len(amounts_bs) - 1,
    )
    amounts_bs[adjust] += total_bs - sum(amounts_bs)

    payments = [
        SalePayment(
            method=p.method,
            currency=p.currency,
            amount=p.amount,
            exchange_rate=pay_rates[p.currency],
            amount_bs=amounts_bs[i],
        )
        for i, p in enumerate(data.payments)
    ]

    # Presencial: se entrega en el acto. Online: queda en el almacén.
    status = (
        SaleStatus.ENTREGADO
        if data.channel == SaleChannel.PRESENCIAL
        else SaleStatus.EN_ALMACEN
    )

    sale = Sale(
        channel=data.channel,
        status=status,
        user_id=user.id,
        customer_name=data.customer_name,
        customer_document=data.customer_document,
        customer_phone=data.customer_phone,
        delivery_address=data.delivery_address,
        currency=config.preferred_currency,
        exchange_rate=rate,
        subtotal=totals.subtotal,
        discount_percent=discount_percent,
        discount_amount=totals.discount_amount,
        tax_rate=config.tax_rate,
        tax=totals.tax,
        total=totals.total,
        total_bs=total_bs,
        rate_usd=snapshot.get(Currency.USD),
        rate_eur=snapshot.get(Currency.EUR),
        rate_usdt=snapshot.get(Currency.USDT),
        items=items,
        payments=payments,
        history=[
            SaleStatusHistory(
                previous_status=None,
                new_status=status,
                changed_by_user_id=user.id,
                note="Venta registrada",
            )
        ],
    )
    db.add(sale)
    db.commit()  # guarda venta, ítems, pagos, historial y stock en una sola transacción
    # (Lección 27: aquí se generarán las notificaciones de venta y de stock bajo)
    return sale

# Orden de los estados: una venta solo puede avanzar hacia la derecha
STATUS_ORDER = [SaleStatus.EN_ALMACEN, SaleStatus.EN_CAMINO, SaleStatus.ENTREGADO]


def _lock_sale(db: Session, sale_id: int) -> Sale:
    """Carga la venta bloqueando su fila hasta el commit."""
    sale = db.scalar(select(Sale).where(Sale.id == sale_id).with_for_update())
    if sale is None:
        raise SaleError("Venta no encontrada", 404)
    return sale


def change_status(
    db: Session, sale_id: int, user: User, new_status: SaleStatus, note: str | None
) -> None:
    sale = _lock_sale(db, sale_id)
    current = STATUS_ORDER.index(sale.status)
    target = STATUS_ORDER.index(new_status)

    if target == current:
        raise SaleError(f"La venta ya está en estado {sale.status.value}", 409)
    if target < current:
        raise SaleError(
            f"No se puede retroceder de {sale.status.value} a {new_status.value}", 409
        )

    previous = sale.status
    sale.status = new_status
    db.add(
        SaleStatusHistory(
            sale_id=sale.id,
            previous_status=previous,
            new_status=new_status,
            changed_by_user_id=user.id,
            note=note,
        )
    )
    db.commit()
    # (Lección 27: aquí se generará la notificación de "en camino" o "entregada")


def delete_sale(db: Session, sale_id: int, restock: bool) -> dict:
    sale = _lock_sale(db, sale_id)
    code = sale.code
    restocked_units = 0
    skipped_items = 0

    if restock:
        quantities: dict[int, int] = defaultdict(int)
        for item in sale.items:
            if item.product_id is None:
                skipped_items += 1  # su producto ya fue eliminado: no hay a dónde devolverlo
            else:
                quantities[item.product_id] += item.quantity

        if quantities:
            products = db.scalars(
                select(Product)
                .where(Product.id.in_(list(quantities)))
                .order_by(Product.id)
                .with_for_update()
            ).all()
            for product in products:
                product.stock_quantity += quantities[product.id]
                restocked_units += quantities[product.id]

    db.delete(sale)  # la base de datos borra ítems, pagos e historial (ON DELETE CASCADE)
    db.commit()
    # (Lección 27: aquí también se borrarán las notificaciones de esta venta)
    return {
        "code": code,
        "restocked_units": restocked_units,
        "skipped_items": skipped_items,
    }