# kkbp-maps

Turn the maps of your own KK, KKS or SVS install into Blender asset libraries:

- every map
- every prop as a tagged asset
<p align="center"><img src="docs/images/hero.jpg" alt="A KK Map in Blender's 3D Viewport, and the Map Library's Maps and Props in the Asset Browser" width="900"></p>

[Download](https://github.com/kkbp-dev/kkbp-maps/releases) · [Usage instructions](https://github.com/kkbp-dev/kkbp-maps#Usage)

It runs in Blender on Windows, Mac and Linux. It reads the game's files directly, so the game never has to start, and it ships no game content: your library is built from your own install.

**Status:** v0.2 builds KK's and KKS's Maps, and is tested on Linux only so far: the Windows and macOS zips are built the same way but haven't been tried yet. SVS comes next (see the [roadmap](docs/design/roadmap.md)).

### Usage
1. Install the kkbp-maps zip made for your platform in Blender 5.2 or later (Preferences > Get Extensions > Install from Disk > Select the extension's zip file).
2. In the 3D Viewport's sidebar, open the KKBP Maps tab. Pick your KK or KKS folder (the one with abdata in it) and an output folder.
3. Press `List Maps`. Every Map is automatically selected; de-select the ones you don't want in your library.  
    1. KK and KKS have overlapping map data. If you own KKS, you can build the entire library from that. If you want to keep them separate you can build the KK library, then build the KKS library with the `[KK port]` maps unselected.
    2. Once you make your selection, the panel will show you how much disk space and time your selection will take to process (about 2 GB for all of KK's Maps, 9 GB for all of KKS's). 
4. Press `Build` and wait a few minutes for the map data to be extracted. Clicking Cancel or closing Blender stops the build, and Resume let's you resume where it left off. 
5. When it's done, click the `Add to Asset Libraries` button under Build Report. The Asset Browser then shows a new KKBP Maps catalog with the Maps, Props and Structures you selected earlier
6. Drag a Map into your scene from the Maps catalog. There's one for each time of day. Drag in its World too for the sky and the light. To look like the game, render in EEVEE with the view transform set to Standard (Render Properties > Color Management). 
7. You can also drag Props and Structures into your scene.

The output folder holds the Map Library and the Map Bundles it was built from. Once your build is complete you can safely delete the extracted map bundle data. There's also a button in the panel to automatically delete it.
