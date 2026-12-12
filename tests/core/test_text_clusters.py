"""Hard wrapping must honor the shared grapheme-cluster scanner."""

from __future__ import annotations

import pytest

from motui.core import GLYPHS, cell_spans, is_single_width_text, visible_width, wrap_spans


@pytest.mark.parametrize(
    "cluster",
    ["树", "e\u0301", "👩\u200d💻", "👍🏽", "🇨🇳", "❤️"],
)
def test_hard_wrap_never_splits_a_cluster(cluster: str) -> None:
    text = cluster + "b"
    spans = wrap_spans(text, 1)
    assert "".join(text[start:end] for start, end in spans) == text
    assert spans == [(0, len(cluster)), (len(cluster), len(text))]
    boundaries = {0, len(text)}
    for cell_start, cell_end, _width in cell_spans(text):
        boundaries.update((cell_start, cell_end))
    assert all(start in boundaries and end in boundaries for start, end in spans)


def test_hard_wrap_packs_whole_wide_clusters_and_keeps_zero_width_text() -> None:
    text = "树树e\u0301👩\u200d💻x"
    spans = wrap_spans(text, 4)
    assert "".join(text[start:end] for start, end in spans) == text
    assert [visible_width(text[start:end]) for start, end in spans] == [4, 4]
    assert spans[1] == (2, len(text))


def test_zero_height_constraints_are_not_unbounded() -> None:
    from motui.core import Constraints, Measurement

    constraints = Constraints(max_width=0, max_height=0)
    assert Measurement(width=0, height=0).fits(constraints)
    assert not Measurement(width=0, height=1).fits(constraints)


def test_single_width_fast_path_accepts_only_true_one_cell_code_points() -> None:
    assert is_single_width_text(f"ascii ─│█⠋{GLYPHS.prompt}")
    assert not is_single_width_text("树")
    assert not is_single_width_text("e\u0301")
    assert not is_single_width_text("👩\u200d💻")
    assert not is_single_width_text("🇨🇳")
    assert not is_single_width_text("👍🏽")
    assert not is_single_width_text("❤️")
    assert not is_single_width_text("树\u0301")
