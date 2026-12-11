"""AI 工具箱：一组面向商贸场景的「一键分析 / 一键生成」能力。

设计原则与 ai.py 一致：
1. 事实先从本机数据库算好，模型只做分析和表达，不直接改业务数据；
2. 每次生成都把使用到的事实快照存进 ai_tool_runs，可回看、可追溯；
3. 全部复用「分析总结」模型通道，不额外增加配置负担。
"""

import json
from datetime import date, timedelta

from . import ai, config, db

# 前端工具箱卡片直接读取这份元数据，新增场景只需在这里加一项
SCENES = [
    {
        "id": "diagnosis", "name": "AI 经营体检", "group": "经营分析", "icon": "DataAnalysis",
        "desc": "扫描销售、回款、库存和客户风险，给出体检结论与优先级建议",
        "input_label": "", "input_placeholder": "", "needs_input": False,
        "prompt": "做一份经营体检报告：先给总体判断，再分销售、回款、库存、客户风险四块，每块指出 1-2 个具体问题并给出可执行动作。按紧急程度排序，语气像给老板的简报。"
    },
    {
        "id": "weekly_report", "name": "AI 周报生成", "group": "经营分析", "icon": "Calendar",
        "desc": "基于近期经营数据自动生成一周经营周报",
        "input_label": "", "input_placeholder": "", "needs_input": False,
        "prompt": "写一份本周经营周报，包含：本周销售与回款情况、客户与商品表现、库存与欠款风险、下周重点动作。用正式但简洁的中文，数据要引用事实里的数字。"
    },
    {
        "id": "monthly_report", "name": "AI 月报生成", "group": "经营分析", "icon": "Document",
        "desc": "汇总月度经营成果、问题与下月计划",
        "input_label": "", "input_placeholder": "", "needs_input": False,
        "prompt": "写一份月度经营分析报告，结构：核心指标、环比变化、客户/商品贡献、主要问题、下月计划。不要空话，所有结论都要能在事实数据里找到依据。"
    },
    {
        "id": "sales_forecast", "name": "AI 销售预测", "group": "经营分析", "icon": "TrendCharts",
        "desc": "根据历史趋势判断增长/下滑并给出下阶段备货思路",
        "input_label": "", "input_placeholder": "", "needs_input": False,
        "prompt": "根据月度销售趋势做短期判断：指出趋势方向、可能的季节性或客户集中风险，给出下阶段备货和资金安排建议。明确说明这是基于历史数据的推断，不是承诺。"
    },
    {
        "id": "anomaly", "name": "AI 异常巡检", "group": "经营分析", "icon": "WarningFilled",
        "desc": "检查异常订单、长期未收款、取消单和库存异常",
        "input_label": "订单号 / 客户名（可选）", "input_placeholder": "留空则全量巡检", "needs_input": False,
        "prompt": "对订单和库存做异常巡检：找出金额异常、长期未收、频繁取消、库存与流水不一致等可疑点，按严重程度列出并说明应核查什么。没有异常就明确说没发现。"
    },
    {
        "id": "collection", "name": "AI 催款话术", "group": "客户增长", "icon": "Phone",
        "desc": "按客户欠款和账龄生成得体的催款话术",
        "input_label": "客户名称", "input_placeholder": "例如：杭州宏远五金", "needs_input": False,
        "prompt": "为指定客户写三段催款话术：微信简短版、电话沟通版、正式邮件版。语气专业克制，先肯定合作再说明欠款金额，给出明确付款时间建议。金额必须与事实数据一致。"
    },
    {
        "id": "followup", "name": "AI 跟进话术", "group": "客户增长", "icon": "ChatLineSquare",
        "desc": "根据客户采购习惯生成复购跟进话术",
        "input_label": "客户名称", "input_placeholder": "例如：宁波顺发建材", "needs_input": False,
        "prompt": "根据客户的采购记录和偏好，写一段复购跟进话术：包含开场、推荐理由、关联商品建议和收尾行动号召。不要夸大，不要编造未给出的商品。"
    },
    {
        "id": "customer_profile", "name": "AI 客户画像", "group": "客户增长", "icon": "UserFilled",
        "desc": "从交易记录提炼客户画像、价值分层与经营建议",
        "input_label": "客户名称", "input_placeholder": "例如：苏州金诚机电", "needs_input": False,
        "prompt": "为指定客户生成经营画像：采购规模、活跃度、常用商品、欠款与授信风险、价值分层，以及三条维护建议。用要点式表达。"
    },
    {
        "id": "email", "name": "AI 商务邮件", "group": "客户增长", "icon": "Message",
        "desc": "把你的要点扩写成正式商务邮件",
        "input_label": "邮件要点", "input_placeholder": "例如：通知宏远五金对账并确认下月订单", "needs_input": True,
        "prompt": "把用户给的要点写成一封中文商务邮件，包含主题、称呼、正文、落款占位。语气正式、简洁、可直接发送；不要编造未提供的关键信息。"
    },
    {
        "id": "pricing", "name": "AI 定价建议", "group": "商品库存", "icon": "Money",
        "desc": "结合进价、售价和销量给出调价思路",
        "input_label": "商品名称或 SKU（可选）", "input_placeholder": "留空则分析全部商品", "needs_input": False,
        "prompt": "根据商品的进价、售价、毛利率和近期销量，给出定价建议：哪些商品可以提价、哪些需要促销、哪些保持不动，并说明对毛利的影响。数字必须来自事实数据。"
    },
    {
        "id": "product_copy", "name": "AI 商品卖点", "group": "商品库存", "icon": "Goods",
        "desc": "生成商品标题、卖点和朋友圈推广文案",
        "input_label": "商品名称", "input_placeholder": "例如：不锈钢螺丝 M8", "needs_input": False,
        "prompt": "为指定商品生成一套销售文案：3 个标题、5 条卖点、1 段朋友圈推广文案。只使用事实中给出的商品属性，不要编造品牌、认证或参数。"
    },
    {
        "id": "slow_moving", "name": "AI 滞销诊断", "group": "商品库存", "icon": "Box",
        "desc": "找出资金占用高但动销慢的商品并给处理方案",
        "input_label": "", "input_placeholder": "", "needs_input": False,
        "prompt": "识别滞销商品：按库存金额、近 90 天销量和库存周转给处置建议（促销、捆绑、暂停采购、清仓），说明预计释放资金。区分真滞销与正常备货。"
    },
    {
        "id": "inventory_health", "name": "AI 库存周转分析", "group": "商品库存", "icon": "PieChart",
        "desc": "分析库存结构、资金占用和断货风险",
        "input_label": "", "input_placeholder": "", "needs_input": False,
        "prompt": "分析库存结构：资金占用集中在哪些商品、哪些商品接近断货、哪些库存过低或过高，给出采购优先级和资金安排建议。"
    },
    {
        "id": "meeting_notes", "name": "AI 会议纪要", "group": "效率工具", "icon": "EditPen",
        "desc": "把零散会议记录整理成结构化纪要和待办",
        "input_label": "会议原始记录", "input_placeholder": "粘贴会议要点、聊天记录或口述内容", "needs_input": True,
        "prompt": "把用户提供的原始记录整理成会议纪要：会议主题、关键结论、待办事项（含负责人和截止时间，缺失就写「待确认」）、风险与遗留问题。保留原意，不要自行添加事实。"
    },
    {
        "id": "polish", "name": "AI 文本润色", "group": "效率工具", "icon": "MagicStick",
        "desc": "润色、扩写或改写一段业务文本",
        "input_label": "原文", "input_placeholder": "粘贴需要润色的内容", "needs_input": True,
        "prompt": "润色用户提供的业务文本：让表达更专业、清晰、有条理，保持原意和关键数据不变。直接输出润色后的文本，不要解释修改过程。"
    },
    {
        "id": "custom", "name": "AI 自定义指令", "group": "效率工具", "icon": "Cpu",
        "desc": "带着本机经营数据自由提问",
        "input_label": "你的问题", "input_placeholder": "例如：帮我分析下季度该重点发展哪个客户", "needs_input": True,
        "prompt": "你是商贸企业的经营助理。结合用户问题和提供的经营事实数据回答：先给结论，再给依据和可执行建议。数据里没有的信息不要编造。"
    },
]

