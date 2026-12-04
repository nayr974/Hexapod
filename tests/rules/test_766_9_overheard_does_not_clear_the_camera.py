"""766 (9): AN OVERHEARD GROUND CLEARED CAMERA-ONLY AS IF IT WERE TOLD.

`worth.clears_camera` read any ground that was not the camera's or a thought
as his words, so room speech beside a camera ground (`telling.heard_turn`'s
`overheard`) made the item more than the camera's. With 758 an overheard-only
item is asked as overheard; an overheard ground beside camera grounds leaves
the item camera and overheard. Fails on d49fc9185; the second test pins that
his told line on the point still clears it.
"""

from __future__ import annotations

import pytest
from brain.store import Store

from mind import telling, worth

POINT = "What is in the red box on the desk?"
SEEN = telling.Ground(standing=telling.SEEN, text="a red box on the desk")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


def test_an_overheard_ground_beside_the_camera_leaves_it_camera_only(store):
    heard = telling.Ground(standing=telling.OVERHEARD,
                           text="The red box on the desk came from the post office.")
    assert not worth.clears_camera(store, heard, POINT)
    assert worth.camera_alone(store, [SEEN, heard], POINT)


def test_his_told_line_on_the_point_still_clears_it(store):
    told = telling.Ground(standing=telling.TOLD,
                          text="The red box on the desk is the new camera.")
    assert not worth.camera_alone(store, [SEEN, told], POINT)
