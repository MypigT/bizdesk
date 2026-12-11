"""AI 能力层：自然语言问数（NL2SQL）+ 工具调用智能体 + 流式输出。

安全红线（企业落地必须的）：
1. 只允许 SELECT，单条语句，禁止任何写操作关键字；
2. 表名白名单，模型生成的 SQL 里出现白名单外的表直接拒绝；
3. 强制 LIMIT 上限，防止一次拉爆内存；
4. 生成的 SQL 原样回传前端，可审计可复现。
"""

import json
import re
import sqlite3
import time

from openai import AsyncOpenAI

from . import config, db

MAX_ROWS = 200

# 白名单：表 -> 字段说明（同时也是给模型的 schema 提示）
SCHEMA = {
    "customers": "客户表：id, name 客户名, contact 联系人, phone, region 地区, credit_limit 授信额度, status 0正常1停用",
    "products": "商品表：id, sku, name, category 分类, unit 单位, purchase_price 进价, sale_price 售价, stock 库存, warn_stock 预警库存, status 0正常1停售",
    "sales_orders": "销售单主表：id, order_no 单号, customer_id, order_date 下单日期(YYYY-MM-DD), total_amount 金额, received 已收款, status pending待收款/paid已结清/cancelled已取消",
    "sales_items": "销售单明细：id, order_id, product_id, qty 数量, price 单价, amount 金额",
    "stock_logs": "出入库流水：id, product_id, change 变动数量, type in/out/adjust, ref 关联单号, created_at",
}

FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|pragma|vacuum|reindex|trigger|grant|revoke)\b",
    re.I,
)


def client(feature: str) -> AsyncOpenAI:
    cfg = config.feature(feature)
    if not cfg["api_key"]:
        raise RuntimeError(f"未配置 {feature} 的模型 Key，请在「系统设置」里填 API Key")
    return AsyncOpenAI(api_key=cfg["api_key"], base_url=cfg["base_url"], timeout=60)


def _schema_text() -> str:
    return "\n".join(f"- {t}: {d}" for t, d in SCHEMA.items())


def _tables_in(sql: str) -> set[str]:
    return {t.lower() for t in re.findall(r"\b(?:from|join)\s+([a-zA-Z_][\w]*)", sql, re.I)}


def validate_sql(sql: str) -> str:
    s = sql.strip().rstrip(";").strip()
    if not re.match(r"^select\b", s, re.I):
        raise ValueError("只允许查询（SELECT）语句")
    if ";" in s:
        raise ValueError("只允许单条语句")
    if FORBIDDEN.search(s):
        raise ValueError("语句包含写操作关键字，已拒绝")
    bad = _tables_in(s) - set(SCHEMA)
    if bad:
        raise ValueError(f"访问了未授权的表：{', '.join(bad)}")
    if not re.search(r"\blimit\b", s, re.I):
        s = f"{s} LIMIT {MAX_ROWS}"
    return s


def run_sql(sql: str) -> dict:
    safe = validate_sql(sql)
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        t0 = time.time()
        cur = conn.execute(safe)
        rows = [dict(r) for r in cur.fetchmany(MAX_ROWS)]
        return {"sql": safe, "rows": rows, "columns": [d[0] for d in cur.description or []],
                "cost_ms": int((time.time() - t0) * 1000)}
    finally:
        conn.close()


async def nl2sql(question: str, history: list[dict] | None = None) -> dict:
    """自然语言 -> SQL -> 查询结果"""
    cfg = config.feature("nl2sql")
    prompt = f"""你是商贸公司的数据分析助手，把用户问题转换成 SQLite 查询语句。

可用表（只能使用这些表）：
{_schema_text()}

约定：
- 日期用 order_date，本月判断用 strftime('%Y-%m',order_date)=strftime('%Y-%m','now','localtime')
- 统计销售额时要排除 o.status='cancelled'
- 金额保留两位小数用 ROUND(x,2)，别名用中文更易读
- 只输出一个 JSON 对象，不要 markdown：{{"sql": "...", "reason": "一句话说明查询逻辑"}}
"""
    messages = [{"role": "system", "content": prompt}]
    for m in (history or [])[-4:]:
        if m.get("role") in ("user", "assistant"):
            messages.append({"role": m["role"], "content": m["content"][:500]})
    messages.append({"role": "user", "content": question})

    resp = await client("nl2sql").chat.completions.create(
        model=cfg["model"], messages=messages, temperature=0, response_format={"type": "json_object"},
    )
    data = json.loads(resp.choices[0].message.content or "{}")
    sql = data.get("sql", "")
    result = run_sql(sql)
    result["reason"] = data.get("reason", "")
    return result


