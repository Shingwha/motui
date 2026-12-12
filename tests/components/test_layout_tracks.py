"""P0/P1 layout measurement, track, and arrangement contracts."""

from __future__ import annotations

import pytest

from motui.components.basic import Text
from motui.components.layout import (
    Column,
    Grid,
    Padding,
    Row,
    Sized,
    Split,
    TrackSpec,
)
from motui.core import Axis, Constraints, Insets, Measurement, Rect
from motui.scene import Scene


def test_row_defaults_to_equal_flex_tracks_after_gap() -> None:
    row = Row([Text("a"), Text("bbbb")], gap=2)
    assert row.measure(Constraints(max_width=12, max_height=2)) == Measurement(width=12, height=1)
    tree = Scene(row).layout(Rect(width=12, height=2))
    first, second = tree.root.children
    assert (first.rect.x, first.rect.width) == (0, 5)
    assert (second.rect.x, second.rect.width) == (7, 5)


def test_row_measurement_uses_final_flex_widths_for_cross_axis() -> None:
    row = Row([Text("abcd"), Text("x")], gap=0)
    assert row.measure(Constraints(max_width=4, max_height=10)).height == 2
    tree = Scene(row).layout(Rect(width=4, height=2))
    assert [child.rect.width for child in tree.root.children] == [2, 2]
    assert [child.rect.height for child in tree.root.children] == [2, 1]
    assert [child.rect.y for child in tree.root.children] == [0, 0]
    assert tree.root.children[1].rect.bottom < tree.root.rect.bottom


def test_row_keeps_natural_heights_and_owns_unused_cross_axis_space() -> None:
    row = Row([Text("a"), Text("b\nc")], gap=1)
    assert row.measure(Constraints(max_width=9, max_height=6)) == Measurement(width=9, height=2)
    rect = Rect(x=3, y=4, width=9, height=6)
    tree = Scene(row).layout(rect)
    first, second = tree.root.children
    assert tree.root.rect == rect
    assert tree.root.content_rect == rect
    assert (first.rect.y, first.rect.height) == (4, 1)
    assert (second.rect.y, second.rect.height) == (4, 2)
    assert first.rect.bottom < tree.root.rect.bottom
    assert second.rect.bottom < tree.root.rect.bottom


def test_row_preserves_sized_heights_with_natural_cross_axis_alignment() -> None:
    row = Row(
        [
            Sized(Text("a"), width=2, height=1),
            Sized(Text("b"), width=3, height=3),
        ],
        tracks=[TrackSpec("fixed", 2), TrackSpec("fixed", 3)],
        gap=1,
    )
    tree = Scene(row).layout(Rect(width=6, height=5))
    assert [child.rect.width for child in tree.root.children] == [2, 3]
    assert [child.rect.height for child in tree.root.children] == [1, 3]
    assert [child.rect.y for child in tree.root.children] == [0, 0]


def test_column_unbounded_measure_honours_fixed_tracks() -> None:
    column = Column(
        [Sized(Text("x"), width=1, height=1)],
        tracks=[TrackSpec("fixed", 5)],
    )
    assert column.measure(Constraints(max_width=5)).height == 5


def test_explicit_tracks_place_fixed_and_intrinsic_before_flex() -> None:
    row = Row(
        [Sized(Text(""), width=99), Text("abcd"), Text("flex")],
        tracks=[TrackSpec("fixed", 3), TrackSpec("intrinsic"), TrackSpec("flex")],
        gap=0,
    )
    tree = Scene(row).layout(Rect(width=20, height=1))
    assert [child.rect.width for child in tree.root.children] == [3, 4, 13]
    assert [child.rect.x for child in tree.root.children] == [0, 3, 7]


def test_flex_tracks_have_zero_base_and_share_only_leftover_cells() -> None:
    row = Row(
        [Text("long"), Text("x")],
        tracks=[TrackSpec("flex", 1), TrackSpec("flex", 3)],
        gap=0,
    )
    tree = Scene(row).layout(Rect(width=12, height=1))
    assert [child.rect.width for child in tree.root.children] == [3, 9]


def test_column_defaults_to_intrinsic_heights_and_supports_flex() -> None:
    natural = Column([Text("a"), Text("b")], gap=1)
    assert natural.measure(Constraints(max_width=5)) == Measurement(width=1, height=3)
    assert natural.measure(Constraints(max_width=5)).height == 3
    flex = Column(
        [Text("a"), Text("b")],
        tracks=[TrackSpec("flex", 1), TrackSpec("flex", 1)],
    )
    tree = Scene(flex).layout(Rect(width=5, height=7))
    assert [child.rect.height for child in tree.root.children] == [3, 4]


