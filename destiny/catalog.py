"""The files the app only reads: the city dataset (data/cities.json) and the city guides.

They are committed to the repository, so they need no database and survive every redeploy.
"""

import functools
import json

from destiny import config
from destiny.schemas import City

CITIES_FILE = config.DATA_DIR / "cities.json"


@functools.cache  # the file never changes while the app runs: read and validate it once
def _cities() -> tuple[City, ...]:
    with open(CITIES_FILE, encoding="utf-8") as f:
        return tuple(City.model_validate(c) for c in json.load(f))


def load_cities() -> list[City]:
    """Every city we cover, in the order of cities.json."""
    return list(_cities())


def city_by_id() -> dict[str, City]:
    return {city.id: city for city in _cities()}


# ---------------------------------------------------------------- city guides
GUIDES_DIR = config.DATA_DIR / "guides"


def load_guide(city_id: str) -> dict[str, str] | None:
    """One city's guide, data/guides/<city_id>.md, as {section: text}. None if there is no file.

    The file has a "# City" title, a "Source:" line, then "## Overview", "## See", "## Eat",
    "## Drink" and "## Areas" sections. The city id picks the file: 40 guides need no search."""
    path = GUIDES_DIR / f"{city_id}.md"
    if not path.is_file():
        return None
    sections: dict[str, list[str]] = {"source": []}
    current = "source"
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            current = line[3:].strip().lower()
            sections[current] = []
        elif line.startswith("# "):
            continue
        else:
            sections[current].append(line)
    guide = {name: "\n".join(lines).strip() for name, lines in sections.items()}
    guide["source"] = guide["source"].removeprefix("Source:").strip()
    return guide
