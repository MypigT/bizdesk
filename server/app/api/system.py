from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .. import config, db
from ..auth import current_user, login as do_login

router = APIRouter(prefix="/api", tags=["系统"])


class LoginIn(BaseModel):
    username: str
    password: str


class ModelIn(BaseModel):
    feature: str
    model: str
    key_mode: str = "env"
    key_value: str = ""
    base_url: str = ""


@router.post("/login")
def login(data: LoginIn):
    return do_login(data.username, data.password)


@router.get("/me")
def me(user=Depends(current_user)):
    row = db.one("SELECT id,username,nickname,role FROM users WHERE id=?", (user["uid"],))
    return row


@router.get("/model-config")
def get_model_config(_=Depends(current_user)):
    return config.public_model_config()


@router.put("/model-config")
def set_model_config(data: ModelIn, _=Depends(current_user)):
    config.save_model_config({data.feature: data.model_dump()})
    return config.public_model_config()