def test_tiny_layouts_shrink_gaps_before_tracks() -> None:
    row = Row([Text("a"), Text("b"), Text("c")], gap=5)
    tree = Scene(row).layout(Rect(width=2, height=1))
    assert [child.rect.width for child in tree.root.children] == [0, 0, 0]
    assert [child.rect.x for child in tree.root.children] == [0, 1, 2]

    column = Column([Text("a"), Text("b"), Text("c")], gap=5)
    tree = Scene(column).layout(Rect(width=2, height=1))
    assert all(child.rect.y + child.rect.height <= 1 for child in tree.root.children)
    assert all(child.rect.height >= 0 for child in tree.root.children)


def test_zero_max_height_is_a_real_constraint_for_linear_layouts() -> None:
    constraints = Constraints(max_width=10, max_height=0)
    assert Row([Text("a"), Text("b")]).measure(constraints).height == 0
    assert Column([Text("a"), Text("b")]).measure(constraints).height == 0
    tree = Scene(Column([Text("a"), Text("b")])).layout(Rect(width=10, height=0))
    assert all(child.rect.height == 0 for child in tree.root.children)
    row_tree = Scene(Row([Text("a"), Text("b")])).layout(Rect(width=10, height=0))
    assert all(child.rect.height == 0 for child in row_tree.root.children)


def test_grid_uses_independent_cell_width_and_height() -> None:
    grid = Grid(
        [Sized(Text(""), width=2, height=1) for _ in range(3)],
        columns=2,
        gap=1,
    )
    assert grid.measure(Constraints(max_width=9, max_height=5)).width == 5
    tree = Scene(grid).layout(Rect(width=9, height=5))
    first, second, third = tree.root.children
    assert (first.rect.x, first.rect.y, first.rect.width, first.rect.height) == (0, 0, 4, 2)
    assert (second.rect.x, second.rect.y, second.rect.width, second.rect.height) == (5, 0, 4, 2)
    assert (third.rect.x, third.rect.y, third.rect.width, third.rect.height) == (0, 3, 4, 2)


def test_split_reserves_gap_then_applies_weights_on_both_axes() -> None:
    horizontal = Split(
        Sized(Text(""), width=1, height=1),
        Sized(Text(""), width=1, height=1),
        weights=(1, 3),
        gap=2,
    )
    tree = Scene(horizontal).layout(Rect(width=22, height=2))
    assert [child.rect.width for child in tree.root.children] == [5, 15]
    assert tree.root.children[1].rect.x == 7

    vertical = Split(
        Sized(Text(""), width=1, height=1),
        Sized(Text(""), width=1, height=1),
        axis=Axis.Y,
        weights=(1, 3),
        gap=2,
    )
    tree = Scene(vertical).layout(Rect(width=2, height=22))
    assert [child.rect.height for child in tree.root.children] == [5, 15]
    assert tree.root.children[1].rect.y == 7


def test_split_measurement_uses_gap_adjusted_weighted_widths() -> None:
    split = Split(Text("abcd"), Text("x"), gap=0, weights=(1, 1))
    assert split.measure(Constraints(max_width=4, max_height=10)).height == 2


def test_padding_subtracts_insets_before_measuring_child() -> None:
    padded = Padding(
        Sized(Text(""), width=20, height=10),
        insets=Insets(left=2, right=3, top=1, bottom=2),
    )
    measurement = padded.measure(Constraints(max_width=10, max_height=8))
    assert (measurement.width, measurement.height) == (10, 8)
    tree = Scene(padded).layout(Rect(width=10, height=8))
    inner = tree.root.children[0].rect
    assert (inner.x, inner.y, inner.width, inner.height) == (2, 1, 5, 5)
    assert padded.measure(Constraints(max_width=10, max_height=0)).height == 0


def test_sized_reports_exact_dimensions_and_clips_to_parent() -> None:
    sized = Sized(Text("x"), width=5, height=2)
    assert sized.measure(Constraints(max_width=9, max_height=4)).width == 5
    assert sized.measure(Constraints(max_width=9, max_height=4)).height == 2
    constrained = sized.measure(Constraints(max_width=3, max_height=1))
    assert (constrained.width, constrained.height) == (3, 1)
    tree = Scene(sized).layout(Rect(width=5, height=2))
    assert tree.root.children[0].rect == Rect(width=5, height=2)


def test_sized_measures_unspecified_dimension_at_its_exact_width() -> None:
    sized = Sized(Text("abcd"), width=2)
    assert sized.measure(Constraints(max_width=5, max_height=10)) == Measurement(
        width=2, height=2
    )
    tree = Scene(sized).layout(Rect(width=2, height=2))
    assert tree.root.children[0].rect == Rect(width=2, height=2)


def test_track_specs_and_track_counts_are_validated() -> None:
    with pytest.raises(ValueError):
        TrackSpec("unknown")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        TrackSpec("fixed", -1)
    with pytest.raises(ValueError):
        TrackSpec("fixed", 1.5)
    with pytest.raises(ValueError):
        Row([Text("a")], tracks=[])
    with pytest.raises(TypeError):
        Row([Text("a")], tracks=[object()])  # type: ignore[list-item]
    with pytest.raises(ValueError):
        Split(Text("a"), Text("b"), weights=(float("nan"), 1))
