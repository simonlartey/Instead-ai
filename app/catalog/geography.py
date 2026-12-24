"""PostGIS points, without another dependency."""

from typing import Any

from sqlalchemy import TypeCoerce, func, type_coerce
from sqlalchemy.dialects.postgresql.base import ischema_names
from sqlalchemy.types import UserDefinedType


# Longitude and latitude on the shape of the Earth, as GPS uses them.
SRID = 4326


class Geography(UserDefinedType):
    """A place on the Earth. PostGIS measures from it in meters."""

    cache_ok = True

    def __init__(self, kind: str = "Point", srid: int = SRID) -> None:
        self.kind = kind
        self.srid = int(srid)

    def get_col_spec(self, **_: Any) -> str:
        return f"geography({self.kind},{self.srid})"


# So that Alembic knows the type when it reads a table.
ischema_names["geography"] = Geography


def make_point(latitude: float, longitude: float) -> TypeCoerce[Any]:
    # Longitude comes first in PostGIS.
    return type_coerce(
        func.geography(
            func.ST_SetSRID(func.ST_MakePoint(longitude, latitude), SRID)
        ),
        Geography(),
    )
