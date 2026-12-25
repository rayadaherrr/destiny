"""The shapes the model fills in and the data files follow, and the checks that run after the
model has answered. Shape in the schema, rules in code: a range in a schema makes the model bend
the user's value to fit it, so ranges and dates are checked in check_request() and check_log()."""

import datetime
from typing import Literal

from pydantic import BaseModel, Field

Tag = Literal["food", "beach", "nightlife", "culture", "architecture", "nature"]
Mode = Literal["train", "bus", "flight"]
Weather = Literal["hot", "warm", "mild", "cold"]


class Travel(BaseModel):
    hours: float = Field(description="Travel time in hours, one way")
    cost_eur: float = Field(description="Typical one-way price in euros")
    mode: Mode


class Climate(BaseModel):
    spring: Weather
    summer: Weather
    autumn: Weather
    winter: Weather


class Seasons(BaseModel):
    high: list[int] = Field(description="Months (1-12) when prices are higher")
    low: list[int] = Field(description="Months (1-12) when prices are lower")


class City(BaseModel):
    id: str
    name: str
    country: str
    lat: float = Field(description="Latitude of the city centre, e.g. 41.15 for Porto")
    lon: float = Field(
        description="Longitude of the city centre, e.g. -8.63 for Porto (west of Greenwich is negative)"
    )
    description: str
    avg_night_price_eur: float = Field(
        description="Average Airbnb price per night for the whole place, in euros"
    )
    food_per_day_eur: float = Field(description="Food cost per person per day, in euros")
    activities_per_day_eur: float = Field(description="Activities cost per person per day, in euros")
    tags: list[Tag]
    climate: Climate
    seasons: Seasons


class TripRequest(BaseModel):
    origin: str = Field(description="Starting city id, lowercase. Use 'lisbon' if the user did not say")
    start_date: datetime.date | None = Field(
        description="First day of the trip, or null if the user gave no date"
    )
    end_date: datetime.date | None = Field(
        description="Last day of the trip, or null if the user gave no end date"
    )
    nights: int | None = Field(
        default=None,
        description="Length of the trip in nights when the user gives a length but no specific days: "
        "'a weekend' = 2, 'a week' = 7, '4 days' = 3, '3 nights' = 3. Null if they said no length",
    )
    month: int | None = Field(
        default=None,
        description="Month of the trip, 1 to 12, when the user names a month or a season but no specific "
        "days: 'in May' = 5, 'this summer' = 7, 'at Christmas' = 12. Null if they said no month",
    )
    people: int = Field(description="How many people are travelling, including the user. Use 1 if not said")
    budget_per_person_eur: float | None = Field(
        description="Maximum total spend per person in euros, or null if not given"
    )
    max_travel_hours: float | None = Field(
        description="Maximum one-way travel time in hours, or null if not given"
    )
    destination: str | None = Field(
        description="City id the user wants to go to, e.g. 'paris' or 'rome' (lowercase, typos corrected), or null if they did not name one"
    )
    interests: list[Tag] = Field(
        description=(
            "What the user wants from the trip, from the allowed tags. Empty list if nothing was said. "
            "food = restaurants, eating, local cuisine. "
            "nightlife = bars, clubs, going out. "
            "beach = beaches, sea, swimming. "
            "culture = museums, history, art. "
            "architecture = buildings, monuments. "
            "nature = hiking, parks, mountains."
        )
    )
    climate_wanted: Weather | None = Field(
        description="Weather the user asked for, e.g. 'somewhere warm' -> warm, or null"
    )
    cheaper_than: str | None = Field(
        description="City id the trip should be cheaper than, e.g. 'barcelona', or null"
    )


class TripEstimate(BaseModel):
    city_id: str
    city_name: str
    nights: int = Field(description="Number of nights of the trip")
    people: int = Field(description="Number of people sharing the trip")
    season: Literal["high", "normal", "low"] = Field(description="Price season of the trip's start month")
    travel_eur: float = Field(description="Return travel cost per person, in euros")
    stay_eur: float = Field(description="Accommodation cost per person for the whole trip, shared place")
    food_eur: float = Field(description="Food cost per person for the whole trip")
    activities_eur: float = Field(description="Activities cost per person for the whole trip")
    total_eur: float = Field(description="Total estimated cost per person, in euros")
    nights_assumed: bool = Field(
        default=False, description="True when the user gave no dates and no length, so a default was used"
    )