async def summarize(question: str, result: dict) -> str:
    """把查询结果转成自然语言结论"""
    cfg = config.feature("report")
    sample = result["rows"][:MAX_ROWS]
    resp = await client("report").chat.completions.create(
        model=cfg["model"],
        messages=[
            {"role": "system", "content": "你是企业经营分析助手。根据数据回答用户问题，直接给结论，可用 1-3 个要点，涉及金额带单位元。"},
            {"role": "user", "content": f"问题：{question}\n\n查询结果（JSON）：{json.dumps(sample, ensure_ascii=False)[:6000]}"},
        ],
        temperature=0.3,
    )
    return resp.choices[0].message.content or ""


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "query_data",
            "description": "查询业务数据库。把用户的问题转成 SQL 后在只读库上执行，返回明细数据。涉及客户、商品、库存、销售单、收款、出入库的问题都用它。",
            "parameters": {
                "type": "object",
                "properties": {"question": {"type": "string", "description": "要查询的问题，尽量具体"}},
                "required": ["question"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "business_overview",
            "description": "获取经营总览：客户数、商品数、库存金额、本月销售额、未收款、欠款单、低库存商品。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "draft_order",
            "description": (
                "为客户生成一张销售单草稿（不会直接入库，需要用户在界面上点确认）。"
                "用户说「给某某客户开单 / 下单 / 卖给他」时使用。"
                "客户名和商品名按用户原话填，系统会自动匹配，匹配不上会返回问题提示。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_name": {"type": "string", "description": "客户名称，用户原话即可"},
                    "items": {
                        "type": "array",
                        "description": "商品明细",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string", "description": "商品名称或 SKU"},
                                "qty": {"type": "integer", "description": "数量"},
                                "price": {"type": "number", "description": "单价，不填则用系统售价"},
                            },
                            "required": ["name", "qty"],
                        },
                    },
                    "remark": {"type": "string", "description": "备注，如账期、急单"},
                },
                "required": ["customer_name", "items"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "restock_suggestions",
            "description": (
                "获取系统按销量规则算好的补货建议：近90天日均销量、可用天数、建议补货量、占用资金、紧急度。"
                "用户问该补什么货、哪些商品快断货时用它。数字由规则算出，不要自己估算。"
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "customer_credit_risk",
            "description": (
                "客户欠款与授信风险：每个客户的未收款、授信额度、授信使用率，按欠款从高到低。"
                "用户问催款、哪些客户欠得多、授信是否超限时用它。"
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "draft_payment",
            "description": (
                "为客户登记一笔收款，生成收款草稿（不会直接入账，需要用户在界面上确认）。"
                "用户说「某某客户付了多少钱」「登记一笔收款」时使用。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_name": {"type": "string", "description": "客户名称，用户原话即可"},
                    "amount": {"type": "number", "description": "收款金额（元）"},
                    "order_no": {"type": "string", "description": "销售单号；不填则自动选该客户最早的待收款单"},
                },
                "required": ["customer_name", "amount"],
            },
        },
    },
]

