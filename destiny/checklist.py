"""Checklists for a planned trip, made from the city's guide (data/guides/<city id>.md).

Each list line of the guide becomes one item: "- Ribeira: the riverside quarter..." -> "Ribeira".
In code, not by the model: the same checklist every time, and nothing invented.
"""

from destiny.catalog import load_guide

# checklist group -> (the guide sections it is made from, the words in front of each item)
GROUPS = {
    "Places to visit": (["see"], ""),
    "Food and drink": (["eat", "drink"], ""),
    "Activities": (["areas"], "Explore "),
}


def list_items(text: str) -> list[str]:
    """The name at the start of each "- Name: description" line. Other lines are skipped."""
    names = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("- "):
            names.append(line[2:].split(":", 1)[0].strip())
    return names


def checklist(city_id: str) -> dict[str, list[str]]:
    """{group: [items]} for one city, or {} if the city has no guide."""
    guide = load_guide(city_id)
    if guide is None:
        return {}
    return {
        group: [prefix + name for section in sections for name in list_items(guide.get(section, ""))]
        for group, (sections, prefix) in GROUPS.items()
    }
