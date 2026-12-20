"""All data shapes Noisegate reads and writes."""

from datetime import date, datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, field_validator, model_validator

Tier = Literal["official", "established", "community"]
CategoryKey = Literal["frontier", "building", "quality", "learning"]
ItemType = Literal["article", "paper", "release", "tutorial", "course", "certification", "video"]
Level = Literal["beginner", "intermediate", "advanced"]

CATEGORY_LABELS: dict[str, str] = {
    "frontier": "Frontier models & AI advances",
    "building": "Building with AI",
    "quality": "AI in quality engineering",
    "learning": "Learning path & certifications",
}

PRICED_TYPES = {"course", "certification"}


def _check_http(url: str) -> str:
    if not url.startswith(("http://", "https://")):
        raise ValueError(f"not an http(s) URL: {url!r}")
    return url


class Source(BaseModel):
    name: str
    url: str
    category: CategoryKey
    tier: Tier
    max_items: int = 10
    kind: Literal["feed", "github_releases"] = "feed"  # github_releases: url is a GitHub API releases URL

    _url = field_validator("url")(_check_http)


class SourcesConfig(BaseModel):
    sources: list[Source]
    paywalled_domains: list[str] = []
    training_allowlist: list[str] = []


class RawItem(BaseModel):
    title: str
    url: str
    source: str
    tier: Tier
    category_hint: CategoryKey
    published: datetime
    summary: str = ""

    _url = field_validator("url")(_check_http)


class SourceFailure(BaseModel):
    source: str
    error: str


class RawBatch(BaseModel):
    week: str
    collected_at: AwareDatetime
    items: list[RawItem]
    failures: list[SourceFailure] = []
    # New items each fetched source had this week, before per-source and total limits.
    # None in batches saved before this was recorded.
    found: dict[str, int] | None = None


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a misspelt key must fail, not vanish

    id: str
    title: str
    url: str
    source: str
    source_tier: Tier
    published: date
    type: ItemType
    level: Level
    summary: str
    why_it_matters: str
    top_pick: bool = False
    cost: str | None = None

    _url = field_validator("url")(_check_http)

    @model_validator(mode="after")
    def _priced_types_need_cost(self):
        if self.type in PRICED_TYPES and not self.cost:
            raise ValueError(f"{self.type} items need a cost")
        return self


class Categories(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a misspelt key must fail, not vanish

    frontier: list[Item] = []
    building: list[Item] = []
    quality: list[Item] = []
    learning: list[Item] = []

    def all_items(self) -> list[Item]:
        return [item for key in CATEGORY_LABELS for item in getattr(self, key)]


class NextStep(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a misspelt key must fail, not vanish

    stage: int
    stage_name: str
    text: str
    url: str
    item_id: str | None = None

    _url = field_validator("url")(_check_http)


class Digest(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a misspelt key must fail, not vanish

    week: str
    generated_at: AwareDatetime  # naive times would crash the email's staleness check
    status: Literal["ok", "failed"]
    next_step: NextStep | None = None
    categories: Categories


class Resource(BaseModel):
    title: str
    url: str
    type: ItemType
    cost: str | None = None

    _url = field_validator("url")(_check_http)


class Stage(BaseModel):
    number: int
    name: str
    goal: str
    done_when: list[str]
    resources: list[Resource]


class PathConfig(BaseModel):
    current_stage: int
    stages: list[Stage]

    @model_validator(mode="after")
    def _stages_consistent(self):
        if [s.number for s in self.stages] != list(range(1, len(self.stages) + 1)):
            raise ValueError("stages must be numbered 1..n in order")
        if not 1 <= self.current_stage <= len(self.stages):
            raise ValueError(f"current_stage {self.current_stage} is not a stage")
        return self
