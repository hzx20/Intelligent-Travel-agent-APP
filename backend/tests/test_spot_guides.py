from app.db.models import Guide, Spot, User


def test_only_published_guides_linked_to_spot_are_listed(client):
    c, session = client
    with session() as db:
        author = User(username='guide-author', password_hash='hash')
        target = Spot(name='目标', city='杭州', amap_id='target')
        other = Spot(name='其他', city='杭州', amap_id='other')
        db.add_all([author, target, other])
        db.flush()
        db.add_all([
            Guide(user_id=author.id, title='关联公开', content='内容', city='杭州', is_draft=False, spots=[target]),
            Guide(user_id=author.id, title='关联草稿', content='私人内容', city='杭州', is_draft=True, spots=[target]),
            Guide(user_id=author.id, title='无关公开', content='内容', city='杭州', is_draft=False, spots=[other]),
        ])
        db.commit()
        target_id = target.id
    result = c.get(f'/api/spots/{target_id}/guides')
    assert result.status_code == 200
    assert [item['title'] for item in result.json()['items']] == ['关联公开']
    assert c.get('/api/spots/999999/guides').status_code == 404
