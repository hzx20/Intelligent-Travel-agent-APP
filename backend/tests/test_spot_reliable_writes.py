from concurrent.futures import ThreadPoolExecutor
from app.db.models import Comment, Favorite, SpotFavoriteState, Spot, User
from test_trips import account

def setup(client):
    c,sessions=client;auth=account(c,'spot_reliable')
    with sessions() as db:
        a,b=Spot(name='景点A',city='杭州',amap_id='reliable-A'),Spot(name='景点B',city='杭州',amap_id='reliable-B')
        db.add_all([a,b]);db.commit();return c,sessions,auth,f'/api/spots/{a.id}',f'/api/spots/{b.id}'

def test_historical_comments_remain_stored_but_are_not_exposed_or_writable(client):
    c,sessions,auth,path,_=setup(client)
    with sessions() as db:
        user=db.query(User).filter_by(username='spot_reliable').one()
        db.add(Comment(user_id=user.id,spot_id=int(path.split('/')[-1]),content='保留的历史评论'))
        db.commit()
    assert c.get('/api/spots/write-capabilities').status_code==401
    assert c.get('/api/spots/write-capabilities',headers=auth).json()['idempotent_comments'] is False
    assert 'comments' not in c.get(path,headers=auth).json()
    for suffix in ('/comments','/comments/create'):
        assert c.post(path+suffix,headers=auth,json={'content':'新评论'}).status_code in (404,405)
    with sessions() as db:assert db.query(Comment).one().content=='保留的历史评论'

def test_favorite_desired_state_replays_without_toggling_and_rejects_old_opposite(client):
    c,sessions,auth,path,_=setup(client)
    assert c.post(path+'/favorite',headers=auth).status_code==428
    first=c.put(path+'/favorite-state',headers=auth,json={'favorited':True,'version':0})
    repeated=c.put(path+'/favorite-state',headers=auth,json={'favorited':True,'version':0})
    assert first.status_code==repeated.status_code==200 and first.json()==repeated.json()
    assert first.json()['favorite_version']==1 and first.json()['favorite_count']==1
    assert c.put(path+'/favorite-state',headers=auth,json={'favorited':False,'version':1}).status_code==200
    assert c.put(path+'/favorite-state',headers=auth,json={'favorited':True,'version':0}).status_code==409
    assert c.put(path+'/favorite-state',headers=auth,json={'favorited':False,'version':999}).status_code==409
    current=c.get(path+'/favorite-state',headers=auth)
    assert current.headers['cache-control']=='no-store' and current.json()=={'favorited':False,'favorite_count':0,'favorite_version':2}
    assert c.get(path,headers=auth).json()['favorite_version']==2
    with sessions() as db:assert db.query(Favorite).count()==0 and db.query(SpotFavoriteState).one().version==2

def test_concurrent_same_favorite_intent_creates_one_row_and_increments_once(client):
    c,sessions,auth,path,_=setup(client)
    for desired,version in [(True,0),(False,1)]:
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses=list(pool.map(lambda _:c.put(path+'/favorite-state',headers=auth,json={'favorited':desired,'version':version}),range(2)))
        assert all(r.status_code==200 for r in responses)
        assert all(r.json()['favorite_version']==version+1 for r in responses)
    with sessions() as db:assert db.query(Favorite).count()==0 and db.query(SpotFavoriteState).count()==1

def test_legacy_favorite_is_adopted_and_account_states_are_separate(client):
    c,sessions,auth,path,_=setup(client);other=account(c,'other_favorite')
    with sessions() as db:
        db.add(Favorite(user_id=db.query(User).filter_by(username='spot_reliable').one().id,spot_id=int(path.split('/')[-1])));db.commit()
    before=c.get(path+'/favorite-state',headers=auth)
    assert before.json()=={'favorited':True,'favorite_count':1,'favorite_version':0}
    assert c.put(path+'/favorite-state',headers=auth,json={'favorited':False,'version':0}).json()['favorite_version']==1
    assert c.get(path+'/favorite-state',headers=other).json()['favorite_version']==0
    assert c.put(path+'/favorite-state',json={'favorited':True,'version':0}).status_code==401
    assert c.post(path+'/favorite',headers=auth,json={'favorited':True,'version':1}).json()['favorite_version']==2
    assert len(c.get('/api/me/favorites',headers=auth).json())==1
