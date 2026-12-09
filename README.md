# Cycles for Maya 2027 (`Cycles_Maya_Hydra`)

Welcome! This project brings **Blender's Cycles** path-tracing render engine natively into **Autodesk Maya 2027** using Maya's **Hydra (`mayaHydra`)** viewport architecture and **LookdevX / MaterialX** shading pipeline.

The goal is to give Maya artists a fast, open-source, physically based GPU/CPU viewport renderer that works directly with modern USD stages, LookdevX MaterialX graphs, and Maya's native scene objects — without needing a separate scene exporter or jumping back and forth between DCCs.

> **Repository scope:** This repository contains **only** the Maya 2027 integration code, CMake modules, patches against upstream `blender/cycles`, and Maya UI/tooling scripts. Upstream Cycles sources, third-party dependencies, and compiled binaries are excluded here and distributed separately via GitHub Releases.

---

## What It Currently Supports

- **Interactive Viewport Rendering (`(Technology Preview) Hydra Cycles`)**
  - Clean switching between **Hydra Cycles** and **Maya Viewport 2.0** (no context/teardown crashes).
  - Exact Maya camera framing match (Film Fit, Overscan, Resolution Gate, 2D Pan/Zoom, physical DOF, and camera motion samples).
- **GPU & CPU Backends**
  - **NVIDIA OptiX (GPU)**, **CUDA (GPU)**, and **CPU** rendering with live device switching from the Maya UI.
- **Materials & Shading (LookdevX / MaterialX 1.39 + Maya Native)**
  - **MaterialX BSDF Graphs:** `ND_surface`, `ND_layer_bsdf` (dielectric clearcoat, masked layers, energy-conserving sheen), `ND_mix_bsdf`, `ND_oren_nayar_diffuse_bsdf`, `ND_burley_diffuse_bsdf`, `ND_dielectric_bsdf`, `ND_conductor_bsdf` + `ND_artistic_ior` (F82 metallic), `ND_sheen_bsdf`.
  - **MaterialX Monolithic Shaders:** `ND_open_pbr_surface` and `ND_standard_surface`.
  - **MaterialX Utility & Texture Nodes:** `<UDIM>` auto-discovery anchored to loaded USD/MaterialX layers, `ND_image_*`, `ND_tiledimage_*` (`uvtiling` / `uvoffset`), `ND_normalmap`, `ND_bump`, `ND_displacement`, math/vector/color/geometry ops (`exp`, `ln`, `contrast`, `remap`, `clamp`, `invert`, `mix`, `extract`/`separate`/`combine`, `viewdirection`, `normal`, `dotproduct`, `rotate3d`, noise).
  - **Automatic Colorspace Handling:** sRGB → linear decoding for 8-bit PNG/JPG color textures and raw/linear handling for normal, roughness, and mask data maps.
  - **Maya Native Materials (`mayaHydra` → `UsdPreviewSurface`):** Maya `openPBRSurface`, `standardSurface`, `lambert`, `blinn`, and `phong` (including proper matte `specularWeight = 0` response without stray grazing reflections).
- **Lighting & Physical Sky**
  - Standard USD lights: `DomeLight` (HDRI/EXR), `RectLight` (Area), `SphereLight`, `DiskLight`, and `DistantLight` (Sun).
  - **Cycles Physical Sky & Sun:** Nishita (`Multiple Scattering` & `Single Scattering`), `Hosek-Wilkie`, and `Preetham` sky models with Maya Y-up horizon alignment, viewport Y-rotation azimuth control, and analytical sun-disc importance sampling (firefly-free).
- **Maya UI & Controls**
  - Auto-loaded **`Cycles` top-level menu** and **`Cycles` shelf** on Maya startup (`userSetup.py`).
  - **Cycles Render Settings window:** live controls for Compute Device, Sampling & Presets, Adaptive Sampling, Denoising (`OptiX` / `OpenImageDenoise`), Light Path Bounces, Clamping & Caustics, and Fast GI / AO.
  - **Cycles Physical Sky & Sun Controls window:** live sliders for sky model, sun disc/elevation/rotation/size/intensity, exposure, altitude, air, aerosol, and ozone.

---

## Known Limitations

- **Windows & Maya 2027 Only (for now):** Currently built and tested on Windows x64 with Maya 2027, MayaUSD `0.38.0` (OpenUSD `25.11`), CUDA `13.5+` (`sm_86`), and OptiX `9.1+`.
- **Interactive Viewport Focus:** Built around interactive Hydra viewport rendering; standalone batch/render-farm CLI rendering (`Render.exe`) and full Maya Render View / AOV multi-layer EXR export workflows are not yet complete.
- **Maya Native Lights & Shaders:** Native Maya/Arnold lights and complex Maya Hypershade networks only transfer what `mayaHydra` bridges into Hydra; for full fidelity, use USD lights (`UsdLux`) and LookdevX / MaterialX shaders.
- **Physical Sky Attribute Editor:** Because `UsdImagingLightAdapter` strips custom attributes from `UsdLuxDomeLight`, Cycles sky parameters are encoded via `texture:file` (`cycles:sky?...`) and edited through the **Cycles Physical Sky & Sun Controls** UI rather than Maya's default Attribute Editor.
- **MaterialX Coverage:** Covers the core MaterialX 1.39 BSDF/OpenPBR/StandardSurface node set (verified on complex multi-layer benchmarks like ASWF `MaterialXTeapotLion-1.0`), but exotic/custom MaterialX nodes, OSL shaders, and full subsurface/anisotropic tangent-rotation edge cases may still need mapping work.
- **GPU Architecture Targeting:** Current prebuilt kernels target NVIDIA Ampere+ (`sm_86`) and OptiX; older CUDA architectures, AMD HIP, and Intel oneAPI are not yet packaged.

---

## Future Work / Roadmap

- [ ] **Render Settings & AOV Pipeline:** Multi-pass AOV viewer (Albedo, Normal, Depth, Crypto/ID, Light Groups), Render View / Render-to-Disk EXR output, and Maya batch rendering support.
- [ ] **Deeper LookdevX & Cycles Native Nodes:** Native Cycles shader node definitions in LookdevX, OSL support, and expanded MaterialX 1.39 coverage (subsurface, thin-film, transmission/dispersion, procedural noises).
- [ ] **Volumes & Geometry:** Full OpenVDB volume shading, true adaptive subdivision & micro-displacement, curves/hair (`PrincipledHairBsdf`), and point cloud / Bifrost instancing polish.
- [ ] **Expanded Light Tooling:** Native Maya-friendly light manipulators/locators for Cycles Physical Sky, IES light profiles, portal lights, and Light Linking support.
- [ ] **Broader Hardware & Packaging:** Multi-architecture CUDA kernel builds, automated CI build/release packaging (`.zip` + installer), and Linux support.

---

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

All new work is developed on feature branches and merged into `main` once tested and verified. To refresh the patch and sync scripts before committing:
```powershell
.\scripts\sync_repo.ps1
```

## License

Licensed under the [Apache License, Version 2.0](LICENSE). See [NOTICE](NOTICE) for upstream attributions (Blender Cycles, OpenUSD, Autodesk maya-hydra).
