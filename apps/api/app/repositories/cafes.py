from uuid import UUID

from geoalchemy2 import Geography, Geometry, WKTElement
from sqlalchemy import Float, Text, cast, func, select
from sqlalchemy.dialects.postgresql import ARRAY, array
from sqlalchemy.orm import Session

from app.models.cafe import Cafe
from app.schemas.cafe import (
    CafeCreate,
    CafeResponse,
    CafeSearchQuery,
    NearbyCafe,
    NearbyCafeQuery,
)

INDEX_RADIUS_MARGIN_M = 0.000001
_point = cast(Cafe.location, Geometry("POINT", srid=4326, spatial_index=False))
CAFE_RESPONSE_COLUMNS = (
    Cafe.id,
    Cafe.name,
    Cafe.address,
    func.ST_Y(_point).label("latitude"),
    func.ST_X(_point).label("longitude"),
    Cafe.rating,
    Cafe.price_level,
    Cafe.tags,
    Cafe.google_place_id,
)


class CafeRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, data: CafeCreate, *, cafe_id: UUID | None = None) -> Cafe:
        location = WKTElement(f"POINT({data.longitude} {data.latitude})", srid=4326)
        cafe = Cafe(
            id=cafe_id,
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

    def get(self, cafe_id: UUID) -> CafeResponse | None:
        row = (
            self.session.execute(
                select(*CAFE_RESPONSE_COLUMNS).where(Cafe.id == cafe_id)
            )
            .mappings()
            .one_or_none()
        )
        return CafeResponse.model_validate(row) if row is not None else None

    def search(self, query: CafeSearchQuery) -> list[CafeResponse]:
        statement = select(*CAFE_RESPONSE_COLUMNS)
        if query.q is not None:
            prefix = query.q.replace("/", "//").replace("%", "/%").replace("_", "/_")
            statement = statement.where(
                func.lower(Cafe.name).like(func.lower(prefix + "%"), escape="/")
            )
        if query.tag is not None:
            tags = func.cafe_search_tags(Cafe.tags, type_=ARRAY(Text()))
            statement = statement.where(
                tags.contains(array([func.lower(query.tag)], type_=Text()))
            )
        if query.min_rating is not None:
            statement = statement.where(Cafe.rating >= query.min_rating)
        if query.price_level is not None:
            statement = statement.where(Cafe.price_level == query.price_level)
        if query.sort == "rating":
            statement = statement.order_by(Cafe.rating.desc().nulls_last())
        statement = (
            statement.order_by(func.lower(Cafe.name), Cafe.id)
            .limit(query.limit + 1)
            .offset(query.offset)
        )
        return [
            CafeResponse.model_validate(row)
            for row in self.session.execute(statement).mappings()
        ]

    def find_nearby(self, query: NearbyCafeQuery) -> list[NearbyCafe]:
        origin = cast(
            func.ST_SetSRID(func.ST_MakePoint(query.lng, query.lat), 4326),
            Geography("POINT", srid=4326, spatial_index=False),
        )
        distance = func.ST_Distance(Cafe.location, origin, True, type_=Float).label(
            "distance_m"
        )
        statement = (
            select(*CAFE_RESPONSE_COLUMNS, distance)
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
