import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from .. import actions, ai, db
from ..auth import current_user
from .orders import create_order_core, pay_order_core

router = APIRouter(prefix="/api/ai", tags=["AI 助手"])


class AskIn(BaseModel):
    question: str
    session_id: int | None = None


class RenameIn(BaseModel):
    title: str


class SqlIn(BaseModel):
    sql: str


@router.get("/sessions")
def sessions(user=Depends(current_user)):
    return db.rows(
        "SELECT s.*, (SELECT COUNT(*) FROM ai_messages m WHERE m.session_id=s.id) AS msg_count "
        "FROM ai_sessions s WHERE s.user_id=? ORDER BY s.id DESC", (user["uid"],))


@router.get("/sessions/{sid}")
def messages(sid: int, user=Depends(current_user)):
    if not db.one("SELECT id FROM ai_sessions WHERE id=? AND user_id=?", (sid, user["uid"])):
        raise HTTPException(404, "会话不存在")
    return db.rows("SELECT * FROM ai_messages WHERE session_id=? ORDER BY id", (sid,))


@router.delete("/sessions/{sid}")
def delete_session(sid: int, user=Depends(current_user)):
    db.execute("DELETE FROM ai_messages WHERE session_id=? AND session_id IN (SELECT id FROM ai_sessions WHERE id=? AND user_id=?)",
               (sid, sid, user["uid"]))
    db.execute("DELETE FROM ai_sessions WHERE id=? AND user_id=?", (sid, user["uid"]))
    return {"ok": True}


@router.post("/sql")
def exec_sql(data: SqlIn, _=Depends(current_user)):
    """手动执行 SQL（只读校验），供调试与「查看 SQL」复用"""
    try:
        return ai.run_sql(data.sql)
    except Exception as e:
        raise HTTPException(400, str(e))


@router.post("/actions/{action_id}/confirm")
def confirm_action(action_id: int, user=Depends(current_user)):
    """确认 AI 草稿：真正落库。幂等——重复确认会被拒绝。"""
    row = actions.get(action_id, user["uid"])
    if not row:
        raise HTTPException(404, "草稿不存在")
    if row["status"] == "confirmed":
        raise HTTPException(400, "该草稿已经确认过了，请勿重复提交")
    if row["status"] == "rejected":
        raise HTTPException(400, "该草稿已取消，如需办理请重新生成")

    draft = row["payload"]
    if draft.get("problems"):
        raise HTTPException(400, "草稿存在问题，请先取消后重新生成：" + "；".join(draft["problems"]))

    try:
        if row["kind"] == "record_payment":
            result = pay_order_core(draft["order_id"], draft["amount"])
        else:
            result = create_order_core(
                draft["customer_id"],
                [{"product_id": i["product_id"], "qty": i["qty"], "price": i["price"]} for i in draft["items"]],
                draft.get("order_date", ""), draft.get("remark", ""), user["u"],
            )
    except HTTPException as e:
        actions.resolve(action_id, user["uid"], False, error=str(e.detail))
        raise HTTPException(400, f"执行失败：{e.detail}")

    return actions.resolve(action_id, user["uid"], True, result=result)


@router.patch("/sessions/{sid}")
def rename_session(sid: int, data: RenameIn, user=Depends(current_user)):
    if not data.title.strip():
        raise HTTPException(400, "标题不能为空")
    db.execute("UPDATE ai_sessions SET title=? WHERE id=? AND user_id=?",
               (data.title.strip()[:30], sid, user["uid"]))
    return {"ok": True}


@router.post("/actions/{action_id}/reject")
def reject_action(action_id: int, user=Depends(current_user)):
    try:
        return actions.resolve(action_id, user["uid"], False)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/sessions/{sid}/actions")
def session_actions(sid: int, user=Depends(current_user)):
    if not db.one("SELECT id FROM ai_sessions WHERE id=? AND user_id=?", (sid, user["uid"])):
        raise HTTPException(404, "会话不存在")
    return actions.pending(sid)


@router.post("/ask")
async def ask(data: AskIn, user=Depends(current_user)):
    """SSE 流式问答：事件 delta / sql / overview / error / done"""
    q = data.question.strip()
    if not q:
        raise HTTPException(400, "问题不能为空")

    sid = data.session_id
    if sid:
        if not db.one("SELECT id FROM ai_sessions WHERE id=? AND user_id=?", (sid, user["uid"])):
            raise HTTPException(404, "会话不存在")
    else:
        title = q[:20] + ("…" if len(q) > 20 else "")
        sid = db.execute("INSERT INTO ai_sessions(user_id,title) VALUES (?,?)", (user["uid"], title))

    history = [dict(r) for r in db.rows(
        "SELECT role, content FROM ai_messages WHERE session_id=? ORDER BY id DESC LIMIT 8", (sid,))][::-1]
    db.execute("INSERT INTO ai_messages(session_id,role,content) VALUES (?,?,?)", (sid, "user", q))

    ctx = {"session_id": sid, "user_id": user["uid"], "username": user["u"]}

    async def gen():
        parts, meta = [], {}
        yield f"event: session\ndata: {json.dumps({'session_id': sid})}\n\n"
        try:
            async for ev, payload in ai.agent_stream(q, history, ctx):
                if ev == "delta":
                    parts.append(payload)
                else:
                    meta.setdefault("traces", []).append({"event": ev, "data": payload})
                yield f"event: {ev}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"event: error\ndata: {json.dumps({'message': str(e)}, ensure_ascii=False)}\n\n"
            parts.append(f"[出错] {e}")
        answer = "".join(parts)
        db.execute("INSERT INTO ai_messages(session_id,role,content,meta) VALUES (?,?,?,?)",
                   (sid, "assistant", answer, json.dumps(meta, ensure_ascii=False)))
        yield f"event: done\ndata: {json.dumps({'answer': answer})}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
