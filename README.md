# kkbp-maps

Turn the maps of your own KK, KKS or SVS install into Blender asset libraries:

- every map
- every prop as a tagged asset
<p align="center"><img src="docs/images/hero.jpg" alt="A KK Map in Blender's 3D Viewport, and the Map Library's Maps and Props in the Asset Browser" width="900"></p>

[Download](https://github.com/kkbp-dev/kkbp-maps/releases) · [Usage instructions](https://github.com/kkbp-dev/kkbp-maps#Usage)

It runs in Blender on Windows, Mac and Linux. It reads the game's files directly, so the game never has to start, and it ships no game content: your library is built from your own install.

**Status:** v0.2 builds KK's and KKS's Maps, and is tested on Linux only so far: the Windows and macOS zips are built the same way but haven't been tried yet. SVS comes next (see the [roadmap](docs/design/roadmap.md)).

### Usage
1. Install the kkbp-maps zip made for your platform in Blender 5.2 or later (Preferences > Get Extensions > Install from Disk).
1. In the 3D Viewport's sidebar, open the KKBP Maps tab. Pick your KK or KKS folder (the one with abdata in it) and an output folder.
1. Press List Maps. Every Map is ticked; untick the ones you don't want. For KKS, its own Maps come first; the KK Maps that KKS's Studio carries over come last, prefixed [KK port], and start unticked. The panel will show you how much disk space and time your selection will take to process (about 2 GB for all of KK's Maps, 9 GB for all of KKS's). Options has a texture size limit, and can skip the previews of Props and Structures to build faster.
1. Press Build. It runs in the background, so Blender stays usable. Cancel stops it, and Resume carries on from there, even after Blender has closed.
1. When it's done, press Add to Asset Libraries under Build Report. The Asset Browser then shows KK Maps (or KKS Maps), with its Maps, Props and Structures under the KKBP Maps catalog.
1. Drag a Map into your scene from the Maps catalog: there is one for each time of day. Drag in its World too for the sky and the light. To look like the game, render in EEVEE with the view transform set to Standard (Render Properties > Color Management). 
1. You can also drag Props and Structures into your scene.

The output folder holds the Map Library and the Map Bundles it was built from. Building again, after an update or to add Maps, keeps what hasn't changed. Delete Map Bundles frees their disk space and leaves the library as it is; the next Build then reads every Map from the game again.
