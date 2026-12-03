"""管理员专用的用户、景点和公开攻略管理接口。"""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, StrictBool
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.db.database import get_db
from app.db.models import Favorite, Guide, Spot, User
from app.routers.auth import get_current_user
from app.routers.spots import SpotItem


def get_current_admin(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(403, "需要管理员权限")
    return user


router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(get_current_admin)])


class AdminUserOut(BaseModel):
    id: int
    username: str
    nickname: str
    is_admin: bool
    is_active: bool
    created_at: str


class AdminUserUpdateBody(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AdminSpotIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_free: StrictBool


class AdminSpotOut(BaseModel):
    id: int
    name: str
    city: str
    district: str
    tags: str
    is_free: bool
    price: float | None
    fee_status: Literal['free', 'paid', 'unknown']
    favorite_count: int


class AdminGuideOut(BaseModel):
    id: int
    title: str
    city: str
    author: str
    created_at: str
    images: list[str]
    spots: list[SpotItem]


def _fmt(dt) -> str:
    return dt.strftime("%Y-%m-%d %H:%M")


def _user_out(user: User) -> AdminUserOut:
    return AdminUserOut(id=user.id, username=user.username, nickname=user.nickname,
                        is_admin=user.is_admin, is_active=user.is_active,
                        created_at=_fmt(user.created_at))


def _spot_out(spot: Spot, count: int) -> AdminSpotOut:
    return AdminSpotOut(id=spot.id, name=spot.name, city=spot.city, district=spot.district,
                        tags=spot.tags, is_free=spot.is_free, price=spot.price, fee_status=spot.fee_status,
                        favorite_count=count)


@router.get("/users")
def admin_users(keyword: str = "", page: int = Query(1, ge=1),
                page_size: int = Query(20, ge=1, le=50), db: Session = Depends(get_db)):
    q = db.query(User)
    if keyword:
        like = f"%{keyword}%"
        q = q.filter(User.username.like(like) | User.nickname.like(like))
    total = q.count()
    users = q.order_by(User.id).offset((page - 1) * page_size).limit(page_size).all()
    return {"items": [_user_out(user) for user in users], "total": total}


@router.patch("/users/{user_id}", response_model=AdminUserOut)
def admin_update_user(user_id: int, request: Request, is_active: bool,
                      body: AdminUserUpdateBody | None = None,
                      db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    # Only account activation is in scope; role changes must not be accepted here.
    if set(request.query_params.keys()) != {"is_active"} or len(request.query_params.getlist("is_active")) != 1:
        raise HTTPException(422, "只允许设置账户启用状态")
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(404, "用户不存在")
    if target.id == admin.id and not is_active:
        raise HTTPException(400, "不能停用自己的账户")
    target.is_active = is_active
    db.commit()
    db.refresh(target)
    return _user_out(target)


@router.get("/spots")
def admin_spots(keyword: str = "", city: str = "", page: int = Query(1, ge=1),
                page_size: int = Query(20, ge=1, le=50), db: Session = Depends(get_db)):
    q = db.query(Spot)
    if keyword:
        like = f"%{keyword}%"
        q = q.filter(Spot.name.like(like) | Spot.tags.like(like))
    if city:
        q = q.filter(Spot.city == city)
    total = q.count()
    rows = q.order_by(Spot.id).offset((page - 1) * page_size).limit(page_size).all()
    ids = [s.id for s in rows]
    counts = dict(db.query(Favorite.spot_id, func.count(Favorite.id))
                  .filter(Favorite.spot_id.in_(ids)).group_by(Favorite.spot_id).all()) if ids else {}
    return {"items": [_spot_out(s, counts.get(s.id, 0)) for s in rows], "total": total}


@router.patch("/spots/{spot_id}", response_model=AdminSpotOut)
def admin_update_spot(spot_id: int, body: AdminSpotIn, db: Session = Depends(get_db)):
    spot = db.get(Spot, spot_id)
    if spot is None:
        raise HTTPException(404, "景点不存在")
    spot.is_free = body.is_free
    spot.paid_confirmed = not body.is_free
    db.commit()
    db.refresh(spot)
    count = db.query(Favorite).filter(Favorite.spot_id == spot.id).count()
    return _spot_out(spot, count)


@router.get("/guides")
def admin_guides(keyword: str = "", page: int = Query(1, ge=1),
                 page_size: int = Query(20, ge=1, le=50), db: Session = Depends(get_db)):
    q = db.query(Guide).filter(Guide.is_draft.is_(False))
    if keyword:
        q = q.filter(Guide.title.like(f"%{keyword}%"))
    total = q.count()
    guides = (q.options(joinedload(Guide.user), joinedload(Guide.spots), joinedload(Guide.images))
              .order_by(Guide.created_at.desc(), Guide.id.desc())
              .offset((page - 1) * page_size).limit(page_size).all())
    return {"items": [AdminGuideOut(
        id=g.id, title=g.title, city=g.city, author=g.user.username,
        created_at=_fmt(g.created_at),
        images=[i.image_url for i in sorted(g.images, key=lambda x: x.sort_order)],
        spots=[SpotItem.model_validate(s) for s in g.spots],
    ) for g in guides], "total": total}