SCENE_MAP = {s["id"]: s for s in SCENES}


def _facts_json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)[:16000]


def _money(n) -> float:
    return round(float(n or 0), 2)


def overview_facts() -> dict:
    """经营总览：KPI + 近 8 个月趋势 + 客户/商品排行 + 待收 + 低库存"""
    kpi = db.one("""
        SELECT
          (SELECT COUNT(*) FROM customers WHERE status=0) AS customers,
          (SELECT COUNT(*) FROM products WHERE status=0) AS products,
          (SELECT COALESCE(SUM(stock*purchase_price),0) FROM products) AS stock_value,
          (SELECT COUNT(*) FROM products WHERE stock<=warn_stock) AS low_stock,
          (SELECT COALESCE(SUM(total_amount),0) FROM sales_orders WHERE status!='cancelled') AS sales_total,
          (SELECT COALESCE(SUM(received),0) FROM sales_orders WHERE status!='cancelled') AS received_total,
          (SELECT COALESCE(SUM(total_amount),0) FROM sales_orders
             WHERE status!='cancelled' AND strftime('%Y-%m',order_date)=strftime('%Y-%m','now','localtime')) AS month_sales
    """) or {}
    for k in ("stock_value", "sales_total", "received_total", "month_sales"):
        kpi[k] = _money(kpi.get(k))
    kpi["unreceived"] = _money(kpi["sales_total"] - kpi["received_total"])
    return {
        "kpi": kpi,
        "monthly_trend": db.rows("""
            SELECT strftime('%Y-%m',order_date) AS month, ROUND(SUM(total_amount),2) AS amount,
                   COUNT(*) AS orders
            FROM sales_orders WHERE status!='cancelled'
            GROUP BY month ORDER BY month DESC LIMIT 8
        """),
        "top_customers": db.rows("""
            SELECT c.name, ROUND(SUM(o.total_amount),2) AS sales, COUNT(*) AS orders
            FROM sales_orders o JOIN customers c ON c.id=o.customer_id
            WHERE o.status!='cancelled' GROUP BY c.id ORDER BY sales DESC LIMIT 8
        """),
        "top_products": db.rows("""
            SELECT p.name, SUM(i.qty) AS qty, ROUND(SUM(i.amount),2) AS sales
            FROM sales_items i JOIN products p ON p.id=i.product_id
            JOIN sales_orders o ON o.id=i.order_id
            WHERE o.status!='cancelled' GROUP BY p.id ORDER BY sales DESC LIMIT 8
        """),
        "receivables": db.rows("""
            SELECT c.name AS customer, o.order_no, o.order_date,
                   ROUND(o.total_amount-o.received,2) AS unreceived
            FROM sales_orders o JOIN customers c ON c.id=o.customer_id
            WHERE o.status='pending' ORDER BY o.order_date LIMIT 12
        """),
        "low_stock": db.rows("""
            SELECT name, sku, stock, warn_stock, unit FROM products
            WHERE stock<=warn_stock ORDER BY stock LIMIT 12
        """),
    }


