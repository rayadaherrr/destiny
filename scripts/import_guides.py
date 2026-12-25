"""
Import city guides from Wikivoyage into data/guides/<city_id>.md.

Run once, by hand:  uv run python scripts/import_guides.py
Cities that already have a guide are skipped (e.g. lisbon, barcelona, porto).
Read every guide it writes, and fix it, before committing it.
"""

import json
import re
import time
from pathlib import Path

import requests

ROOT = Path(__file__).parent.parent
CITIES_FILE = ROOT / "data" / "cities.json"
GUIDES = ROOT / "data" / "guides"
API = "https://en.wikivoyage.org/w/api.php"
HEADERS = {"User-Agent": "DestinyCapstone/0.1 (NOVA IMS student project)"}
MAX_CHARS = 1500  # the proposal: each section is cut to 1,500 characters

# Our section -> the Wikivoyage sections it can come from (the first one found wins)
SECTIONS = {
    "Overview": ["Understand"],
    "See": ["See"],
    "Eat": ["Eat"],
    "Drink": ["Drink"],
    "Areas": ["Districts", "Orientation", "Get around"],
}

# Cities whose Wikivoyage title is different from their name in cities.json
TITLES = {"las-palmas": "Las Palmas de Gran Canaria"}


def fetch(title):
    """The whole Wikivoyage article as plain text ('' if there is none)."""
    params = {
        "action": "query",
        "prop": "extracts",
        "explaintext": 1,
        "redirects": 1,
        "titles": title,
        "format": "json",
    }
    response = requests.get(API, params=params, headers=HEADERS, timeout=30)
    response.raise_for_status()
    page = next(iter(response.json()["query"]["pages"].values()))
    return page.get("extract", "")


def split_sections(text):
    """Cut the article at its main headings ('== See ==') -> {"See": "...", ...}."""
    parts = re.split(r"^== ([^=].*?) ==\s*$", text, flags=re.MULTILINE)
    return {parts[i].strip(): parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}


def clean(text):
    """Small headings become 'Name:', blank lines are tidied, and the text is cut to MAX_CHARS."""
    text = re.sub(r"^=+ (.*?) =+\s*$", r"\1:", text, flags=re.MULTILINE)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS].rsplit(" ", 1)[0] + " …"
    return text


def main():
    GUIDES.mkdir(exist_ok=True)
    cities = json.loads(CITIES_FILE.read_text(encoding="utf-8"))
    to_check = []
    for city in cities:
        path = GUIDES / f"{city['id']}.md"
        if path.exists():
            print(f"skip   {city['id']} (already has a guide)")
            continue
        title = TITLES.get(city["id"], city["name"])
        time.sleep(2)  # be polite: Wikivoyage blocks programs that ask too fast
        text = fetch(title)
        if not text:
            print(f"MISSING {city['id']}: no Wikivoyage article called '{title}'")
            to_check.append(city["id"])
            continue
        found = split_sections(text)
        lines = [f"# {city['name']}", ""]
        for ours, theirs in SECTIONS.items():
            body = next((found[name] for name in theirs if found.get(name)), "")
            if not body:
                body = "(Not in the source: write this section by hand.)"
                to_check.append(city["id"])
            lines += [f"## {ours}", clean(body), ""]
        url = "https://en.wikivoyage.org/wiki/" + title.replace(" ", "_")
        lines.append(f'Source: Wikivoyage, "{title}", {url} (CC BY-SA 4.0), adapted by Destiny.')
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"wrote  {city['id']}")
    if to_check:
        print("\nCheck these by hand:", sorted(set(to_check)))


if __name__ == "__main__":
    main()
