"""The rule for a light's reach into a Map (builder/reach.py, ADR 0038)."""

import math

from kkbp_maps.builder import reach


def test_directions_are_even_unit_and_fixed():
    d = reach.directions()
    assert len(d) == reach.RAYS and d == reach.directions()
    assert all(abs(math.hypot(*v) - 1) < 1e-9 for v in d)
    assert abs(sum(v[2] for v in d)) < 1e-6          # as many up as down
    assert sum(1 for v in d if v[0] > 0) in range(118, 139)


def test_in_cone_keeps_the_rays_inside_a_spot():
    down = (0.0, 0.0, -1.0)
    cone = reach.in_cone(reach.directions(), down, 90.0)
    assert cone and all(-v[2] >= math.cos(math.radians(45)) - 1e-9 for v in cone)
    assert 0.1 < len(cone) / reach.RAYS < 0.2        # (1 - cos 45°) / 2 of the sphere
    assert reach.in_cone([(1.0, 0.0, 0.0)], down, 10.0) == [down]


def test_farthest_lit_goes_through_back_faces_and_non_casters():
    # a spot above a roof: scenery that casts no shadow, the ceiling's back face, the floor, the ground below
    hits = [(5.4, True, False), (7.4, False, True), (12.1, True, True), (16.0, True, True)]
    assert reach.farthest_lit(hits, shadowed=True, light_range=33.6) == 12.1
    assert reach.farthest_lit(hits, shadowed=False, light_range=33.6) == 16.0
    assert reach.farthest_lit([(3.0, False, True)], shadowed=True, light_range=20.0) == 20.0
    assert reach.farthest_lit([], shadowed=False, light_range=20.0) == 20.0


def test_farthest_lit_passes_over_the_lamp_fitting():
    # a light a centimetre inside its housing, a shade at 0.25 m, then the floor 2.4 m below
    hits = [(0.01, True, True), (0.25, True, True), (2.4, True, True), (2.6, True, True)]
    assert reach.farthest_lit(hits, shadowed=True, light_range=10.0) == 2.4
    # a ray that meets only the fitting is left out; one that meets nothing gives the range
    assert reach.farthest_lit([(0.01, True, True), (0.12, False, True)], shadowed=True, light_range=10.0) is None
    assert reach.farthest_lit([], shadowed=True, light_range=10.0) == 10.0
    assert reach.median([None, 3.0, None, 1.0, 2.0]) == 2.0
    assert reach.median([None]) is None


def test_match_distance_is_the_nearer():
    assert reach.match_distance(0.6, 101.6, 2.7) == 2.7          # a 101 m light in a small shop
    assert math.isclose(reach.match_distance(0.6, 10.0, 12.0), 6.0)
    assert math.isclose(reach.match_distance(0.6, 10.0, None), 6.0)
    assert reach.median([3, 1, 2]) == 2
