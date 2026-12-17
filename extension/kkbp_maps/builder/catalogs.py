"""Asset catalogs (D10): UUIDs that stay the same across rebuilds and differ between Games, and
Blender's catalog definition file. Never imports bpy."""

from __future__ import annotations

import uuid

# Fixed for good: changing it changes every catalog's UUID, and assets in users' files lose their catalog.
NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "https://kkbp-maps.invalid/catalogs")
FILE_NAME = "blender_assets.cats.txt"


# Every Game's catalogs sit under KKBP Maps/<Game>, so Blender's All Libraries view, which joins
# catalogs of the same path, shows the Games side by side under one KKBP Maps.
ROOT = "KKBP Maps"


def catalog_uuid(game: str, path: str) -> str:
    """The UUID of a catalog by its path below the Game (Props/Furniture). These are the UUIDs v0.1.0 gave
    the same catalogs before they moved under KKBP Maps/<Game>, so appended assets keep theirs."""
    return str(uuid.uuid5(NAMESPACE, f"{game}/{path}"))


def full_catalogs(game: str, paths) -> dict[str, str]:
    """{full catalog path: UUID} for paths below the Game, with every parent up to KKBP Maps. The two
    levels above the Game's own take their UUID from their full path, the same in every Library."""
    root = f"{ROOT}/{game}"
    full = {ROOT: str(uuid.uuid5(NAMESPACE, ROOT)), root: str(uuid.uuid5(NAMESPACE, root))}
    for p in paths:
        parts = p.split("/")
        for i in range(1, len(parts) + 1):
            rel = "/".join(parts[:i])
            full[f"{root}/{rel}"] = catalog_uuid(game, rel)
    return dict(sorted(full.items()))


def catalog_file(catalogs: dict[str, str]) -> str:
    """The text of blender_assets.cats.txt for {path: UUID}."""
    lines = [
        "# This is an Asset Catalog Definition file for Blender.",
        "#",
        "# Empty lines and lines starting with `#` will be ignored.",
        "# The first non-ignored line should be the version indicator.",
        '# Other lines are of the format "UUID:catalog/path/for/assets:simple catalog name"',
        "#",
        "# Written by kkbp-maps; a rebuild writes it again.",
        "",
        "VERSION 1",
        "",
    ]
    lines += [f"{u}:{path}:{path.replace('/', '-')}" for path, u in sorted(catalogs.items())]
    return "\n".join(lines) + "\n"
