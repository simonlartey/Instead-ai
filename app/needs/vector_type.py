"""A pgvector column, without another dependency."""

from collections.abc import Callable
from typing import Any

from sqlalchemy.dialects.postgresql.base import ischema_names
from sqlalchemy.types import UserDefinedType


# What all-MiniLM-L6-v2 returns for each sentence.
LENGTH = 384


class Vector(UserDefinedType):
    cache_ok = True

    def __init__(self, length: int = LENGTH) -> None:
        self.length = int(length)

    def get_col_spec(self, **_: Any) -> str:
        return f"vector({self.length})"

    def bind_processor(self, dialect: Any) -> Callable[[Any], str | None]:
        return lambda value: (
            None if value is None else f"[{','.join(map(str, value))}]"
        )

    def result_processor(
        self, dialect: Any, coltype: Any
    ) -> Callable[[Any], list[float] | None]:
        return lambda value: (
            None
            if value is None
            else [float(number) for number in value[1:-1].split(",")]
        )


# So that Alembic knows the type when it reads a table.
ischema_names["vector"] = Vector
