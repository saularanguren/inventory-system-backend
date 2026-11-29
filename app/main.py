from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="Inventory System API")

@app.get("/")
def raiz():
    return {"mensaje": "API de inventario funcionando"}

@app.get("/productos/{producto_id}")
def obtener_producto(producto_id: int):
    return {"id": producto_id, "nombre": "Producto de prueba"}

class ProductoDemo(BaseModel):
    nombre: str
    precio_usd: float
    stock: int = 0

@app.post("/productos-demo")
def crear_producto_demo(producto: ProductoDemo):
    total = producto.precio_usd * producto.stock
    return {"recibido": producto, "total_inventario_usd": total}