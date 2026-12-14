from fastapi import APIRouter, Depends

from app.dependencies import DbSession, get_current_user
from app.models import Currency
from app.schemas.rates import RateOut, RefreshResult
from app.services.exchange_rates import due_currencies, get_latest_rates, refresh_rates

router = APIRouter(
    prefix="/rates",
    tags=["Rates"],
    dependencies=[Depends(get_current_user)],
)

@router.get("", response_model=list[RateOut])
def list_rates(db: DbSession):
    return list(get_latest_rates(db).values())

@router.post("/refresh", response_model=RefreshResult)
def refresh(db: DbSession):
    # Solo se consultan las monedas cuya tasa ya es lo bastante vieja
    results = refresh_rates(db, due_currencies(db))
    for currency in Currency:
        results.setdefault(currency.value, "reciente")

    rates = [RateOut.model_validate(r) for r in get_latest_rates(db).values()]
    return RefreshResult(results=results, rates=rates)