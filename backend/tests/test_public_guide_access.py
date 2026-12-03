from app.db.models import Guide, GuideImage, Spot, User
from app.security import create_token


def test_only_published_guides_are_readable_and_old_write_routes_are_unavailable(client):
    c, sessions = client
    with sessions() as db:
        author = User(username='public_guide_author', password_hash='x', nickname='作者')
        spot = Spot(name='西湖', city='杭州', amap_id='guide-public-spot')
        db.add_all([author, spot]); db.flush()
        public = Guide(user_id=author.id, title='公开攻略', content='正文', city='杭州', is_draft=False)
        draft = Guide(user_id=author.id, title='私人草稿', content='草稿', is_draft=True)
        public.spots.append(spot)
        db.add_all([public, draft]); db.flush()
        db.add(GuideImage(guide_id=public.id, image_url='https://example.test/guide.jpg', sort_order=0))
        db.commit()
        public_id, draft_id, author_id = public.id, draft.id, author.id
    auth = {'Authorization': f'Bearer {create_token(author_id)}'}
    result = c.get(f'/api/guides/{public_id}')
    assert result.status_code == 200
    assert result.json()['spots'][0]['id'] == spot.id
    assert result.json()['images'] == ['https://example.test/guide.jpg']
    assert c.get(f'/api/guides/{draft_id}').status_code == 404
    assert c.get(f'/api/guides/{draft_id}', headers=auth).status_code == 404
    assert c.get('/api/guides').status_code in (404, 405)
    assert c.post('/api/guides', headers=auth, json={'title': '新攻略', 'content': '正文'}).status_code in (404, 405)
    assert c.patch(f'/api/guides/{public_id}', headers=auth, json={}).status_code == 405
    assert c.delete(f'/api/guides/{public_id}', headers=auth).status_code == 405