AGENT_PROMPT = """你是「商贸工作台」里的企业助手，服务对象是商贸公司的老板和业务员。

你可以做的：
- 查经营数据：销售额、欠款、库存、客户排行、滞销预警等，用 query_data 工具
- 要总览数字时用 business_overview
- 该补什么货：用 restock_suggestions（数字由规则算好，直接引用）
- 哪些客户欠款多、授信够不够：用 customer_credit_risk
- 帮用户开销售单：用 draft_order 生成草稿（重要：这只是草稿，用户还要在界面上确认）
- 帮用户登记收款：用 draft_payment 生成收款草稿（同样需要界面确认，不要说已入账）
- 解释数据背后的含义，给出可执行的建议（比如该催哪家款、该补哪些货）
- 写销售话术、催款话术、周报月报

关于开单：
- 用户说了客户和商品就直接调 draft_order，不要反问确认
- 没说数量就在回复里问清楚，不要瞎猜数量
- 调完 draft_order 后，告诉用户「草稿已生成，请在下方确认或取消」，并把明细念一遍
- 绝不要说「已经开好了」，因为还没真的入库

关于收款：
- 用户说了客户和金额就直接调 draft_payment
- 调完 draft_payment 后，告诉用户「收款草稿已生成，请在下方确认或取消」
- 绝不要说「已经收到了」，因为还没真的入账

要求：
- 用中文，简洁，先给结论再给依据
- 金额带「元」，数字用千分位
- 不确定就不要编，直接说明数据里没有
- 不要输出 Markdown 表格（明细数据界面已展示），用列表或短句表达
"""


def _chunks(text: str, size: int = 12):
    """把整段文本切成小片，前端仍是打字机效果"""
    for i in range(0, len(text), size):
        yield text[i:i + size]


def _handle_draft_order(args: dict, ctx: dict, actions) -> dict:
    """生成开单草稿，返回给模型和前端。草稿不落业务表，等用户确认。"""
    from . import db

    customer_name = (args.get("customer_name") or "").strip()
    if not customer_name:
        return {"error": "缺少客户名称"}

    customer = db.one(
        "SELECT id, name FROM customers WHERE name LIKE ? ORDER BY (name=?) DESC LIMIT 1",
        (f"%{customer_name}%", customer_name),
    )
    if not customer:
        return {"error": f"找不到客户「{customer_name}」，请先确认客户名称或新增客户"}

    draft = actions.build_order_draft(
        customer, args.get("items") or [], remark=args.get("remark") or "",
    )
    if not draft["items"]:
        return {"error": "没有可开单的商品明细", "problems": draft["problems"]}

    summary = actions.format_order_summary(draft)
    # 没有会话上下文（如接口直调）就不落草稿表，避免留下无人能操作的孤儿记录
    if not ctx.get("session_id"):
        return {"summary": summary, "draft": draft, "problems": draft["problems"]}

    action_id = actions.create(
        ctx["session_id"], ctx.get("user_id", 0), "create_order", draft, summary,
    )
    return {
        "action_id": action_id, "kind": "create_order", "summary": summary,
        "draft": draft, "problems": draft["problems"],
    }


def _handle_payment_draft(args: dict, ctx: dict, actions) -> dict:
    """生成收款草稿，不直接入账，等用户确认。"""
    customer_name = (args.get("customer_name") or "").strip()
    amount = args.get("amount") or 0
    if not customer_name:
        return {"error": "缺少客户名称"}
    try:
        amount = float(amount)
    except (TypeError, ValueError):
        return {"error": "收款金额无效"}

    draft = actions.build_payment_draft(customer_name, amount, (args.get("order_no") or "").strip())
    if draft.get("problems"):
        return {"error": "；".join(draft["problems"]), "problems": draft["problems"]}

    summary = actions.format_payment_summary(draft)
    if not ctx.get("session_id"):
        return {"summary": summary, "draft": draft, "problems": [], "kind": "record_payment"}

    action_id = actions.create(
        ctx["session_id"], ctx.get("user_id", 0), "record_payment", draft, summary,
    )
    return {
        "action_id": action_id, "kind": "record_payment", "summary": summary,
        "draft": draft, "problems": [],
    }


