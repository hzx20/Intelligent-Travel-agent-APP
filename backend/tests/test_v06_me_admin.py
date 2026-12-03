"""v0.6 收尾接口测试：个人中心 + 管理后台。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # backend/

from app.db.models import (  # noqa: E402
    AiPlan, Comment, Favorite, Guide, GuideImage, Spot, User,
)
from app.security import create_token, hash_password  # noqa: E402


def _seed(db):
    admin = User(username="boss", password_hash=hash_password("pass123456"),
                 nickname="管理员", is_admin=True)
    u1 = User(username="ellen", password_hash=hash_password("pass123456"), nickname="小艾")
    s1 = Spot(name="西湖", city="杭州", district="西湖区", is_free=True, amap_id="W1",
              tags="湖光山色", description="简介占位")
    s2 = Spot(name="灵隐寺", city="杭州", district="西湖区", is_free=False, amap_id="W2")
    db.add_all([admin, u1, s1, s2])
    db.commit()
    db.add_all([
        Favorite(user_id=u1.id, spot_id=s1.id),
        Comment(user_id=u1.id, spot_id=s1.id, content="很美", rating=5),
        Guide(user_id=u1.id, title="杭州一日", content="...", city="杭州"),
    ])
    db.add(AiPlan(user_id=u1.id, session_id="sess1", status="completed",
                  intent_json='{"city":"杭州","days":2}'))
    db.commit()
    return admin, u1, s1, s2


def _auth(u):
    return {"Authorization": f"Bearer {create_token(u.id)}"}


# ── 个人中心 ──
def test_me_profile_favorites_guides(client):
    c, Session = client
    db = Session()
    _, u1, _, _ = _seed(db)
    db.close()

    prof = c.get("/api/me/profile", headers=_auth(u1)).json()
    assert prof["nickname"] == "小艾" and prof["favorite_count"] == 1 and prof["guide_count"] == 1
    # 未登录 401
    assert c.get("/api/me/profile").status_code == 401

    favs = c.get("/api/me/favorites", headers=_auth(u1)).json()
    assert len(favs) == 1 and favs[0]["spot"]["name"] == "西湖" and favs[0]["created_at"]

    guides = c.get("/api/me/guides", headers=_auth(u1)).json()
    assert len(guides) == 1 and guides[0]["title"] == "杭州一日"

    # 改昵称
    r = c.patch("/api/me/profile", json={"nickname": "改名艾", "version":prof['version']}, headers=_auth(u1)).json()
    assert r["nickname"] == "改名艾"
    assert c.patch("/api/me/profile", json={"nickname": "  "}, headers=_auth(u1)).status_code == 422


# ── 管理后台 ──
def test_admin_guard(client):
    c, Session = client
    db = Session()
    _, u1, _, _ = _seed(db)
    db.close()
    for path in ("users", "spots", "guides"):
        assert c.get(f"/api/admin/{path}", headers=_auth(u1)).status_code == 403
        assert c.get(f"/api/admin/{path}").status_code == 401
    assert c.patch("/api/admin/users/1?is_active=false", headers=_auth(u1)).status_code == 403
    assert c.patch("/api/admin/spots/1", json={"is_free": False}, headers=_auth(u1)).status_code == 403


def test_admin_users_and_spots(client):
    c, Session = client
    db = Session()
    admin, u1, s1, s2 = _seed(db)
    db.close()

    # 用户列表+搜索
    users = c.get("/api/admin/users", params={"keyword": "ellen"}, headers=_auth(admin)).json()
    assert users["total"] == 1 and users["items"][0]["username"] == "ellen"
    assert "favorite_count" not in users["items"][0]
    assert c.patch(f"/api/admin/users/{u1.id}", params={"is_active": True, "is_admin": True},
                   headers=_auth(admin)).status_code == 422
    assert c.patch(f"/api/admin/users/{u1.id}", params={"is_admin": True},
                   headers=_auth(admin)).status_code == 422
    assert c.patch(f"/api/admin/users/{u1.id}", params={"is_active": True},
                   json={"is_admin": True}, headers=_auth(admin)).status_code == 422
    # 停用 ellen → ella 登录被拒
    r = c.patch(f"/api/admin/users/{u1.id}", params={"is_active": False}, headers=_auth(admin))
    assert r.json()["is_active"] is False
    assert c.post("/api/auth/login", json={"username": "ellen", "password": "pass123456"}).status_code == 403
    # 不能停用自己
    assert c.patch(f"/api/admin/users/{admin.id}", params={"is_active": False},
                   headers=_auth(admin)).status_code == 400

    # 景点列表
    spots = c.get("/api/admin/spots", headers=_auth(admin)).json()
    assert spots["total"] == 2 and spots["items"][0]["favorite_count"] == 1
    assert c.get("/api/admin/spots", params={"page": 2, "page_size": 1},
                 headers=_auth(admin)).json()["items"][0]["id"] == s2.id
    assert c.patch(f"/api/admin/spots/{s1.id}", json={"is_free": False, "price": 55.0},
                   headers=_auth(admin)).status_code == 422
    assert c.patch(f"/api/admin/spots/{s1.id}", json={"is_free": "false"},
                   headers=_auth(admin)).status_code == 422
    r2 = c.patch(f"/api/admin/spots/{s1.id}", json={"is_free": False},
                 headers=_auth(admin)).json()
    assert r2["is_free"] is False and r2["price"] is None


def test_admin_public_guides_and_removed_features(client):
    c, Session = client
    db = Session()
    admin, u1, s1, _ = _seed(db)
    guide = db.query(Guide).filter_by(title="杭州一日").one()
    guide.spots.append(s1)
    db.add(GuideImage(guide_id=guide.id, image_url="https://example.com/image.jpg", sort_order=0))
    db.add(Guide(user_id=u1.id, title="私人草稿", content="private", city="杭州", is_draft=True))
    db.commit()
    db.close()

    guides = c.get("/api/admin/guides", headers=_auth(admin)).json()
    assert guides["total"] == 1 and guides["items"][0]["author"] == "ellen"
    assert guides["items"][0]["images"] == ["https://example.com/image.jpg"]
    assert guides["items"][0]["spots"][0]["name"] == "西湖"
    assert c.get("/api/admin/guides", params={"keyword": "私人草稿"},
                 headers=_auth(admin)).json()["total"] == 0
    for path in ("favorites", "comments", "ai-plans"):
        assert c.get(f"/api/admin/{path}", headers=_auth(admin)).status_code == 404
    assert c.delete("/api/admin/comments/1", headers=_auth(admin)).status_code == 404
    db = Session()
    assert db.query(Comment).filter_by(is_deleted=False).count() == 1
    assert db.query(Favorite).count() == 1
    assert db.query(AiPlan).count() == 1
    db.close()


def test_confirmed_paid_filter_and_free_switch(client):
    c, Session = client
    db = Session()
    admin, _, free, unknown = _seed(db)
    with_price = Spot(name="已知票价", city="杭州", is_free=False, price=35, amap_id="priced")
    db.add(with_price)
    db.commit()
    priced_id, unknown_id, free_id = with_price.id, unknown.id, free.id
    db.close()

    def filtered(kind):
        response = c.get('/api/spots', params={'is_free': kind}).json()
        return {item['id']: item for item in response['items']}

    assert set(filtered('paid')) == {priced_id}
    assert c.get(f'/api/spots/{unknown_id}').json()['spot']['fee_status'] == 'unknown'
    admin_spots = c.get('/api/admin/spots', headers=_auth(admin)).json()['items']
    assert {s['id']: s['fee_status'] for s in admin_spots} == {
        free_id: 'free', unknown_id: 'unknown', priced_id: 'paid'}
    assert c.patch(f'/api/admin/spots/{unknown_id}', json={'is_free': False},
                   headers=_auth(admin)).json()['fee_status'] == 'paid'
    assert set(filtered('paid')) == {priced_id, unknown_id}
    assert filtered('paid')[unknown_id]['price'] is None
    assert filtered('paid')[unknown_id]['fee_status'] == 'paid'
    # A later session sees the persisted confirmation, and switching back clears it.
    db = Session()
    assert db.get(Spot, unknown_id).paid_confirmed is True
    db.close()
    assert c.patch(f'/api/admin/spots/{unknown_id}', json={'is_free': True},
                   headers=_auth(admin)).json()['fee_status'] == 'free'
    assert unknown_id not in filtered('paid') and unknown_id in filtered('free')
    db = Session()
    assert db.get(Spot, unknown_id).paid_confirmed is False
    db.close()
