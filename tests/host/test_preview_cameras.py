"""Preview Cameras (ADR 0045): read, written, and found for a Map or its twin."""

import pytest

from kkbp_maps.builder import preview_cameras as pc
from kkbp_maps.builder.plan import plan_library

from test_plan import TABLES, bundle


def test_the_table_reads_back_what_it_writes(tmp_path):
    cams = {"studio/map/b": pc.PreviewCamera((1.0, 2.0, 1.6), (1.5708, 0.0, -0.5), 24.0),
            "map/scene/a": pc.PreviewCamera((-3.25, 0.0, 5.0), (1.2, 0.0, 3.14159), 18.0)}
    pc.path("KK", tmp_path).write_text(pc.text(cams), encoding="utf-8")
    back = pc.load("KK", tmp_path)
    assert set(back) == set(cams)
    assert back["map/scene/a"].location == (-3.25, 0.0, 5.0) and back["studio/map/b"].lens == 24.0
    assert pc.text(back) == pc.text(cams)


def test_a_game_without_a_table_has_no_cameras(tmp_path):
    assert pc.load("KKS", tmp_path) == {}


def test_a_camera_without_a_lens_is_refused(tmp_path):
    pc.path("KK", tmp_path).write_text('[maps."map/scene/a"]\nlocation = [0, 0, 0]\nrotation = [0, 0, 0]\n')
    with pytest.raises(ValueError, match="map/scene/a"):
        pc.load("KK", tmp_path)


def test_a_map_takes_its_own_camera_or_its_twin_s(tmp_path):
    a = bundle(tmp_path)
    b = bundle(tmp_path, key="studio/map/a_studio", name="s", change=lambda x: x.map.update(outdoor=True))
    cam = pc.PreviewCamera((0.0, 0.0, 1.6), (1.5708, 0.0, 0.0), 24.0)
    twin = plan_library([a, b], TABLES, preview_cameras={"studio/map/a_studio": cam})
    assert twin.preview_camera_of(twin.maps[0]) is cam
    own = plan_library([a, b], TABLES, preview_cameras={"map/scene/a": cam})
    assert own.preview_camera_of(own.maps[0]) is cam
    none = plan_library([a, b], TABLES)
    assert none.preview_camera_of(none.maps[0]) is None
