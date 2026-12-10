from geoalchemy2 import Geography, Geometry, WKTElement
from sqlalchemy import Float, cast, func, select
from sqlalchemy.orm import Session

from app.models.cafe import Cafe
from app.schemas.cafe import CafeCreate, NearbyCafe, NearbyCafeQuery

INDEX_RADIUS_MARGIN_M = 0.000001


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

    def find_nearby(self, query: NearbyCafeQuery) -> list[NearbyCafe]:
        origin = cast(
            func.ST_SetSRID(func.ST_MakePoint(query.lng, query.lat), 4326),
            Geography("POINT", srid=4326, spatial_index=False),
        )
        point = cast(Cafe.location, Geometry("POINT", srid=4326, spatial_index=False))
        distance = func.ST_Distance(Cafe.location, origin, True, type_=Float).label(
            "distance_m"
        )
        statement = (
            select(
                Cafe.id,
                Cafe.name,
                Cafe.address,
                func.ST_Y(point).label("latitude"),
                func.ST_X(point).label("longitude"),
                Cafe.rating,
                Cafe.price_level,
                Cafe.tags,
                Cafe.google_place_id,
                distance,
            )
            .where(
                func.ST_DWithin(
                    Cafe.location, origin, query.radius + INDEX_RADIUS_MARGIN_M, True
                )
            )
            .order_by(distance, Cafe.id)
            .limit(query.limit + 1)
            .offset(query.offset)
        )
        # Filtering and distance can differ below a micrometer. The wider index
        # predicate keeps boundary matches. Extra rows sort after every match.
        return [
            NearbyCafe.model_validate(row)
            for row in self.session.execute(statement).mappings()
            if row["distance_m"] <= query.radius
        ]
