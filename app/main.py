import asyncio, logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import auth, users, rates, inventory_config, categories, products, dashboard, sales
from app.scheduler import start_scheduler

logging.basicConfig(level=logging.INFO)

@asynccontextmanager
async def lifespan(_: FastAPI):
    """ Al arrancar el servidor se actualiza en automático las tasas
        """
    tasks = start_scheduler()
    yield
    for task in tasks:  # al apagarlo
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)

app = FastAPI(title="Inventory System API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(rates.router)
app.include_router(inventory_config.router)
app.include_router(categories.router)
app.include_router(products.router)
app.include_router(dashboard.router)
app.include_router(sales.router)

@app.get("/")
def raiz():
    return {"mensaje": "API de inventario funcionando"}