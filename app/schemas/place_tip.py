import re
import unicodedata
from dataclasses import dataclass
from typing import Any


MAX_LOOKUP_PLACES = 20


class TipValidationError(ValueError):
    """Raised when tip data is invalid."""


def _clean_text(value: Any, *, label: str, max_length: int) -> str:
    if not isinstance(value, str):
        raise TipValidationError(f"{label} must be a string.")

    # Tips are shown as one paragraph, so line breaks become spaces.
    text = re.sub(r" *[\r\n][ \r\n]*", " ", value).strip()

    if not text:
        raise TipValidationError(f"{label} is required.")

    # Cs is half of a broken character, which cannot be stored.
    if any(
        unicodedata.category(character) in {"Cc", "Cs"}
        for character in text
    ):
        raise TipValidationError(
            f"{label} contains characters that are not allowed."
        )

    if len(text) > max_length:
        raise TipValidationError(
            f"{label} must be {max_length} characters or fewer."
        )

    return text


def parse_place_ids(data: Any) -> list[str]:
    """Return the validated place IDs of a lookup request."""

    place_ids = (
        data.get("place_ids") if isinstance(data, dict) else None
    )

    if (
        not isinstance(place_ids, list)
        or not 1 <= len(place_ids) <= MAX_LOOKUP_PLACES
    ):
        raise TipValidationError(
            f"Send between 1 and {MAX_LOOKUP_PLACES} place IDs."
        )

    return [
        _clean_text(place_id, label="Place ID", max_length=255)
        for place_id in place_ids
    ]


@dataclass(frozen=True)
class PlaceTipSubmission:
    """Validated tip sent by a student."""

    place_id: str
    place_name: str
    text: str

    @classmethod
    def from_dict(cls, data: Any) -> "PlaceTipSubmission":
        if not isinstance(data, dict):
            raise TipValidationError(
                "Request body must be a JSON object."
            )

        return cls(
            place_id=_clean_text(
                data.get("place_id"),
                label="Place ID",
                max_length=255,
            ),
            place_name=_clean_text(
                data.get("place_name"),
                label="Place name",
                max_length=200,
            ),
            text=_clean_text(
                data.get("text"),
                label="Tip",
                max_length=280,
            ),
        )