# ---------------------------------------------------------------- the agent's other arguments
GuideSection = Literal["overview", "see", "eat", "drink", "areas"]


class NoArguments(BaseModel):
    """For tools the model calls without any arguments."""


class LogTrip(BaseModel):
    city: str = Field(
        description="City id of the trip the traveller took, lowercase, one of the known city ids"
    )
    rating: int = Field(
        description="The traveller's rating of the trip, from 1 to 5 stars, exactly as they said it"
    )
    review: str = Field(
        default="", description="What the traveller said about the trip, in their own words. Empty if nothing"
    )
    start_date: datetime.date | None = Field(
        default=None, description="First day of the trip, only if the traveller said it"
    )
    end_date: datetime.date | None = Field(
        default=None, description="Last day of the trip, only if the traveller said it"
    )
    spent_eur: float | None = Field(
        default=None, description="Money the traveller spent on the trip, in euros, only if they said it"
    )


class DeleteTrip(BaseModel):
    id: int = Field(description="The id of one of the traveller's trips, as returned by list_my_trips")


class CityGuide(BaseModel):
    city: str = Field(description="City id, lowercase, one of the known city ids")
    sections: list[GuideSection] = Field(
        default_factory=list,
        description=(
            "Which parts of the guide to read: overview, see (sights), eat (food), drink (bars and "
            "nightlife), areas (neighbourhoods and where to stay). Empty list for all of them."
        ),
    )


# ---------------------------------------------------------------- rules, checked in code
def fix_year(request: TripRequest) -> TripRequest:
    """A trip to plan can't start in the past: move it one year forward. A prompt sentence for
    this failed every run of the evaluation set, so it is code (docs/DEVLOG.md, step 12)."""
    today = datetime.date.today()
    start, end = request.start_date, request.end_date
    while start and start < today:
        start = start.replace(year=start.year + 1)
        end = end.replace(year=end.year + 1) if end else None
    return request.model_copy(update={"start_date": start, "end_date": end})


def check_request(request: TripRequest, today: datetime.date) -> list[str]:
    """The rules a search must pass. An empty list means it may run."""
    problems = []
    if request.people < 1:
        problems.append("people must be at least 1")
    if request.budget_per_person_eur is not None and request.budget_per_person_eur <= 0:
        problems.append("budget is not positive")
    if (request.start_date is None) != (request.end_date is None):
        problems.append("give both dates, or neither")
    if request.nights is not None and request.nights < 1:
        problems.append("a trip is at least 1 night")
    if request.month is not None and not 1 <= request.month <= 12:
        problems.append("the month must be from 1 to 12")
    if request.start_date and request.end_date:
        if request.end_date < request.start_date:
            problems.append("the end date is before the start date")
        if request.start_date < today:
            problems.append("the start date is in the past")
    return problems


def check_log(trip: LogTrip, today: datetime.date, city_ids: set[str]) -> list[str]:
    """The rules a logged trip must pass: the same ones the journal's form checks."""
    problems = []
    if trip.city not in city_ids:
        problems.append(f"{trip.city} is not one of our cities")
    if not 1 <= trip.rating <= 5:
        problems.append("the rating must be from 1 to 5 stars")
    if (trip.start_date is None) != (trip.end_date is None):
        problems.append("give both dates, or neither")
    if trip.start_date and trip.end_date and trip.end_date < trip.start_date:
        problems.append("the end date is before the start date")
    if (trip.start_date and trip.start_date > today) or (trip.end_date and trip.end_date > today):
        problems.append("a logged trip already happened: its dates can't be in the future")
    if trip.spent_eur is not None and trip.spent_eur < 0:
        problems.append("the amount spent can't be negative")
    if len(trip.review) > 500:
        problems.append("the review is longer than 500 characters")
    return problems
