import json
from typing import Any


def load_json_reply(text: str) -> Any:
    """Read a JSON reply, also when it is wrapped in a code block."""

    text = text.strip()

    if text.startswith("```"):
        text = text.strip("`").removeprefix("json")

    return json.loads(text)