def customer_facts(user_input: str) -> dict:
    name = (user_input or "").strip()
    customer = None
    if name:
        customer = db.one(
            "SELECT * FROM customers WHERE name LIKE ? ORDER BY (name=?) DESC LIMIT 1",
            (f"%{name}%", name),
        )
    if not customer:
        return {
            "note": "用户未指定具体客户或未匹配到客户，以下为全部客户概览",
            "customers": db.rows("""
                SELECT c.name, c.contact, c.region, c.credit_limit,
                       ROUND(COALESCE(SUM(CASE WHEN o.status='pending' THEN o.total_amount-o.received END),0),2) AS owe,
                       ROUND(COALESCE(SUM(CASE WHEN o.status!='cancelled' THEN o.total_amount END),0),2) AS sales,
                       COUNT(o.id) AS orders
                FROM customers c LEFT JOIN sales_orders o ON o.customer_id=c.id
                GROUP BY c.id ORDER BY owe DESC LIMIT 15
            """),
        }
    cid = customer["id"]
    stats = db.one("""
        SELECT ROUND(COALESCE(SUM(CASE WHEN status!='cancelled' THEN total_amount END),0),2) AS sales,
               ROUND(COALESCE(SUM(CASE WHEN status='pending' THEN total_amount-received END),0),2) AS owe,
               COUNT(*) AS orders,
               MAX(order_date) AS last_order
        FROM sales_orders WHERE customer_id=?
    """, (cid,))
    recent = db.rows("""
        SELECT order_no, order_date, total_amount, received, status
        FROM sales_orders WHERE customer_id=? ORDER BY order_date DESC LIMIT 8
    """, (cid,))
    items = db.rows("""
        SELECT p.name AS product, SUM(i.qty) AS qty, ROUND(SUM(i.amount),2) AS amount
        FROM sales_items i JOIN sales_orders o ON o.id=i.order_id
        JOIN products p ON p.id=i.product_id
        WHERE o.customer_id=? AND o.status!='cancelled'
        GROUP BY p.id ORDER BY amount DESC LIMIT 8
    """, (cid,))
    return {
        "customer": {k: customer.get(k) for k in ("name", "contact", "phone", "region", "credit_limit", "status", "remark")},
        "stats": stats,
        "recent_orders": recent,
        "favorite_products": items,
        "credit_usage": round((stats["owe"] / customer["credit_limit"] * 100), 1)
        if customer.get("credit_limit") else None,
    }


