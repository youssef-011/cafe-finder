from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


def validate_place_id(value: str) -> str:
    if (
        not value
        or value in {".", ".."}
        or any(char.isspace() or not char.isprintable() for char in value)
    ):
        raise ValueError("Invalid place ID")
    return value


type PlaceId = Annotated[str, AfterValidator(validate_place_id)]


class PlaceDetailsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    place_id: PlaceId = Field(repr=False)


class PlaceIdentifier(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, hide_input_in_errors=True)

    id: PlaceId = Field(repr=False)


class PlaceIdCacheEntry(PlaceIdentifier):
    """The complete set of fields eligible for the Places cache."""

    model_config = ConfigDict(extra="forbid")


class LocalizedText(BaseModel):
    model_config = ConfigDict(strict=True, hide_input_in_errors=True)

    text: str
    language_code: str | None = Field(default=None, alias="languageCode")


class PlaceLocation(BaseModel):
    model_config = ConfigDict(strict=True, hide_input_in_errors=True)

    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)


class PlaceAttribution(BaseModel):
    model_config = ConfigDict(strict=True, hide_input_in_errors=True)

    provider: str
    provider_uri: str | None = Field(default=None, alias="providerUri")


class GooglePlaceDetails(PlaceIdentifier):
    """Live provider content, separate from the independently sourced Cafe schema."""

    display_name: LocalizedText | None = Field(default=None, alias="displayName")
    formatted_address: str | None = Field(default=None, alias="formattedAddress")
    location: PlaceLocation | None = None
    attributions: list[PlaceAttribution] = Field(default_factory=list)
