# kkbp-maps

<p align="center"><img src="docs/images/hero.jpg" alt="A KK Map in Blender's 3D Viewport, and the Map Library's Maps and Props in the Asset Browser" width="900"></p>

Turn the maps of your own KK, KKS or SVS install into Blender asset libraries:

- every prop and every structural piece as a tagged asset
- every map as a finished asset at all three times of day

It runs in Blender on Windows, Mac and Linux. It reads the game's files directly, so the game never has to start, and it ships no game content: your library is built from your own install. It is a sister project of [KKBP](https://github.com/kkbp-dev/kkbp), and its maps are made to fit KKBP Characters.

**Status:** v0.1 builds KK's Maps, and is tested on Linux only so far: the Windows and macOS zips are built the same way but haven't been tried yet. KKS and SVS come next (see the [roadmap](docs/design/roadmap.md)). Install the zip for your platform in Blender 5.2 or later, then use the KKBP Maps tab in the 3D Viewport's sidebar: pick your game folder and an output folder, choose Maps and build. The output folder gets the Map Library (`KK Maps`) and the Map Bundles it was built from, about 2 GB for every KK Map.

### Using it
1. Install the kkbp-maps zip made for your platform in Blender 5.2 or later (Preferences > Get Extensions > Install from Disk).
1. In the 3D Viewport's sidebar, open the KKBP Maps tab. Pick your KK folder (the one with abdata in it) and an output folder.
1. Press List Maps. Every Map is ticked; untick the ones you don't want. The panel will show you how much disk space and time your selection will take to process (about 2 GB for all of KK's Maps). Options has a texture size limit, and can skip the previews of Props and Structures to build faster.
1. Press Build. It runs in the background, so Blender stays usable. Cancel stops it, and Resume carries on from there, even after Blender has closed.
1. When it's done, press Add to Asset Libraries under Build Report. The Asset Browser then shows KK Maps, with catalogs for Maps, Props and Structures.
1. Drag a Map into your scene from the Maps catalog: there is one for each time of day. Drag in its World too for the sky and the light. To look like the game, render in EEVEE with the view transform set to Standard (Render Properties > Color Management). 
1. You can also drag Props and Structures into your scene.

The output folder holds the Map Library and the Map Bundles it was built from. Building again, after an update or to add Maps, keeps what hasn't changed. Delete Map Bundles frees their disk space and leaves the library as it is; the next Build then reads every Map from the game again.