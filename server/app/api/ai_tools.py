"""AI 工具箱接口：场景元数据、生成、历史记录。"""

import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import ai_tools, db
from ..auth import current_user

router = APIRouter(prefix="/api/ai-tools", tags=["AI 工具箱"])


class RunIn(BaseModel):
    scene: str
    user_input: str = ""


@router.get("/scenes")
def scenes():
    return ai_tools.scene_list()


@router.post("/run")
async def run(data: RunIn, user=Depends(current_user)):
    scene = ai_tools.SCENE_MAP.get(data.scene)
    if not scene:
        raise HTTPException(400, f"未知场景：{data.scene}")
    try:
        result = await ai_tools.run_scene(data.scene, data.user_input or "")
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(400, f"AI 生成失败：{e}")

    user_input = (data.user_input or "").strip()
    title = scene["name"] + (f" · {user_input[:16]}" if user_input else "")
    rid = db.execute(
        "INSERT INTO ai_tool_runs(user_id,scene,title,user_input,output,facts,model) VALUES (?,?,?,?,?,?,?)",
        (user["uid"], data.scene, title, user_input, result["output"],
         json.dumps(result["facts"], ensure_ascii=False, default=str), result.get("model", "")),
    )
    return {
        "id": rid, "scene": data.scene, "title": title,
        "output": result["output"], "facts": result["facts"],
        "model": result.get("model", ""),
    }


@router.get("/history")
def history(limit: int = 50, user=Depends(current_user)):
    rows = db.rows(
        "SELECT id, scene, title, user_input, output, model, created_at "
        "FROM ai_tool_runs WHERE user_id=? ORDER BY id DESC LIMIT ?",
        (user["uid"], min(max(limit, 1), 200)),
    )
    return rows


@router.delete("/history/{rid}")
def delete_history(rid: int, user=Depends(current_user)):
    db.execute("DELETE FROM ai_tool_runs WHERE id=? AND user_id=?", (rid, user["uid"]))
    return {"ok": True}
