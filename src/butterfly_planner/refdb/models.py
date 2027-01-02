"""Row models for the reference tables.

Each model mirrors one table in ``schema.sql``. Unknown keys are rejected so a
typo in a table file fails the build instead of being dropped.
"""

from __future__ import annotations

from datetime import date  # noqa: TC003 - pydantic needs it at runtime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SLUG = r"^[a-z0-9]+(_[a-z0-9]+)*$"
URL = r"^https?://\S+$"


class Row(BaseModel):
    """Base for all reference rows."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_min_length=1)


class Source(Row):
    """A publication, dataset, API, website or group this project draws on."""

    id: str = Field(pattern=SLUG)
    name: str
    kind: Literal["api", "dataset", "publication", "book", "newsletter", "website", "calendar"]
    publisher: str
    url: str = Field(pattern=URL)
    summary: str
    topics: list[str] = Field(min_length=1)
    regions: list[str] = Field(min_length=1)
    #: in_use = called by current code; stub = placeholder module exists;
    #: seeded = rows in these tables come from it; candidate = not used yet.
    status: Literal["in_use", "stub", "seeded", "candidate"]
    #: open = nothing found that forbids scripts; no_ai = robots.txt refuses AI
    #: crawlers; blocked = robots.txt or the server refuses scripts generally;
    #: unknown = not checked; offline = print only.
    script_access: Literal["open", "no_ai", "blocked", "unknown", "offline"]
    license: str | None = None
    citation: str | None = None
    used_in: str | None = None
    checked_on: date | None = None
    notes: str | None = None


class Place(Row):
    """A place named by a source. Coordinates only when the source gives them."""

    id: str = Field(pattern=SLUG)
    name: str
    state: Literal["OR", "WA"]
    lat: float | None = Field(default=None, ge=41.9, le=49.1)
    lon: float | None = Field(default=None, ge=-125.0, le=-116.4)
    access: str | None = None
    notes: str | None = None
    source_id: str

    @model_validator(mode="after")
    def _both_coordinates(self) -> Place:
        if (self.lat is None) != (self.lon is None):
            raise ValueError("give both lat and lon, or neither")
        return self


class Event(Row):
    """A dated walk, count, talk or festival."""

    id: str = Field(pattern=SLUG)
    name: str
    kind: Literal["count", "walk", "talk", "festival", "conference"]
    start_date: date
    end_date: date | None = None
    #: announced = published by the organiser; held / cancelled = past outcome.
    status: Literal["announced", "held", "cancelled"]
    place_id: str | None = None
    url: str = Field(pattern=URL)
    notes: str | None = None
    source_id: str

    @model_validator(mode="after")
    def _ends_after_start(self) -> Event:
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("end_date is before start_date")
        return self


class ButterflyCount(Row):
    """Headline totals from one organised count day."""

    place_id: str
    count_date: date
    species: int = Field(ge=0)
    individuals: int = Field(ge=0)
    observers: int | None = Field(default=None, ge=1)
    url: str = Field(pattern=URL)
    notes: str | None = None
    source_id: str
