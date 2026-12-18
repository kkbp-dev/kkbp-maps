"""What each Game's map data looks like, as data.

Game differences live here, not as checks of a Game's id in the code (CLAUDE.md). So do the few names
the game gives as the only marker of something: the Candidate prefixes and the Helper names
(docs/design/games.md). KK and KKS are filled in; SVS is known well enough to be detected and refused
until its phase.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class MapListSource:
    """A game list that names Maps: where its bundles are and how their records are laid out."""
    list: str        # the bundle's map-list set value: "map" or "studio"
    folder: str      # under the asset folder
    layout: str      # "mapinfo": records in a `param` array; "studio_rows": Excel-style string rows
    name_prefix: str = ""   # only MonoBehaviours whose name starts with this hold Map rows
    # studio_rows: the columns of a row's number, name and Scene Bundle.
    columns: tuple[int, int, int] = (0, 1, 2)
    # studio_rows: (column, value) of the rows that name a KK Map in KKS, which KKS's Studio carries over
    # from KK and files under a category of its own.
    kk_maps: tuple[int, str] | None = None
    # mapinfo: where a record names its thumbnails by ID per Time of Day (KKS), the folder of the lists
    # that give each ID its bundle and sprite, and the record's field for each Time of Day.
    thumbnail_lists: str = ""
    thumbnail_ids: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Game:
    id: str
    data_folder: str                  # the player's <Name>_Data folder, which marks an install
    asset_folder: str = "abdata"
    supported: bool = False
    times_of_day: tuple[str, ...] = ()
    # SunLightInfo.Info.type -> Time of Day.
    sun_types: dict[int, str] = field(default_factory=dict)
    # A Studio Map named after a story Map plus this suffix (KKS: studio/map/beach_studio for
    # map/scene/beach) shows that Map's thumbnails, since Studio's list has none (ADR 0045).
    studio_suffix: str = ""
    # The story list's thumbnail names end in a suffix per Time of Day.
    thumbnail_suffixes: dict[str, str] = field(default_factory=dict)
    map_lists: tuple[MapListSource, ...] = ()
    # The Camera Profile of a Map: the first list in this order that names it decides.
    camera_by_list: tuple[tuple[str, str], ...] = (("map", "game"), ("studio", "studio"))
    # Candidate rules by name prefix, tried in order; case-sensitive (ADR 0004).
    prefixes: tuple[tuple[str, str], ...] = (("p_", "p_prefix"), ("mo_", "mo_prefix"), ("o_", "o_prefix"))
    # Names of room containers: a node without a renderer of its own whose name matches one of these
    # regular expressions holds a whole room or shell, so it is walked into like a group (ADR 0019).
    containers: tuple[str, ...] = ()
    # Renderer types that are always Helpers (KK uses SpriteRenderers only for action-point icons).
    helper_renderers: frozenset[str] = frozenset()
    # Renderer types the bundle can't carry, by skip reason.
    skipped_renderers: tuple[tuple[str, str], ...] = (("ParticleSystemRenderer", "particles"),
                                                       ("SkinnedMeshRenderer", "skinned"),
                                                       ("BillboardRenderer", "billboard"))
    # How the game's Unity unpacks a normal map: X from A alone (Unity 5.6) or from R times A (2019).
    normal_x_from_alpha: bool = True
    # The Shader name prefix of a Sky Dome's material, on a built-in mesh.
    sky_shader_prefix: str = "Skybox/"
    # The player's own resource files under <data_folder>/Resources, which hold Unity's built-in
    # meshes and shaders; a Map may point into them (ADR 0031).
    builtin_resources: tuple[str, ...] = ("unity default resources", "unity_builtin_extra")
    # Unity's built-in meshes, by name, that a renderer drawn with a material is carried on like any mesh;
    # any other built-in mesh is a Helper unless a Sky Dome uses it. KK draws water, mirrors, light beams
    # and a mosaic on the Plane (ADR 0044).
    drawn_builtin_meshes: frozenset[str] = frozenset({"Plane"})
    # Lightmap RGBM decode: value = scale · a^exponent · srgb_to_linear(rgb) (kk-spike, section 3).
    rgbm: tuple[float, float] = (34.493242, 2.2)
    # Folders under the asset folder whose bundles a Scene Bundle may point into by CAB name (KKS's
    # shared materials, kks-spike.md section 6). KK's Scene Bundles are self-contained.
    dependency_folders: tuple[str, ...] = ()
    # SunLightInfo.Set (ADR 0015, 0032): "in_order" goes through the infos showing the chosen one's
    # visibleList and hiding the others' in turn (KK); "hide_then_show" hides every list, then shows the
    # chosen one's (KKS).
    sun_lists: str = "in_order"
    # Whether VisibleChange runs when a Map loads (KK's Start) or only at H points (KKS).
    replays_visible_change: bool = True
    # The MapVisibleState state the game sets when a Map loads, or None (ADR 0032).
    visible_state: int | None = None
    # Whether `containers` match only nodes directly under the scene's root (KKS, ADR 0033).
    containers_at_root: bool = False
    # Shaders that read more of a mesh than position, normal, UV0 and UV1: a mesh drawn with one also
    # carries its colours, UV2, UV3 and the _zw halves (SpeedTree's wind data, Map Bundle 0.10). Other
    # meshes don't, so KK's UV2 (Enlighten's) doesn't change their identity.
    vertex_data_shaders: tuple[str, ...] = ()
    # Lights the game has on that measurably light nothing in its frames (ADR 0039), by Map key: their
    # hierarchy paths from the scene's root, as the capture plugin's lights.json names them. They are left
    # out of every Map Variant, and a path that names no light stops the extraction.
    dark_lights: dict[str, tuple[str, ...]] = field(default_factory=dict)


KK = Game(
    id="KK",
    data_folder="Koikatu_Data",
    supported=True,
    times_of_day=("day", "evening", "night"),
    sun_types={0: "day", 1: "evening", 2: "night"},
    thumbnail_suffixes={"_00": "day", "_01": "evening", "_02": "night"},
    map_lists=(
        MapListSource(list="map", folder="map/list/mapinfo", layout="mapinfo"),
        MapListSource(list="studio", folder="studio/info", layout="studio_rows", name_prefix="Map_"),
    ),
    helper_renderers=frozenset({"SpriteRenderer"}),
    containers=(r"^(p_|o_|mo_)(o_)?koi_(stu_)?map",),
)

KKS = Game(
    id="KKS",
    data_folder="KoikatsuSunshine_Data",
    supported=True,
    times_of_day=("morning", "day", "evening", "night"),
    sun_types={0: "morning", 1: "day", 2: "evening", 3: "night"},
    map_lists=(
        MapListSource(list="map", folder="map/list/mapinfo", layout="mapinfo",
                      thumbnail_lists="map/list/mapthumbnailinfo",
                      thumbnail_ids=(("ThumbnailMorningID", "morning"), ("ThumbnailDayTimeID", "day"),
                                     ("ThumbnailEveningID", "evening"), ("ThumbnailNightID", "night"))),
        MapListSource(list="studio", folder="studio/info", layout="studio_rows", name_prefix="Map_",
                      columns=(0, 2, 3), kk_maps=(1, "0")),
    ),
    studio_suffix="_studio",
    containers=(r"^(p_|o_)ks_",),
    containers_at_root=True,
    normal_x_from_alpha=False,
    dependency_folders=("map/materials", "map/common", "studio/map/materials", "studio/map/common", "studio/map/00"),
    sun_lists="hide_then_show",
    vertex_data_shaders=("Nature/SpeedTree", "ProBuilder/Standard Vertex Color"),
    replays_visible_change=False,
    visible_state=0,
    dark_lights={"map/scene/hoteloutside": ("Map/light/night_light/Directional Light",)},
)
SVS = Game(id="SVS", data_folder="SamabakeScramble_Data", normal_x_from_alpha=False)

GAMES = (KK, KKS, SVS)


class NotAGameFolder(ValueError):
    pass


class UnsupportedGame(ValueError):
    pass


@dataclass(frozen=True)
class Install:
    game: Game
    root: Path

    @property
    def assets(self) -> Path:
        return self.root / self.game.asset_folder

    def cab_index(self) -> dict[str, Path]:
        """The serialized files of the bundles a Scene Bundle may depend on, to their bundles."""
        from .bundles import cab_index
        return cab_index([self.assets / f for f in self.game.dependency_folders if (self.assets / f).is_dir()])

    def builtin_resources(self) -> tuple[Path, ...]:
        """The player's built-in resource files that this install has."""
        folder = self.root / self.game.data_folder / "Resources"
        return tuple(folder / n for n in self.game.builtin_resources if (folder / n).is_file())

    def relative(self, path: Path) -> str:
        """A path in the install as a Manifest source names it: relative, with forward slashes."""
        return Path(path).resolve().relative_to(self.root.resolve()).as_posix()


def detect(folder, *, require_supported: bool = True) -> Install:
    """The Game installed in `folder`, which may also be its asset folder (abdata)."""
    folder = Path(folder).expanduser()
    candidates = [folder, folder.parent] if folder.name.lower() == "abdata" else [folder]
    for root in candidates:
        for game in GAMES:
            if (root / game.data_folder).is_dir() and (root / game.asset_folder).is_dir():
                if require_supported and not game.supported:
                    raise UnsupportedGame(f"{root} holds {game.id}, which the Extractor doesn't support yet")
                return Install(game, root)
    raise NotAGameFolder(f"{folder} isn't the folder of a KK, KKS or SVS install: it should hold "
                         f"{' or '.join(g.data_folder for g in GAMES)} and abdata")
