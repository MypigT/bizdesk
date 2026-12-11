"""智能补货建议。

思路（先算后说）：
1. 用统计规则算硬指标——近 90 天日均销量、可用天数、建议补货量。这部分可复现、可审计。
2. 再让模型解释「为什么」并给出优先级排序理由。模型只做解释，不参与数量计算。

数量公式：
  日均销量 = 近 90 天出库量 / 90
  可用天数 = 当前库存 / 日均销量
  目标库存 = 日均销量 × (补货周期 15 天 + 安全库存 15 天)
  建议补货 = max(0, 目标库存 - 当前库存)
"""

import json
from datetime import date, timedelta

from openai import AsyncOpenAI

from . import config, db

LEAD_DAYS = 15      # 采购到货周期
SAFE_DAYS = 15      # 安全库存天数
WINDOW_DAYS = 90    # 销量统计窗口
URGENT_DAYS = 7     # 可用天数低于此值算紧急


def _daily_sales() -> dict[int, int]:
    """近 90 天各商品的出库数量（不含取消单）"""
    since = (date.today() - timedelta(days=WINDOW_DAYS)).isoformat()
    rows = db.rows(
        """SELECT i.product_id AS pid, SUM(i.qty) AS qty
           FROM sales_items i JOIN sales_orders o ON o.id = i.order_id
           WHERE o.status != 'cancelled' AND o.order_date >= ?
           GROUP BY i.product_id""",
        (since,),
    )
    return {r["pid"]: r["qty"] for r in rows}


def suggestions() -> list[dict]:
    """纯规则计算，不调模型"""
    sold = _daily_sales()
    products = db.rows(
        "SELECT id, sku, name, category, unit, stock, warn_stock, purchase_price, sale_price "
        "FROM products WHERE status = 0 ORDER BY name"
    )
    out = []
    for p in products:
        total_sold = sold.get(p["id"], 0)
        daily = total_sold / WINDOW_DAYS
        # 没卖过的商品不参与补货计算，避免把长尾商品全推成「要进货」
        if total_sold == 0:
            continue
        days_left = p["stock"] / daily if daily > 0 else 9999
        target = round(daily * (LEAD_DAYS + SAFE_DAYS))
        gap = max(0, target - p["stock"])

        # 低于预警线也要补，即使日均销量算出来不高
        if gap == 0 and p["stock"] <= p["warn_stock"]:
            gap = max(p["warn_stock"] - p["stock"], 1)

        if gap <= 0:
            continue

        urgency = "high" if days_left <= URGENT_DAYS else ("medium" if days_left <= LEAD_DAYS else "low")
        out.append({
            **p,
            "sold_90d": total_sold,
            "daily_sales": round(daily, 2),
            "days_left": round(days_left, 1) if days_left < 999 else None,
            "target_stock": target,
            "suggest_qty": gap,
            "cost": round(gap * p["purchase_price"], 2),
            "urgency": urgency,
        })

    out.sort(key=lambda x: (x["urgency"] != "high", x["days_left"] or 999))
    return out


def _prompt(items: list[dict]) -> str:
    brief = [
        {
            "商品": i["name"], "当前库存": i["stock"], "近90天销量": i["sold_90d"],
            "日均销量": i["daily_sales"], "预计可用天数": i["days_left"],
            "建议补货": i["suggest_qty"], "预计占用资金": i["cost"],
        }
        for i in items[:12]
    ]
    return f"""你是商贸公司的库存管理顾问。下面是系统按销量算出的补货建议：

{json.dumps(brief, ensure_ascii=False, indent=1)}

请用中文写一段简短建议（不超过 200 字）：
1. 先说最紧急的 2-3 个商品，说明为什么急
2. 提醒资金占用总额
3. 如果有明显可以放缓的，也提一句

不要重复罗列所有数字，不要用 Markdown 表格，直接给结论和建议。"""


async def explain(items: list[dict]) -> str:
    cfg = config.feature("report")
    if not cfg["api_key"]:
        raise RuntimeError("未配置模型 Key，请在系统设置里填写")
    cli = AsyncOpenAI(api_key=cfg["api_key"], base_url=cfg["base_url"], timeout=60)
    resp = await cli.chat.completions.create(
        model=cfg["model"],
        messages=[{"role": "user", "content": _prompt(items)}],
        temperature=0.3,
    )
    return resp.choices[0].message.content or ""
