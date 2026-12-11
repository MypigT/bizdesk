from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel

from .. import intake
from ..auth import current_user

router = APIRouter(prefix="/api/intake", tags=["单据识别"])

MAX_BYTES = 8 * 1024 * 1024


class ApplyItem(BaseModel):
    product_id: int
    qty: int
    unit_price: float = 0


class ApplyIn(BaseModel):
    items: list[ApplyItem]
    supplier: str = ""
    update_price: bool = False


@router.post("/parse")
async def parse(image: UploadFile = File(...), _=Depends(current_user)):
    """识别单据图片，返回抽取结果（不落库，等用户确认）"""
    data = await image.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(400, "图片太大，请压缩到 8MB 以内")
    mime = image.content_type or "image/jpeg"
    if not mime.startswith("image/"):
        raise HTTPException(400, "只支持图片文件")
    try:
        return await intake.parse(data, mime)
    except Exception as e:
        raise HTTPException(400, f"识别失败：{e}")


@router.post("/apply")
def apply(data: ApplyIn, _=Depends(current_user)):
    """确认后批量入库"""
    try:
        return intake.apply([i.model_dump() for i in data.items], data.supplier, data.update_price)
    except ValueError as e:
        raise HTTPException(400, str(e))
