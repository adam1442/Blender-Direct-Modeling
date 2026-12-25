import pytest

from bdm.core.errors import InvalidInputError
from bdm.interaction.place_state import Placement


def test_box_two_corners_and_height():
    box = Placement("BOX", {"width": 2.0, "depth": 2.0, "height": 2.0})
    box.track(5.0, 5.0)  # nothing to size before the first click
    assert box.sizes["width"] == 2.0 and not box.advance()
    box.track(-3.0, 1.0)
    assert (box.sizes["width"], box.sizes["depth"]) == (3.0, 1.0)
    assert not box.advance()
    box.track(h=-4.0)
    assert box.centre() == (-1.5, 0.5, -2.0)
    assert box.advance()


def test_typed_sizes_lock_and_back_unlocks():
    cylinder = Placement("CYLINDER", {"radius": 1.0, "height": 2.0})
    with pytest.raises(InvalidInputError):
        cylinder.lock(1.0)
    cylinder.advance()
    cylinder.lock(0.5)
    cylinder.track(3.0, 4.0)
    assert cylinder.sizes["radius"] == 0.5
    cylinder.advance()
    cylinder.lock(-3.0)
    assert cylinder.centre() == (0.0, 0.0, -1.5)
    cylinder.back()
    assert cylinder.stage == 1
    cylinder.track(3.0, 4.0)
    assert cylinder.sizes["radius"] == 5.0


def test_fields_and_torus_limit():
    box = Placement("BOX", {"width": 2.0, "depth": 2.0, "height": 2.0})
    box.advance()
    assert box.active == "width"
    box.next_field()
    assert box.active == "depth"
    torus = Placement("TORUS", {"major_radius": 2.0, "minor_radius": 0.5})
    torus.advance()
    torus.track(2.0, 0.0)
    torus.advance()
    torus.track(9.0, 0.0)
    assert torus.sizes["minor_radius"] < 2.0
    with pytest.raises(InvalidInputError):
        torus.lock(3.0)
    assert torus.centre() == (0.0, 0.0, 0.0)
