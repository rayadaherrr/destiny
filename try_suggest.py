"""
Try suggest.py on made-up journals, without the database or Gemini.

Run with:  uv run python try_suggest.py
"""
from suggest import suggest
from tools import load_cities

cities = load_cities()

journals = {
    "1. loves Barcelona and Rome, not Paris": [
        {"city_id": "barcelona", "rating": 5}, {"city_id": "rome", "rating": 4}, {"city_id": "paris", "rating": 2}],
    "2. loves Berlin and Amsterdam": [
        {"city_id": "berlin", "rating": 5}, {"city_id": "amsterdam", "rating": 5}],
    "3. only one loved trip": [{"city_id": "rome", "rating": 5}],
    "4. empty journal": [],
}

for name, trips in journals.items():
    result = suggest(trips, cities)
    print(name, "| based on journal:", result["based_on_journal"])
    for s in result["suggestions"]:
        print(f"   {s['city']:10} €{s['per_day_eur']}/day  {s['reason']}")

# 5. Same journal as 1, but they told us they want to travel in July: summer weather is used
result = suggest(journals["1. loves Barcelona and Rome, not Paris"], cities, travel_month=7)
print("5. like 1, travelling in July | based on journal:", result["based_on_journal"])
for s in result["suggestions"]:
    print(f"   {s['city']:10} €{s['per_day_eur']}/day  {s['reason']}")