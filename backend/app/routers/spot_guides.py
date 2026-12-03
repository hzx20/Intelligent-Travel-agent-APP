"""Read-only links to published guides associated with a single spot."""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import Guide, Spot, guide_spots_table

router = APIRouter(prefix='/api/spots', tags=['spots'])


@router.get('/{spot_id}/guides')
def spot_guides(spot_id: int, response: Response, db: Session = Depends(get_db)):
    if db.get(Spot, spot_id) is None:
        raise HTTPException(404, '景点不存在')
    guides = (db.query(Guide)
              .join(guide_spots_table, guide_spots_table.c.guide_id == Guide.id)
              .filter(guide_spots_table.c.spot_id == spot_id, Guide.is_draft.is_(False))
              .order_by(Guide.created_at.desc(), Guide.id.desc()).all())
    response.headers['Cache-Control'] = 'no-store'
    return {'items': [{'id': g.id, 'title': g.title, 'city': g.city} for g in guides]}
