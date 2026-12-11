from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import db, restock
from ..auth import current_user

router = APIRouter(prefix="/api/products", tags=["商品"])


class ProductIn(BaseModel):
    sku: str
    name: str
    category: str = ""
    unit: str = "件"
    purchase_price: float = 0
    sale_price: float = 0
    stock: int = 0
    warn_stock: int = 0
    status: int = 0


class StockIn(BaseModel):
    change: int
    type: str = "in"          # in | out | adjust
    remark: str = ""


@router.get("")
def list_products(keyword: str = "", page: int = 1, size: int = 20, low_only: bool = False, _=Depends(current_user)):
    where, params = "1=1", []
    if keyword:
        where += " AND (name LIKE ? OR sku LIKE ? OR category LIKE ?)"
        params += [f"%{keyword}%"] * 3
    if low_only:
        where += " AND stock <= warn_stock"
    total = db.one(f"SELECT COUNT(*) AS n FROM products WHERE {where}", params)["n"]
    items = db.rows(f"SELECT * FROM products WHERE {where} ORDER BY id DESC LIMIT ? OFFSET ?", params + [size, (page - 1) * size])
    return {"total": total, "items": items}


@router.get("/options")
def product_options(_=Depends(current_user)):
    return db.rows("SELECT id, sku, name, unit, sale_price, stock FROM products WHERE status=0 ORDER BY name")


@router.post("")
def create_product(data: ProductIn, _=Depends(current_user)):
    if db.one("SELECT id FROM products WHERE sku=?", (data.sku,)):
        raise HTTPException(400, "SKU 已存在")
    pid = db.execute(
        "INSERT INTO products(sku,name,category,unit,purchase_price,sale_price,stock,warn_stock,status) VALUES (?,?,?,?,?,?,?,?,?)",
        (data.sku, data.name, data.category, data.unit, data.purchase_price, data.sale_price, data.stock, data.warn_stock, data.status),
    )
    if data.stock:
        db.execute("INSERT INTO stock_logs(product_id,change,type,ref,remark) VALUES (?,?,'in','NEW','初始库存')", (pid, data.stock))
    return {"id": pid}


@router.put("/{pid}")
def update_product(pid: int, data: ProductIn, _=Depends(current_user)):
    if not db.one("SELECT id FROM products WHERE id=?", (pid,)):
        raise HTTPException(404, "商品不存在")
    db.execute(
        "UPDATE products SET sku=?,name=?,category=?,unit=?,purchase_price=?,sale_price=?,warn_stock=?,status=? WHERE id=?",
        (data.sku, data.name, data.category, data.unit, data.purchase_price, data.sale_price, data.warn_stock, data.status, pid),
    )
    return {"ok": True}


@router.delete("/{pid}")
def delete_product(pid: int, _=Depends(current_user)):
    if db.one("SELECT id FROM sales_items WHERE product_id=? LIMIT 1", (pid,)):
        raise HTTPException(400, "该商品已开过销售单，不能删除")
    db.execute("DELETE FROM products WHERE id=?", (pid,))
    return {"ok": True}


@router.post("/{pid}/stock")
def adjust_stock(pid: int, data: StockIn, _=Depends(current_user)):
    p = db.one("SELECT * FROM products WHERE id=?", (pid,))
    if not p:
        raise HTTPException(404, "商品不存在")
    if p["stock"] + data.change < 0:
        raise HTTPException(400, f"库存不足，当前 {p['stock']}")
    db.execute("UPDATE products SET stock=stock+? WHERE id=?", (data.change, pid))
    db.execute(
        "INSERT INTO stock_logs(product_id,change,type,remark) VALUES (?,?,?,?)",
        (pid, data.change, data.type, data.remark),
    )
    return {"stock": p["stock"] + data.change}


@router.get("/{pid}/logs")
def stock_logs(pid: int, _=Depends(current_user)):
    return db.rows("SELECT * FROM stock_logs WHERE product_id=? ORDER BY id DESC LIMIT 50", (pid,))


@router.get("/health")
def stock_health(_=Depends(current_user)):
    """库存健康度分布 + 库存金额 Top 商品"""
    health = db.one("""
        SELECT
          COUNT(*) AS total,
          COALESCE(SUM(CASE WHEN stock<=warn_stock THEN 1 ELSE 0 END),0) AS low,
          COALESCE(SUM(CASE WHEN stock>warn_stock AND stock<=warn_stock*2 THEN 1 ELSE 0 END),0) AS near,
          COALESCE(SUM(CASE WHEN stock>warn_stock*2 THEN 1 ELSE 0 END),0) AS normal
        FROM products WHERE status=0
    """)
    top_value = db.rows("""
        SELECT name, stock, unit, ROUND(stock*purchase_price,2) AS value
        FROM products WHERE status=0 ORDER BY value DESC LIMIT 8
    """)
    return {"health": health, "top_value": top_value}


@router.get("/restock/suggestions")
def restock_suggestions(_=Depends(current_user)):
    """补货建议（纯规则计算，秒级返回）"""
    items = restock.suggestions()
    return {
        "items": items,
        "summary": {
            "count": len(items),
            "high": sum(1 for i in items if i["urgency"] == "high"),
            "total_cost": round(sum(i["cost"] for i in items), 2),
        },
    }


@router.post("/restock/explain")
async def restock_explain(_=Depends(current_user)):
    """AI 解读补货建议（数字仍由规则算出，模型只负责解释）"""
    items = restock.suggestions()
    if not items:
        return {"text": "目前各商品库存充足，暂无补货需求。"}
    try:
        return {"text": await restock.explain(items)}
    except Exception as e:
        raise HTTPException(400, str(e))
