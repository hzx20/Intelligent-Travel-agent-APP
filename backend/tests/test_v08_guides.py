"""历史公开攻略详情：只读访问、草稿隔离、图片与关联地点。"""
from app.db.models import Guide, GuideImage, Spot, User
from app.security import create_token


def _auth(user):
    return {"Authorization": f"Bearer {create_token(user.id)}"}


def _seed(db):
    author = User(username="achai", password_hash="x", nickname="阿茶")
    other = User(username="bob", password_hash="x")
    admin = User(username="root", password_hash="x", is_admin=True)
    spot = Spot(name="宽窄巷子", city="成都", district="青羊区", amap_id="A1")
    db.add_all([author, other, admin, spot])
    db.flush()
    public = Guide(
        user_id=author.id, title="成都游记", content="宽窄巷子与人民公园",
        city="成都", cover_image="https://img/1.jpg", views=0,
        is_draft=False, spots=[spot],
        images=[GuideImage(image_url="https://img/2.jpg", sort_order=1),
                GuideImage(image_url="https://img/1.jpg", sort_order=0)],
    )
    draft = Guide(user_id=author.id, title="私密草稿", content="不可公开", is_draft=True)
    db.add_all([public, draft])
    db.commit()
    return author, other, admin, spot.id, public.id, draft.id


def test_public_detail_includes_ordered_images_and_associated_spot(client):
    c, sessions = client
    with sessions() as db:
        author, _, _, spot_id, guide_id, _ = _seed(db)

    response = c.get(f"/api/guides/{guide_id}")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert (data["title"], data["content"], data["city"], data["author"]) == (
        "成都游记", "宽窄巷子与人民公园", "成都", "阿茶"
    )
    assert data["images"] == ["https://img/1.jpg", "https://img/2.jpg"]
    assert data["cover_image"] == "https://img/1.jpg"
    assert [(s["id"], s["name"]) for s in data["spots"]] == [(spot_id, "宽窄巷子")]
    assert data["is_draft"] is False and data["is_owner"] is False
    assert c.get(f"/api/guides/{guide_id}", headers=_auth(author)).json()["is_owner"] is True


def test_drafts_and_missing_guides_are_not_available_through_public_link(client):
    c, sessions = client
    with sessions() as db:
        author, other, admin, _, _, draft_id = _seed(db)

    for headers in ({}, _auth(author), _auth(other), _auth(admin)):
        assert c.get(f"/api/guides/{draft_id}", headers=headers).status_code == 404
    assert c.get("/api/guides/999999").status_code == 404
    with sessions() as db:
        draft = db.get(Guide, draft_id)
        assert draft is not None and draft.title == "私密草稿" and draft.views == 0


def test_public_detail_view_count_preserves_owner_semantics(client):
    c, sessions = client
    with sessions() as db:
        author, other, _, _, guide_id, _ = _seed(db)

    assert c.get(f"/api/guides/{guide_id}").json()["views"] == 1
    assert c.get(f"/api/guides/{guide_id}", headers=_auth(other)).json()["views"] == 2
    assert c.get(f"/api/guides/{guide_id}", headers=_auth(author)).json()["views"] == 2


def test_weather_adcode_resolve():
    """天气 adcode：字典命中、别名归一化及未知城市。"""
    from app.services import weather

    assert weather.normalize_city("成都市") == "成都"
    assert weather.normalize_city("北京·朝阳区") == "北京"
    assert weather.resolve_adcode("成都") == "510100"
    assert weather.resolve_adcode("杭州市") == "330100"
    assert weather.resolve_adcode("三亚") == "460200"
    assert weather.resolve_adcode("根本不存在的城市") == ""
