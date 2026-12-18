"""Where a rendered Map preview looks from (ADR 0045)."""

import math

from kkbp_maps.builder import viewpoint


def test_the_extent_leaves_out_sky_domes_and_far_backdrops():
    room = ((0, 0, 0), (8, 6, 3))
    dome = ((-500, -500, -500), (500, 500, 500))
    sea_floor = ((-2500, -2500, -20), (2500, 2500, -19))
    assert viewpoint.extent([room, dome, sea_floor]) == ((4, 3, 0), (4, 3, 3))
    assert viewpoint.extent([dome]) is None


def test_the_extent_spreads_over_the_map_s_core_not_its_scattered_scenery():
    desks = [((x, y, 0), (x + 1, y + 1, 1)) for x in range(10) for y in range(10)]
    hills = [((200, 200, 0), (260, 260, 40)), ((-250, 150, 0), (-200, 210, 30))]
    (x0, y0, z0), (x1, y1, z1) = viewpoint.extent(desks + hills)
    assert 0 < x0 and x1 < 10 and 0 < y0 and y1 < 10 and (z0, z1) == (0, 40)


def test_the_spots_cover_the_map():
    s = viewpoint.spots(((0, 0, 0), (9, 18, 3)))
    assert len(s) == viewpoint.GRID ** 2 and s[0] == (0.5, 1.0) and s[-1] == (8.5, 17.0)


def test_a_turn_looks_where_its_heading_says():
    assert viewpoint.heading(0.0) == (0.0, 1.0)
    x, y = viewpoint.heading(-math.pi / 2)
    assert (round(x, 6), round(y, 6)) == (1.0, 0.0)


def rays(*lengths):
    return list(lengths) + [5.0] * (viewpoint.DIRECTIONS - len(lengths))


def test_the_most_open_spot_wins_and_the_camera_looks_down_its_longest_ray():
    found = [(0, 0, 1.6, False, rays(2.0, 2.0)), (5, 5, 1.6, False, rays(5.0, 12.0))]
    x, y, z, turn = viewpoint.choose(found)
    assert (x, y, z) == (5, 5, 1.6) and turn == viewpoint.directions()[1]


def test_a_spot_inside_a_tree_or_a_wall_is_passed_over():
    found = [(0, 0, 1.6, False, rays(0.2, 30.0, 30.0)), (5, 5, 1.6, False, rays(3.0))]
    assert viewpoint.choose(found)[:2] == (5, 5)
    assert viewpoint.choose([(0, 0, 1.6, False, rays(0.2))]) is None


def test_a_map_that_is_mostly_rooms_is_shown_from_a_room():
    room = (1, 1, 1.6, True, rays(4.0))
    yard = (9, 9, 1.6, False, rays(None, None, None))
    assert viewpoint.choose([room, room, yard])[:2] == (1, 1)
    assert viewpoint.choose([room, yard, yard])[:2] == (9, 9)


def test_the_camera_stands_on_the_highest_floor_under_a_ceiling():
    # Straight down through a two-storey house: roof top, the upper ceiling's underside (facing down),
    # the upper floor, the lower ceiling's underside, the lower floor.
    hits = [(7.0, 1.0), (6.8, -1.0), (3.5, 1.0), (3.3, -1.0), (0.0, 1.0)]
    assert viewpoint.floor(hits) == (3.5 + viewpoint.EYE, True)


def test_a_floor_under_a_low_ceiling_is_passed_over():
    # A loft 0.8 m under the roof's ceiling, over a room with 3.6 m of headroom.
    hits = [(6.0, 1.0), (5.8, -1.0), (5.0, 1.0), (4.6, -1.0), (1.0, 1.0)]
    assert viewpoint.floor(hits) == (1.0 + viewpoint.EYE, True)


def test_a_sea_floor_under_water_is_not_a_room():
    # The water's surface faces up, so it's no ceiling: the camera stands on it, as on open ground.
    hits = [(0.0, 1.0), (-12.0, 1.0)]
    assert viewpoint.floor(hits) == (0.0 + viewpoint.EYE, False)


def test_outdoors_the_camera_stands_on_the_first_surface_facing_up():
    hits = [(0.5, 0.2), (0.0, 0.9), (-10.0, 1.0)]
    assert viewpoint.floor(hits) == (0.0 + viewpoint.EYE, False)


def test_a_spot_with_nothing_below_has_no_floor_and_is_passed_over():
    assert viewpoint.floor([]) == (None, False)
    assert viewpoint.floor([(3.0, -1.0)]) == (None, False)
    open_sky = (0, 0, None, False, [])
    assert viewpoint.choose([open_sky, (5, 5, 1.6, False, rays(2.0))])[:2] == (5, 5)