def product_facts(user_input: str) -> dict:
    name = (user_input or "").strip()
    product = None
    if name:
        product = db.one(
            "SELECT * FROM products WHERE name LIKE ? OR sku LIKE ? ORDER BY (name=?) DESC LIMIT 1",
            (f"%{name}%", f"%{name}%", name),
        )
    if product:
        sold = db.one("""
            SELECT COALESCE(SUM(i.qty),0) AS qty, ROUND(COALESCE(SUM(i.amount),0),2) AS sales
            FROM sales_items i JOIN sales_orders o ON o.id=i.order_id
            WHERE i.product_id=? AND o.status!='cancelled' AND o.order_date>=date('now','-90 days')
        """, (product["id"],))
        return {
            "product": {k: product.get(k) for k in
                        ("sku", "name", "category", "unit", "purchase_price", "sale_price", "stock", "warn_stock")},
            "gross_margin": round(product["sale_price"] - product["purchase_price"], 2),
            "gross_margin_rate": round((product["sale_price"] - product["purchase_price"]) / product["sale_price"] * 100, 1)
            if product["sale_price"] else 0,
            "last_90_days": sold,
        }
    return {
        "note": "用户未指定具体商品或未匹配到商品，以下为全部商品概览",
        "products": db.rows("""
            SELECT p.sku, p.name, p.category, p.unit, p.purchase_price, p.sale_price,
                   p.stock, p.warn_stock,
                   ROUND(p.sale_price-p.purchase_price,2) AS gross_margin,
                   COALESCE(SUM(CASE WHEN o.status!='cancelled' AND o.order_date>=date('now','-90 days')
                                THEN i.qty END),0) AS sold_90d
            FROM products p LEFT JOIN sales_items i ON i.product_id=p.id
            LEFT JOIN sales_orders o ON o.id=i.order_id
            GROUP BY p.id ORDER BY sold_90d DESC LIMIT 15
        """),
    }


def inventory_facts() -> dict:
    rows = db.rows("""
        SELECT p.id, p.sku, p.name, p.category, p.unit, p.purchase_price, p.sale_price,
               p.stock, p.warn_stock,
               ROUND(p.stock*p.purchase_price,2) AS stock_value,
               COALESCE(SUM(CASE WHEN o.status!='cancelled' AND o.order_date>=date('now','-90 days')
                            THEN i.amount END),0) AS sales_90d,
               COALESCE(SUM(CASE WHEN o.status!='cancelled' AND o.order_date>=date('now','-90 days')
                            THEN i.qty END),0) AS qty_90d
        FROM products p
        LEFT JOIN sales_items i ON i.product_id=p.id
        LEFT JOIN sales_orders o ON o.id=i.order_id
        GROUP BY p.id ORDER BY stock_value DESC
    """)
    for r in rows:
        r["daily_qty_90d"] = round(r["qty_90d"] / 90, 2)
        r["days_left"] = round(r["stock"] / r["daily_qty_90d"], 1) if r["daily_qty_90d"] else None
    return {
        "products": rows,
        "total_stock_value": _money(sum(r["stock_value"] for r in rows)),
        "slow_moving_candidates": [
            r for r in rows if (r["qty_90d"] == 0 or (r["days_left"] and r["days_left"] > 120))
            and r["stock_value"] > 0
        ][:10],
        "stockout_candidates": [
            r for r in rows if r["stock"] <= r["warn_stock"] or (r["days_left"] is not None and r["days_left"] < 15)
        ][:10],
    }


