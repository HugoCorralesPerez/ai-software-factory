"""Helpers for the acceptance tests."""

import re
from typing import Any

_STEP = re.compile(r"\.?([A-Za-z_]\w*)|\[(\d+)\]|\[([A-Za-z_]\w*)=([^\]]+)\]")


def pick(data: Any, path: str) -> Any:
    """Read one value of a JSON answer.

    ``total``, ``[0].amount``, ``items[name=Food].total`` (the item whose name is Food) and
    ``items.length`` are valid paths.
    """
    for name, index, field, value in _STEP.findall(path):
        if index:
            data = data[int(index)]
        elif field:
            matches = [item for item in data if str(item[field]) == value]
            assert matches, f"No item with {field} = {value} in {data}"
            data = matches[0]
        elif name == "length" and isinstance(data, list):
            data = len(data)
        else:
            data = data[name]
    return data
