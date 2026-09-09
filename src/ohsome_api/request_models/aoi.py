import json
from typing import Annotated

import shapely.geometry
from geojson_pydantic import MultiPolygon, Polygon
from pydantic import (
    AfterValidator,
    Field,
    computed_field,
    field_validator,
)
from shapely.validation import explain_validity
from shapely.wkt import loads as load_wkt

from ohsome_api.db.aoi import wkt_to_geometry
from ohsome_api.request_models.config import RequestConfigModel


class BoundingBoxValidationError(ValueError):
    pass


def validate_geometry(
    geom: shapely.geometry.Polygon | shapely.geometry.MultiPolygon,
) -> None:
    if geom.is_empty:
        raise ValueError("Geometry must not be empty.")

    if not geom.is_valid:
        raise ValueError(f"Invalid geometry: {explain_validity(geom)}")


def validate_bbox(value: tuple) -> tuple:
    xmin, ymin, xmax, ymax = value

    if xmin >= xmax or ymin >= ymax:
        raise BoundingBoxValidationError(
            "min coordinate must be smaller than max coordinate."
        )
    if ymin < -90 or ymax > 90:
        raise BoundingBoxValidationError("y coordinate need to be between -90 and 90.")
    if xmin <= -360 or xmax >= 360:
        raise BoundingBoxValidationError(
            "x coordinate need to be between -360 and 360."
        )
    return value


def validate_bbox_string(value: str) -> str:
    try:
        bbox = tuple(float(v) for v in value.split(","))
    except Exception as error:
        raise BoundingBoxValidationError("Invalid Bounding Box.") from error

    if len(bbox) != 4:
        raise BoundingBoxValidationError("Invalid Bounding Box.")

    validate_bbox(bbox)
    return value


def validate_wkt(value: str) -> str:
    try:
        geom = load_wkt(value)
    except Exception as e:
        raise ValueError(f"Invalid WKT: {e}") from e
    if not isinstance(geom, (shapely.geometry.Polygon, shapely.geometry.MultiPolygon)):
        raise ValueError("Geometry must be Polygon or MultiPolygon.")  # noqa: TRY004
    validate_geometry(geom)
    return value


def validate_geojson(value: Polygon | MultiPolygon) -> Polygon | MultiPolygon:
    try:
        geom = shapely.geometry.shape(value.model_dump())
    except Exception as e:
        raise ValueError(f"Invalid GeoJSON: {e}") from e
    validate_geometry(geom)
    return value


def transform_bbox_to_wkt(value: BBox) -> str:
    xmin, ymin, xmax, ymax = value

    if (xmax - xmin) >= 360:
        xmin, xmax = -180.0, 180.0
    if xmin >= -180 and xmax <= 180:
        return Polygon.from_bounds(xmin, ymin, xmax, ymax).wkt

    polys = []
    if xmin < -180:
        polys.append(Polygon.from_bounds(xmin + 360, ymin, 180, ymax).coordinates)
        polys.append(Polygon.from_bounds(-180, ymin, xmax, ymax).coordinates)
    if xmax > 180:
        polys.append(Polygon.from_bounds(xmin, ymin, 180, ymax).coordinates)
        polys.append(Polygon.from_bounds(-180, ymin, xmax - 360, ymax).coordinates)

    return MultiPolygon(coordinates=polys, type="MultiPolygon").wkt


BBox = Annotated[
    tuple[float, float, float, float],
    Field(
        title="Bounding Box (BBOX)",
        description="xmin, ymin, xmax, ymax",
        json_schema_extra={
            "example": [8.68812, 49.40390, 8.72362, 49.41582],
        },
    ),
    AfterValidator(validate_bbox),
]


BBoxQuery = Annotated[
    str,
    Field(
        title="Bounding Box (BBOX)",
        description="xmin, ymin, xmax, ymax",
        json_schema_extra={"example": "8.68812,49.40390,8.72362,49.41582"},
    ),
    AfterValidator(validate_bbox_string),
]

WKT = Annotated[
    str,
    Field(
        title="Well Known Text (WKT)",
        description="As geometry type only POLYGON or MULTIPOLYGON is allowed.",
        json_schema_extra={
            "example": "POLYGON ((8.72362 49.41582,8.68812 49.41582,8.68812 49.4039,8.72362 49.4039,8.72362 49.41582))"  # noqa: E501
        },
        min_length=1,
    ),
    AfterValidator(validate_wkt),
]

GeoJSONGeometry = Annotated[
    Polygon | MultiPolygon,
    Field(
        title="GeoJSON Geometry",
        description="As geometry type only Polygon or MultiPolygon is allowed.",
        json_schema_extra={
            "example": {
                "type": "Polygon",
                "coordinates": [
                    [
                        [8.72362, 49.41582],
                        [8.68812, 49.41582],
                        [8.68812, 49.40390],
                        [8.72362, 49.40390],
                        [8.72362, 49.41582],
                    ]
                ],
            },
        },
    ),
    AfterValidator(validate_geojson),
]


# TODO: Check how many parts of a MultiPolygon
# are presents and reject if more than 500x.
# Should be configurable.
class AoiRequestModel(RequestConfigModel):
    aoi: BBox | GeoJSONGeometry | WKT = Field(
        description=(
            "Area of interest as a GeoJSON Geometry, Bounding Box or Well Known Text "
            "(WGS84, EPSG:4326)."
        ),
    )

    @computed_field()
    @property
    def aoi_wkt(self) -> str:
        # WKT
        if isinstance(self.aoi, str):
            return self.aoi

        # Bbox
        if isinstance(self.aoi, tuple):
            return transform_bbox_to_wkt(self.aoi)

        # GeoJSON
        if isinstance(self.aoi, (Polygon | MultiPolygon)):
            return self.aoi.wkt

        raise TypeError(f"Unsupported AOI type: {type(self.aoi)}")

    def aoi_geom(self) -> shapely.geometry.Polygon | shapely.geometry.MultiPolygon:
        return wkt_to_geometry(self.aoi_wkt)

    @field_validator("aoi", mode="before")
    @classmethod
    def parse_string_input(cls, value: str | list | dict) -> str | list | dict:
        if not isinstance(value, str):
            return value

        value_ = value.strip()
        # Handle GeoJSON or Bbox String (from GET parameters)
        if (value_.startswith("{") and value_.endswith("}")) or (
            value_.startswith("[") and value_.endswith("]")
        ):
            try:
                return json.loads(value_)
            except Exception as e:
                raise ValueError(f"Invalid Bounding Box or GeoJSON string: {e}") from e

        # WKT
        return value


class AoiQueryModel(RequestConfigModel):
    aoi: BBoxQuery

    @computed_field
    @property
    def aoi_wkt(self) -> str:
        bbox = self.aoi.split(",")
        return AoiRequestModel(aoi=bbox).aoi_wkt

    def aoi_geom(self) -> shapely.geometry.Polygon | shapely.geometry.MultiPolygon:
        return wkt_to_geometry(self.aoi_wkt)
