from datetime import UTC, date, datetime

import pytest
from pydantic import ValidationError

from noisegate.models import CATEGORY_LABELS, Categories, Item, PathConfig, Resource, Stage


def make_item(**overrides) -> Item:
    fields = dict(
        id="building-1", title="T", url="https://example.com/a", source="S", source_tier="official",
        published=date(2026, 12, 18), type="article", level="beginner", summary="S.", why_it_matters="W.",
    )
    fields.update(overrides)
    return Item(**fields)


def make_stage(number: int) -> Stage:
    return Stage(number=number, name=f"Stage {number}", goal="G", done_when=["D"],
                 resources=[Resource(title="R", url=f"https://example.com/{number}", type="course", cost="Free")])


def test_category_labels_are_fixed():
    assert CATEGORY_LABELS == {
        "frontier": "Frontier models & AI advances",
        "building": "Building with AI",
        "quality": "AI in quality engineering",
        "learning": "Learning path & certifications",
    }


def test_certification_requires_cost():
    with pytest.raises(ValidationError):
        make_item(type="certification", cost=None)
    assert make_item(type="certification", cost="Exam ~$100").cost == "Exam ~$100"


def test_url_must_be_http():
    with pytest.raises(ValidationError):
        make_item(url="javascript:alert(1)")


def test_path_current_stage_must_exist():
    with pytest.raises(ValidationError):
        PathConfig(current_stage=9, stages=[make_stage(1)])


def test_path_stages_must_be_numbered_in_order():
    with pytest.raises(ValidationError):
        PathConfig(current_stage=1, stages=[make_stage(1), make_stage(3)])


def test_categories_all_items_flattens_in_category_order():
    cats = Categories(learning=[make_item(id="learning-1")], frontier=[make_item(id="frontier-1")])
    assert [i.id for i in cats.all_items()] == ["frontier-1", "learning-1"]


def test_digest_rejects_unknown_keys():
    from noisegate.models import Digest
    payload = {"week": "2026-W51", "generated_at": "2026-12-20T18:00:00Z", "status": "ok", "next_step": None,
               "categories": {"learnings": []}}
    with pytest.raises(ValidationError):
        Digest.model_validate(payload)


def test_digest_rejects_naive_generated_at():
    from noisegate.models import Digest
    payload = {"week": "2026-W51", "generated_at": "2026-12-20T19:28:26", "status": "ok", "next_step": None,
               "categories": {}}
    with pytest.raises(ValidationError):
        Digest.model_validate(payload)