async def agent_stream(question: str, history: list[dict] | None = None,                       ctx: dict | None = None):
    """智能体循环：工具调用 -> 结果 -> 流式回答。yield (event, data)

    ctx 提供写操作所需的身份信息：session_id / user_id / username。
    """
    from . import actions

    cfg = config.feature("chat")
    cli = client("chat")
    ctx = ctx or {}
    messages = [{"role": "system", "content": AGENT_PROMPT}]
    for m in (history or [])[-8:]:
        if m.get("role") in ("user", "assistant") and m.get("content"):
            messages.append({"role": m["role"], "content": m["content"][:2000]})
    messages.append({"role": "user", "content": question})

    for _ in range(3):  # 最多 3 轮工具调用
        resp = await cli.chat.completions.create(
            model=cfg["model"], messages=messages, tools=TOOLS, tool_choice="auto", temperature=0.2,
        )
        msg = resp.choices[0].message
        calls = msg.tool_calls or []
        if not calls:
            # 模型已给出最终回答，直接流式推出去（不要再请求一次，否则回答会被截断重写）
            for piece in _chunks(msg.content or "", 12):
                yield "delta", piece
            return
        messages.append({"role": "assistant", "content": msg.content or "", "tool_calls": [
            {"id": c.id, "type": "function",
             "function": {"name": c.function.name, "arguments": c.function.arguments}} for c in calls
        ]})
        for call in calls:
            name = call.function.name
            args = json.loads(call.function.arguments or "{}")
            try:
                if name == "query_data":
                    r = await nl2sql(args.get("question", question), history)
                    yield "sql", {"sql": r["sql"], "reason": r["reason"], "rows": r["rows"][:50],
                                  "columns": r["columns"], "cost_ms": r["cost_ms"]}
                    content = json.dumps({"sql": r["sql"], "rows": r["rows"]}, ensure_ascii=False)[:8000]
                elif name == "draft_order":
                    result = _handle_draft_order(args, ctx, actions)
                    yield "action", result
                    content = json.dumps(result, ensure_ascii=False)[:8000]
                elif name == "restock_suggestions":
                    from . import restock
                    items = restock.suggestions()
                    payload = {
                        "items": items[:15],
                        "summary": {
                            "count": len(items),
                            "high": sum(1 for i in items if i["urgency"] == "high"),
                            "total_cost": round(sum(i["cost"] for i in items), 2),
                        },
                    }
                    yield "restock", payload
                    content = json.dumps(payload, ensure_ascii=False)[:8000]
                elif name == "customer_credit_risk":
                    rows = db.rows("""
                        SELECT c.name, c.credit_limit,
                               ROUND(COALESCE(SUM(CASE WHEN o.status='pending' THEN o.total_amount-o.received END),0),2) AS owe,
                               ROUND(COALESCE(SUM(CASE WHEN o.status!='cancelled' THEN o.total_amount END),0),2) AS total_sales
                        FROM customers c LEFT JOIN sales_orders o ON o.customer_id=c.id
                        GROUP BY c.id ORDER BY owe DESC LIMIT 15
                    """)
                    for r in rows:
                        r["usage"] = round(r["owe"] / r["credit_limit"] * 100, 1) if r["credit_limit"] else None
                    payload = {"rows": rows}
                    yield "credit", payload
                    content = json.dumps(payload, ensure_ascii=False)[:8000]
                elif name == "draft_payment":
                    result = _handle_payment_draft(args, ctx, actions)
                    yield "action", result
                    content = json.dumps(result, ensure_ascii=False)[:8000]
                else:
                    from .api.dashboard import overview
                    r = overview(6, {"u": "system", "r": "admin"})
                    yield "overview", r["kpi"]
                    content = json.dumps(r, ensure_ascii=False)[:8000]
            except Exception as e:
                content = json.dumps({"error": str(e)}, ensure_ascii=False)
                yield "error", {"message": str(e)}
            messages.append({"role": "tool", "tool_call_id": call.id, "content": content})

    stream = await cli.chat.completions.create(
        model=cfg["model"], messages=messages, temperature=0.3, stream=True,
    )
    async for chunk in stream:
        delta = chunk.choices[0].delta.content if chunk.choices else None
        if delta:
            yield "delta", delta