def order_facts(user_input: str) -> dict:
    needle = (user_input or "").strip()
    if needle:
        one_order = db.one("""
            SELECT o.*, c.name AS customer_name,
                   ROUND(o.total_amount-o.received,2) AS unreceived
            FROM sales_orders o JOIN customers c ON c.id=o.customer_id
            WHERE o.order_no LIKE ? OR c.name LIKE ? ORDER BY o.order_date DESC LIMIT 1
        """, (f"%{needle}%", f"%{needle}%"))
        if one_order:
            items = db.rows("""
                SELECT p.name AS product, i.qty, i.price, i.amount
                FROM sales_items i JOIN products p ON p.id=i.product_id
                WHERE i.order_id=?
            """, (one_order["id"],))
            return {"order": one_order, "items": items}
    return {
        "recent_orders": db.rows("""
            SELECT o.order_no, o.order_date, o.total_amount, o.received, o.status,
                   c.name AS customer_name, ROUND(o.total_amount-o.received,2) AS unreceived
            FROM sales_orders o JOIN customers c ON c.id=o.customer_id
            ORDER BY o.order_date DESC LIMIT 20
        """),
        "long_unpaid": db.rows("""
            SELECT o.order_no, o.order_date, c.name AS customer_name,
                   ROUND(o.total_amount-o.received,2) AS unreceived
            FROM sales_orders o JOIN customers c ON c.id=o.customer_id
            WHERE o.status='pending' AND o.order_date <= date('now','-30 days')
            ORDER BY o.order_date LIMIT 12
        """),
        "cancelled": db.rows("""
            SELECT o.order_no, o.order_date, c.name AS customer_name, o.total_amount, o.remark
            FROM sales_orders o JOIN customers c ON c.id=o.customer_id
            WHERE o.status='cancelled' ORDER BY o.order_date DESC LIMIT 8
        """),
        "zero_or_tiny_orders": db.rows("""
            SELECT order_no, order_date, total_amount FROM sales_orders
            WHERE status!='cancelled' AND total_amount < 100 ORDER BY order_date DESC LIMIT 8
        """),
    }


def facts_for(scene: str, user_input: str) -> dict:
    if scene in ("diagnosis", "weekly_report", "monthly_report", "sales_forecast", "custom"):
        return overview_facts()
    if scene in ("collection", "followup", "customer_profile"):
        return customer_facts(user_input)
    if scene in ("pricing", "product_copy"):
        return product_facts(user_input)
    if scene in ("slow_moving", "inventory_health"):
        return inventory_facts()
    if scene == "anomaly":
        return order_facts(user_input)
    return {}


def scene_list() -> list[dict]:
    return [{k: s[k] for k in ("id", "name", "group", "icon", "desc", "input_label", "input_placeholder", "needs_input")}
            for s in SCENES]


async def run_scene(scene: str, user_input: str = "") -> dict:
    """调用模型生成结果，同时返回本次使用的事实快照。"""
    conf = SCENE_MAP.get(scene)
    if not conf:
        raise ValueError(f"未知场景：{scene}")
    if conf["needs_input"] and not (user_input or "").strip():
        raise ValueError("请先填写「" + conf["input_label"] + "」")

    facts = facts_for(scene, user_input)
    cfg = config.feature("report")
    messages = [
        {
            "role": "system",
            "content": (
                "你是商贸公司（进销存 + 销售 + 回款）的 AI 经营助理。"
                "严格要求：只依据【经营事实数据】和用户输入作答，不得编造数字或事实；"
                "金额统一用「元」并保留两位小数；回答用中文；结构清晰，能直接拿去用。"
                "\n\n" + conf["prompt"]
            ),
        },
        {
            "role": "user",
            "content": (
                f"用户补充：{user_input.strip() or '（无）'}\n\n"
                f"【经营事实数据（JSON）】\n{_facts_json(facts)}\n\n"
                "请开始生成："
            ),
        },
    ]
    resp = await ai.client("report").chat.completions.create(
        model=cfg["model"], messages=messages, temperature=0.35,
    )
    output = (resp.choices[0].message.content or "").strip()
    if not output:
        raise RuntimeError("模型没有返回内容，请稍后重试")
    return {"output": output, "facts": facts, "model": cfg["model"]}
