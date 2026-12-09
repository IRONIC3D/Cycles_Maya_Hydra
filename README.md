# Cycles for Maya 2027 (`hdCycles`)

Blender Cycles integrated into **Autodesk Maya 2027** via the Hydra Render Delegate (`hdCycles`) and `mayaHydra` (OpenUSD `25.11` / MayaUSD `0.38.0`).

> This repository tracks **only** our Maya 2027 integration code, CMake modules, patches against upstream `blender/cycles`, and Maya UI/tooling scripts. Upstream Cycles sources, third-party dependencies, and compiled binaries are excluded (packaged separately for GitHub Releases).

## Features

- **GPU & CPU Rendering:** OptiX, CUDA (`sm_86`), and CPU backends with live device switching.
- **MaterialX 1.39 & LookdevX Support:** Full translation of MaterialX BSDF graphs (`ND_surface`, `ND_layer_bsdf`, `ND_mix_bsdf`, `ND_oren_nayar_diffuse_bsdf`, `ND_dielectric_bsdf`, `ND_conductor_bsdf` + `ND_artistic_ior` F82 metallic, `ND_sheen_bsdf`, `ND_open_pbr_surface`, `ND_standard_surface`), `<UDIM>` auto-discovery anchored to loaded USD/MaterialX layers, `uvtiling`/`uvoffset`, and automatic sRGB vs raw-data colorspace handling.
- **Maya Native Materials (`mayaHydra` → `UsdPreviewSurface`):** Proper handling of matte Maya `openPBRSurface` (`specularWeight = 0`) and `lambert` without stray grazing Fresnel reflections.
- **Physical Sky & Sun:** Cycles Nishita (`multiple_scattering` / `single_scattering`), Hosek-Wilkie, and Preetham sky models via `UsdLuxDomeLight` (`cycles:sky?...`) with Maya Y-up alignment, viewport Y-rotation azimuth control, and analytical sun-disc guiding (`use_sun_guiding = true`, firefly-free).
- **Exact Maya Camera Framing:** Matches Maya Viewport 2.0 & Arnold Film Fit, Overscan, Resolution Gate, and 2D Pan/Zoom while preserving physical DOF and camera motion blur.
- **Stable Viewport Switching:** Thread-safe AOV buffer synchronization and main-thread OpenGL/Hgi teardown for clean Cycles ↔ Viewport 2.0 switching.
- **Native Maya Integration:** Auto-loaded `Cycles` top-level menu, `Cycles` shelf tab, live **Cycles Render Settings** window (Sampling, Denoising, Light Paths, Clamping, Fast GI), and **Physical Sky & Sun Controls** window.

## Repository Layout

```text
cmake/
  FindUSDMaya.cmake                  # CMake find-module for Maya 2027 + MayaUSD 25.11
patches/
  cycles_hdcycles_maya2027.patch     # Unified patch against upstream blender/cycles
maya/
  hdCycles.mod.in                    # Maya module file template
  hydra/
    plugInfo.json
    hdCycles/resources/plugInfo.json
  scripts/
    userSetup.py                     # Auto-loads Cycles menu & shelf on Maya launch
    cycles_maya_ui.py                # Menu, Shelf, Render Settings UI, Physical Sky UI
    cycles_maya_tools.py             # Viewport, USD lights, sky URI, Hydra settings API
scripts/
  sync_repo.ps1                      # Syncs workspace edits <-> repo cleanly
```

## Upstream Cycles Pin

- **Repository:** `https://projects.blender.org/blender/cycles.git`
- **Base Commit:** `6ea3d9bcd` (`main`)

## Building from Source (Windows / Maya 2027)

### Prerequisites
- Autodesk Maya 2027 + MayaUSD `0.38.0` (OpenUSD `25.11`)
- Visual Studio with MSVC `v143` toolset (`14.44+`)
- CMake `3.28+` (native Windows CMake)
- NVIDIA CUDA Toolkit `13.5+` and OptiX SDK `9.1+` (for GPU kernels)

### Steps
1. Clone upstream Cycles at commit `6ea3d9bcd` into `cycles/` and pull required Windows LFS libraries into `cycles/lib/windows_x64`.
2. Copy `cmake/FindUSDMaya.cmake` into `cycles/src/cmake/Modules/FindUSDMaya.cmake`.
3. Apply the patch:
   ```powershell
   git -C cycles apply ..\patches\cycles_hdcycles_maya2027.patch
   ```
4. Configure and build `hdCycles` (Release) with `-T v143 -A x64`.
5. Stage `hdCycles.dll`, `plugInfo.json`, Cycles runtime DLLs, compiled GPU kernels (`lib/*.zst`), `maya/scripts/`, and `hdCycles.mod` into your Maya module folder (pointed to by `MAYA_MODULE_PATH` or `Documents/maya/2027/modules/`).

## Installing a Prebuilt Release Package

1. Unzip the release archive (e.g., `C:\Cycles_Maya\`).
2. Copy `hdCycles.mod` into `%USERPROFILE%\Documents\maya\2027\modules\` and update the path on line 1 to point to the extracted folder.
3. Launch Maya 2027 — the **Cycles** menu and **Cycles** shelf load automatically, and **(Technology Preview) Hydra Cycles** appears in the viewport **Renderer** menu.

## Maintainer Workflow

To refresh the patch and sync scripts before committing:
```powershell
.\scripts\sync_repo.ps1
```

## License

Licensed under the [Apache License, Version 2.0](LICENSE). See [NOTICE](NOTICE) for upstream attributions (Blender Cycles, OpenUSD, Autodesk maya-hydra).
