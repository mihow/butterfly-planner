"""Registry and figure models.

Kinds (see docs/contract.md):
- ``measured``: observed, or taken as published by the source.
- ``modelled``: computed here from measured inputs by a stated method.
- ``estimated``: order of magnitude, wide uncertainty.
"""

from __future__ import annotations

import datetime as dt  # noqa: TC003 - pydantic resolves the annotation at runtime
import tomllib
from typing import TYPE_CHECKING, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator

if TYPE_CHECKING:
    from pathlib import Path

Kind = Literal["measured", "modelled", "estimated"]


class Source(BaseModel):
    id: str
    name: str
    publisher: str
    url: str
    license: str
    used_for: str
    ttl_days: float | None = None
    # For a vendored copy (``file:`` url): where and when it came from upstream.
    upstream_url: str | None = None
    upstream_retrieved: dt.date | None = None
    # The publisher's licence or use policy, and the credit line it asks for.
    license_url: str | None = None
    attribution: str | None = None
    # The catalogue entry this source was copied from (catalog/<theme>.toml), if any.
    catalog_id: str | None = None
    # "project": made in this project (a hand-edited input), so it has no upstream.
    origin: Literal["upstream", "project"] = "upstream"


class Method(BaseModel):
    id: str
    summary: str
    code: str


class Registry(BaseModel):
    sources: list[Source] = Field(default_factory=list, alias="source")
    methods: list[Method] = Field(default_factory=list, alias="method")

    model_config = ConfigDict(populate_by_name=True)

    @classmethod
    def load(cls, path: Path) -> Registry:
        with path.open("rb") as f:
            return cls.model_validate(tomllib.load(f))

    @model_validator(mode="after")
    def _unique(self) -> Registry:
        for what, ids in (
            ("source", [s.id for s in self.sources]),
            ("method", [m.id for m in self.methods]),
        ):
            dupes = {i for i in ids if ids.count(i) > 1}
            if dupes:
                raise ValueError(f"duplicate {what} ids: {sorted(dupes)}")
        return self

    def source(self, source_id: str) -> Source:
        for s in self.sources:
            if s.id == source_id:
                return s
        raise KeyError(f"unknown source {source_id!r}; add it to sources.toml")

    def method(self, method_id: str) -> Method:
        for m in self.methods:
            if m.id == method_id:
                return m
        raise KeyError(f"unknown method {method_id!r}; add it to sources.toml")


class Figure(BaseModel):
    """One number (``value``) or a set of numbers keyed by ``values_kind`` (``values``).

    Values are raw SI with ``unit``; the site formats them (``Site.fmt``).
    """

    model_config = ConfigDict(populate_by_name=True)

    id: str
    label: str
    value: int | float | None = None
    values: dict[str, int | float | None] | None = None
    values_kind: str | None = None
    unit: str
    kind: Kind
    source_ids: list[str]
    method_id: str | None = None
    from_: list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices("from_", "from"),
        serialization_alias="from",
    )
    note: str | None = None

    @model_validator(mode="after")
    def _shape(self) -> Figure:
        if (self.value is None) == (self.values is None):
            raise ValueError(f"{self.id}: give exactly one of value or values")
        if self.values is not None and not self.values_kind:
            raise ValueError(f"{self.id}: values needs values_kind (what the keys are)")
        if self.kind != "measured" and not self.method_id:
            raise ValueError(f"{self.id}: a {self.kind} figure needs method_id")
        return self

    def to_json(self) -> dict[str, object]:
        return self.model_dump(by_alias=True, exclude_none=True)
