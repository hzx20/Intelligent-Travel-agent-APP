"""Seed only the disposable database created by the browser test fixture."""
import os
from pathlib import Path
import sys

root = Path(os.environ['TRAVEL_DATA_DIR'])
assert root.is_absolute() and root.parent.name.startswith('travel-browser-accounts-')
assert not (root / 'app.db').exists()
assert not os.environ.get('AMAP_API_KEY') and not os.environ.get('ZHIPU_API_KEY')
sys.path.insert(0, str(Path.cwd()))

from app.db.database import init_db, SessionLocal
from app.db.models import Favorite, Guide, GuideImage, Spot, User
from app.security import hash_password

init_db()
with SessionLocal() as db:
    admin = User(username='qa_admin', password_hash=hash_password('admin-test-password'), is_admin=True)
    user = User(username='qa_member', password_hash=hash_password('member-test-password'))
    spot = Spot(name='验收景点', city='杭州', amap_id='QA-ADMIN-SPOT', is_free=True)
    db.add_all([admin, user, spot])
    db.flush()
    guide = Guide(user_id=user.id, title='验收公开攻略', content='验收正文', city='杭州', is_draft=False)
    guide.spots.append(spot)
    db.add_all([Favorite(user_id=user.id, spot_id=spot.id), guide,
                Guide(user_id=user.id, title='验收私密草稿', content='不可显示', is_draft=True)])
    db.flush()
    db.add(GuideImage(guide_id=guide.id, image_url='/travel/qa-image.jpg', sort_order=0))
    db.commit()

import uvicorn
uvicorn.run('app.main:app', host='127.0.0.1', port=18963, log_level='warning')
