"""单据识别入库：拍照 / 截图 → 视觉模型抽取 → 人工确认 → 入库。

和 AI 开单同一套思路：模型只负责「看懂」，数量与商品由人确认，
真正写库存走与手工出入库相同的校验路径，模型不直接改库。
"""

import base64
import json
import re

from . import ai, db

PROMPT = """你是商贸公司的进货单识别助手。看图片，把进货单/送货单上的信息抽出来。

只输出一个 JSON 对象，不要 markdown：
{
  "supplier": "供应商名称，看不清就留空",
  "date": "日期 YYYY-MM-DD，看不清留空",
  "total": 单据总金额数字，看不清填 0,
  "items": [
    {"name": "商品名称（含规格，按单据原文）", "qty": 数量数字, "unit": "单位", "unit_price": 单价数字}
  ]
}

要求：
- qty 是数量，不是金额；unit_price 是单价。看不清的数字填 0，不要猜、不要编造商品
- 只识别商品明细行，忽略页眉页脚、电话、地址、盖章
"""


def _products() -> list[dict]:
    return db.rows("SELECT id, sku, name, unit, purchase_price, stock FROM products WHERE status=0")


def _match(name: str, products: list[dict]) -> dict | None:
    """按名字模糊匹配商品：忽略空格与括号，允许互相包含。"""
    compact = re.sub(r"[\s()（）]", "", name or "")
    if not compact:
        return None
    best = None
    for p in products:
        key = re.sub(r"[\s()（）]", "", p["name"])
        if compact == key or compact in key or key in compact:
            if best is None or len(key) < len(best["name"]):
                best = p
    return best


async def parse(image: bytes, mime: str) -> dict:
    """调视觉模型抽取单据结构，并把商品名匹配到库里的商品。只读，不落库。"""
    cfg = ai.config.feature("vision")
    cli = ai.client("vision")

    resp = await cli.chat.completions.create(
        model=cfg["model"],
        messages=[{
            "role": "user",
            "content": [
                {"type": "text", "text": PROMPT},
                {"type": "image_url",
                 "image_url": {"url": f"data:{mime};base64,{base64.b64encode(image).decode()}"}},
            ],
        }],
        temperature=0,
    )
    text = resp.choices[0].message.content or ""
    m = re.search(r"\{.*\}", text, re.S)
    data = json.loads(m.group(0)) if m else {}

    products = _products()
    items, problems = [], []
    for it in data.get("items") or []:
        name = str(it.get("name") or "").strip()
        p = _match(name, products)
        qty = int(float(it.get("qty") or 0))
        price = float(it.get("unit_price") or 0)
        if not name:
            continue
        if not p:
            problems.append(f"未匹配到商品「{name}」，请手动选择")
        items.append({
            "name": name, "unit": it.get("unit") or (p["unit"] if p else ""),
            "product_id": p["id"] if p else None,
            "matched_name": p["name"] if p else "",
            "stock": p["stock"] if p else None,
            "qty": qty, "unit_price": price,
        })
    return {
        "supplier": str(data.get("supplier") or "").strip(),
        "date": str(data.get("date") or "").strip(),
        "total": float(data.get("total") or 0),
        "items": items,
        "problems": problems,
    }


def apply(items: list[dict], supplier: str = "", update_price: bool = False) -> dict:
    """确认后入库：逐条写入库存与流水。任一条无效则整单拒绝，避免半截入库。"""
    problems = []
    for it in items:
        p = db.one("SELECT id, name, unit FROM products WHERE id=?", (it["product_id"],))
        if not p:
            problems.append(f"商品 id={it['product_id']} 不存在")
        elif int(it["qty"]) <= 0:
            problems.append(f"「{p['name']}」数量无效")
    if problems:
        raise ValueError("；".join(problems))

    remark = f"单据入库{('：' + supplier) if supplier else ''}"
    total_qty = 0
    for it in items:
        qty = int(it["qty"])
        db.execute("UPDATE products SET stock=stock+? WHERE id=?", (qty, it["product_id"]))
        if update_price and it.get("unit_price"):
            db.execute("UPDATE products SET purchase_price=? WHERE id=?",
                       (round(float(it["unit_price"]), 2), it["product_id"]))
        db.execute(
            "INSERT INTO stock_logs(product_id,change,type,ref,remark) VALUES (?,?,'in','INTAKE',?)",
            (it["product_id"], qty, remark),
        )
        total_qty += qty
    return {"count": len(items), "total_qty": total_qty}
