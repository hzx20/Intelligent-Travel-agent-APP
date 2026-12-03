"""攻略写入和广场入口已停用，历史记录不得因此改变。"""
from uuid import uuid4

import pytest

from app.db.models import Guide, GuideCreationRequest, GuideImage, Spot, User
from app.security import create_token


@pytest.mark.parametrize("admin", [False, True])
def test_removed_guide_write_endpoints_cannot_change_existing_data(client, admin):
    c, sessions = client
    request_id = str(uuid4())
    with sessions() as db:
        user = User(username="guide_owner", password_hash="x", is_admin=admin)
        spot = Spot(name="西湖", city="杭州", amap_id="west")
        db.add_all([user, spot])
        db.flush()
        guide = Guide(user_id=user.id, title="历史攻略", content="原有正文", city="杭州",
                      is_draft=False, spots=[spot],
                      images=[GuideImage(image_url="https://img/a.jpg", sort_order=0)])
        db.add(guide)
        db.flush()
        db.add(GuideCreationRequest(user_id=user.id, request_id=request_id,
                                    payload_hash="old", guide_id=guide.id))
        db.commit()
        gid, uid, revision, spot_id = guide.id, user.id, guide.revision, spot.id
    auth = {"Authorization": f"Bearer {create_token(uid)}"}
    body = {"title": "新标题", "content": "改后的内容", "city": "成都",
            "request_id": request_id, "version": 1, "revision": revision,
            "images": [], "spot_ids": []}

    for path in ("/api/guides", "/api/guides/create"):
        assert c.post(path, headers=auth, json=body).status_code in (404, 405)
    for path in (f"/api/guides/{gid}", f"/api/guides/{gid}/content"):
        assert c.patch(path, headers=auth, json=body).status_code in (404, 405)
        assert c.delete(path, headers=auth, params={"version": 1, "revision": revision}).status_code in (404, 405)

    with sessions() as db:
        saved = db.get(Guide, gid)
        assert (saved.title, saved.content, saved.city, saved.version, saved.revision) == (
            "历史攻略", "原有正文", "杭州", 1, revision
        )
        assert [image.image_url for image in saved.images] == ["https://img/a.jpg"]
        assert [spot.id for spot in saved.spots] == [spot_id]
        assert db.query(Guide).count() == db.query(GuideImage).count() == 1
        receipt = db.query(GuideCreationRequest).one()
        assert (receipt.guide_id, receipt.request_id, receipt.payload_hash) == (gid, request_id, "old")


def test_removed_guide_index_and_write_capabilities_are_not_exposed(client):
    c, _ = client
    assert c.get("/api/guides").status_code in (404, 405)
    assert c.get("/api/guides?keyword=成都").status_code in (404, 405)
    assert c.get("/api/guides/write-capabilities").status_code != 200
