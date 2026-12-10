from geoalchemy2 import WKTElement
from sqlalchemy.orm import Session

from app.models.cafe import Cafe
from app.schemas.cafe import CafeCreate


class CafeRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, data: CafeCreate) -> Cafe:
        location = WKTElement(f"POINT({data.longitude} {data.latitude})", srid=4326)
        cafe = Cafe(
            name=data.name,
            address=data.address,
            location=location,
            rating=data.rating,
            price_level=data.price_level,
            tags=list(data.tags),
            google_place_id=data.google_place_id,
        )
        self.session.add(cafe)
        self.session.flush()
        return cafe
