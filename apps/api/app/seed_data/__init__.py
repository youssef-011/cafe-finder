"""Versioned catalogue snapshots used by the offline demonstration command."""

from pathlib import Path

from pydantic import BaseModel, Field, TypeAdapter

from app.schemas.cafe import CafeCreate

DATA = Path(__file__).parent


class OsmCafe(BaseModel):
    node_id: int = Field(gt=0)
    name: str
    district: str
    street: str | None = None
    latitude: float
    longitude: float
    tags: list[str]

    def cafe(self) -> CafeCreate:
        area = f"{self.district}, Cairo"
        return CafeCreate(
            name=self.name,
            address=f"{self.street}, {area}" if self.street is not None else area,
            latitude=self.latitude,
            longitude=self.longitude,
            tags=[
                "openstreetmap",
                self.district.casefold().replace(" ", "-"),
                *self.tags,
            ],
        )


class OsmSnapshot(BaseModel):
    cafes: list[OsmCafe]


class DemoCafe(CafeCreate):
    key: str = Field(pattern=r"^[a-z0-9-]+$")
    google_place_id: None = None


def load_catalogue() -> dict[str, CafeCreate]:
    osm = OsmSnapshot.model_validate_json((DATA / "cairo_osm.json").read_bytes())
    demo = TypeAdapter(list[DemoCafe]).validate_json(
        (DATA / "cairo_demo.json").read_bytes()
    )
    catalogue = {f"osm-{row.node_id}": row.cafe() for row in osm.cafes}
    catalogue.update({f"demo-{row.key}": row for row in demo})
    if len(catalogue) != len(osm.cafes) + len(demo):
        raise ValueError("Seed catalogue keys must be unique.")
    return catalogue
