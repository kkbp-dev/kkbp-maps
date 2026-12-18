"""Game detection and the Map lists, on synthetic install folders and list records."""

import pytest

from kkbp_maps.extractor.games import KK, KKS, NotAGameFolder, UnsupportedGame, detect
from kkbp_maps.extractor.maplist import camera_profile, list_maps, map_key, thumbnail_names


def make_install(root, data_folder="Koikatu_Data", bundles=()):
    (root / data_folder).mkdir(parents=True)
    for b in bundles:
        path = root / "abdata" / b
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
    (root / "abdata").mkdir(exist_ok=True)
    return root


def test_detects_kk_from_its_folder_or_its_abdata(tmp_path):
    root = make_install(tmp_path / "Koikatsu")
    assert detect(root).game is KK
    assert detect(root / "abdata").root == root


def test_detects_kks(tmp_path):
    root = make_install(tmp_path / "KKS", "KoikatsuSunshine_Data")
    assert detect(root).game is KKS


def test_a_later_game_is_detected_and_refused(tmp_path):
    root = make_install(tmp_path / "SVS", "SamabakeScramble_Data")
    with pytest.raises(UnsupportedGame, match="SVS"):
        detect(root)
    assert detect(root, require_supported=False).game.id == "SVS"


def test_a_folder_that_isnt_a_game(tmp_path):
    with pytest.raises(NotAGameFolder):
        detect(tmp_path)


def test_map_key():
    assert map_key("map/scene/1f.unity3d") == "map/scene/1f"
    assert map_key("studio/map/bushitu.unity3d") == "studio/map/bushitu"


MAPINFO = {"param": [
    {"MapName": "1F", "No": 2, "AssetBundleName": "map/scene/1f.unity3d", "AssetName": "1F", "is2D": 0,
     "isOutdoors": 1, "ThumbnailBundle": "map/thumbnail/00.unity3d", "ThumbnailAsset": "sp_map_01_00"},
    {"MapName": "公園", "No": 65, "AssetBundleName": "map/scene/park.unity3d", "AssetName": "Park", "is2D": 0,
     "isOutdoors": 1, "ThumbnailBundle": "map/thumbnail/20.unity3d", "ThumbnailAsset": "sp_map_34_02"},
    {"MapName": "どこか", "No": 99, "AssetBundleName": "map/scene/gone.unity3d", "AssetName": "Gone", "is2D": 0,
     "isOutdoors": 0, "ThumbnailBundle": "", "ThumbnailAsset": ""},
]}
STUDIO = {"list": [
    {"list": ["", "", "本体", "", "", "遮蔽", ""]},
    {"list": ["管理番号", "名称", "バンドルパス", "ファイルパス", "マニフェスト", "バンドルパス", "ファイルパス"]},
    {"list": ["1", "1F", "map/scene/1f.unity3d", "1F", "", "h/list/", "map_col_02"]},
    {"list": ["33", "空き部室", "studio/map/bushitu.unity3d", "bushitu"]},
]}


def fake_reader(path):
    if "mapinfo" in path.as_posix():
        return [("00", MAPINFO)]
    return [("Map_00", STUDIO), ("ItemList_00", {"list": [{"list": ["0", "x", "map/scene/park.unity3d"]}]})]


@pytest.fixture
def kk(tmp_path):
    return detect(make_install(tmp_path / "Koikatsu", bundles=[
        "map/scene/1f.unity3d", "map/scene/park.unity3d", "studio/map/bushitu.unity3d",
        "map/list/mapinfo/00.unity3d", "studio/info/00.unity3d"]))


def test_lists_merge_into_maps(kk):
    maps, missing = list_maps(kk, fake_reader)
    assert [m.key for m in maps] == ["map/scene/1f", "map/scene/park", "studio/map/bushitu"]
    assert missing == ["map/scene/gone"]
    one_f = maps[0]
    assert [e.record() for e in one_f.entries] == [{"list": "map", "no": 2, "name": "1F"},
                                                  {"list": "studio", "no": 1, "name": "1F"}]
    assert one_f.outdoor is True and one_f.thumbnail.asset == "sp_map_01_00"
    assert maps[2].outdoor is None and maps[2].thumbnail is None


def test_only_the_named_behaviours_of_a_studio_list_count(kk):
    maps, _ = list_maps(kk, fake_reader)
    assert [e.list for e in maps[1].entries] == ["map"]  # ItemList_00's row isn't a Map row


def test_camera_profile_follows_the_lists(kk):
    maps, _ = list_maps(kk, fake_reader)
    assert [camera_profile(kk, m) for m in maps] == ["game", "game", "studio"]


def test_thumbnail_names_per_time_of_day(kk):
    maps, _ = list_maps(kk, fake_reader)
    assert thumbnail_names(kk, maps[1].thumbnail) == {"day": "sp_map_34_00", "evening": "sp_map_34_01",
                                                      "night": "sp_map_34_02"}


def test_a_studio_map_named_after_a_story_map_shows_its_thumbnails(tmp_path):
    """ADR 0045: Studio's list has no thumbnails; KKS's studio/map/beach_studio shows map/scene/beach's."""
    from dataclasses import replace

    install = detect(make_install(tmp_path / "Koikatsu", bundles=[
        "map/scene/park.unity3d", "studio/map/park_studio.unity3d", "studio/map/bushitu_studio.unity3d",
        "map/list/mapinfo/00.unity3d", "studio/info/00.unity3d"]))
    rows = {"list": STUDIO["list"][:2] + [{"list": ["40", "公園", "studio/map/park_studio.unity3d", "Park"]},
                                          {"list": ["41", "部室", "studio/map/bushitu_studio.unity3d", "B"]}]}
    reader = lambda path: [("00", MAPINFO)] if "mapinfo" in path.as_posix() else [("Map_00", rows)]
    plain, _ = list_maps(install, reader)
    assert [m.thumbnail for m in plain if m.key.startswith("studio/")] == [None, None]
    maps, _ = list_maps(replace(install, game=replace(install.game, studio_suffix="_studio")), reader)
    by_key = {m.key: m for m in maps}
    assert by_key["studio/map/park_studio"].thumbnail == by_key["map/scene/park"].thumbnail
    assert by_key["studio/map/park_studio"].outdoor is None   # only the thumbnails are borrowed
    assert by_key["studio/map/bushitu_studio"].thumbnail is None   # no story Map of that name


def test_kks_studio_marks_the_kk_maps_by_their_category(tmp_path):
    """KKS's Studio files the Maps it carries over from KK under category 0, and its own under 1."""
    install = detect(make_install(tmp_path / "KKS", "KoikatsuSunshine_Data", bundles=[
        "studio/map/bushitu.unity3d", "studio/map/beach_studio.unity3d", "studio/info/00.unity3d"]))
    rows = {"list": [{"list": ["管理番号", "カテゴリ", "名称", "バンドルパス"]},
                     {"list": ["33", "0", "空き部室", "studio/map/bushitu.unity3d"]},
                     {"list": ["70", "1", "ビーチ", "studio/map/beach_studio.unity3d"]}]}
    maps, _ = list_maps(install, lambda path: [("Map_00", rows)] if "studio/info" in path.as_posix() else [])
    assert {m.key: m.from_kk for m in maps} == {"studio/map/beach_studio": False, "studio/map/bushitu": True}


def test_kk_has_no_kk_maps_to_mark(kk):
    maps, _ = list_maps(kk, fake_reader)
    assert not any(m.from_kk for m in maps)
