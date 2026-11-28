import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, EmailStr, Field, StringConstraints

from ..config import settings
from ..database import database
from ..errors import ApiError
from ..identity import COOKIE, Principal, audit, login, now, register, require_user, workspace_role
from ..limits import client_ip, rate_limit

router = APIRouter()
User = Annotated[Principal, Depends(require_user)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class Login(BaseModel):
    email: Annotated[EmailStr, Field(max_length=254)]
    password: str = Field(min_length=1, max_length=256)


class Registration(Login):
    password: str = Field(min_length=12, max_length=256)
    display_name: Label


class Profile(BaseModel):
    display_name: Label


class Workspace(BaseModel):
    name: Label


class Member(BaseModel):
    email: Annotated[EmailStr, Field(max_length=254)]
    role: Literal["administrator", "editor", "reviewer", "viewer"]


@router.post("/auth/register", status_code=201)
def register_user(payload: Registration, request: Request):
    rate_limit("registration", client_ip(request))
    register(payload.email.casefold(), payload.password, payload.display_name)
    return {"registered": True}


@router.post("/auth/login")
def login_user(payload: Login, request: Request, response: Response):
    email = payload.email.casefold()
    rate_limit("login", "ip:" + client_ip(request))
    rate_limit("login", "account:" + email)
    token = login(email, payload.password, request.cookies.get(COOKIE))
    config = settings()
    response.set_cookie(
        COOKIE,
        token,
        max_age=config.session_hours * 3600,
        httponly=True,
        secure=config.secure,
        samesite="lax",
        path="/",
    )
    return {"authenticated": True}


@router.post("/auth/logout", status_code=204)
def logout_user(user: User, response: Response):
    with database(write=True) as db:
        db.execute("DELETE FROM user_sessions WHERE token_hash = ?", (user.session_hash,))
        audit(db, user.id, "session.logout")
    response.delete_cookie(COOKIE, httponly=True, secure=settings().secure, samesite="lax", path="/")


@router.get("/users/me")
def profile(user: User):
    return user.public()


@router.patch("/users/me")
def update_profile(payload: Profile, user: User):
    with database(write=True) as db:
        db.execute("UPDATE users SET display_name = ? WHERE id = ?", (payload.display_name, user.id))
        audit(db, user.id, "user.profile_update")
    return {**user.public(), "display_name": payload.display_name}


@router.post("/workspaces", status_code=201)
def create_workspace(payload: Workspace, user: User):
    workspace_id = uuid.uuid4().hex
    with database(write=True) as db:
        db.execute("INSERT INTO workspaces VALUES (?, ?, ?)", (workspace_id, payload.name, now()))
        db.execute("INSERT INTO workspace_members VALUES (?, ?, 'owner')", (workspace_id, user.id))
        audit(db, user.id, "workspace.create", workspace_id)
    return {"id": workspace_id, "name": payload.name, "role": "owner"}


@router.get("/workspaces")
def list_workspaces(user: User):
    with database() as db:
        rows = db.execute(
            """SELECT w.id, w.name, m.role FROM workspace_members m
            JOIN workspaces w ON w.id = m.workspace_id WHERE m.user_id = ? ORDER BY w.id""",
            (user.id,),
        ).fetchall()
    return [dict(row) for row in rows]


@router.put("/workspaces/{workspace_id}/members")
def set_member(workspace_id: str, payload: Member, user: User):
    with database(write=True) as db:
        db.locked("SELECT id FROM workspaces WHERE id = ?", (workspace_id,)).fetchone()
        actor_role = workspace_role(db, workspace_id, user.id)
        if actor_role not in {"owner", "administrator"}:
            raise ApiError(404, "NOT_FOUND", "Workspace not found.")
        target = db.execute("SELECT id FROM users WHERE email = ?", (payload.email.casefold(),)).fetchone()
        if target is None:
            raise ApiError(404, "NOT_FOUND", "Account not found.")
        target_role = workspace_role(db, workspace_id, target["id"])
        if target_role == "owner" or (
            actor_role == "administrator"
            and (target_role == "administrator" or payload.role == "administrator")
        ):
            raise ApiError(403, "FORBIDDEN", "This role change is forbidden.")
        db.execute(
            """INSERT INTO workspace_members VALUES (?, ?, ?)
            ON CONFLICT (workspace_id, user_id) DO UPDATE SET role = excluded.role""",
            (workspace_id, target["id"], payload.role),
        )
        audit(db, user.id, "workspace.member_update", workspace_id)
    return {"user_id": target["id"], "role": payload.role}
