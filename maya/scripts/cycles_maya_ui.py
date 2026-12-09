"""Maya Menu, Shelf, Physical Sky UI, and Render Settings UI for Cycles (hdCycles)."""

import os
import maya.cmds as cmds
import maya.mel as mel

import cycles_maya_tools as tools


MENU_NAME = "CyclesMainMenu"
SHELF_NAME = "Cycles"
SKY_WIN_NAME = "CyclesPhysicalSkyUI"
SETTINGS_WIN_NAME = "CyclesRenderSettingsUI"

DENOISER_TYPES = [
    ("OptiX (GPU)", "optix"),
    ("OpenImageDenoise", "openimagedenoise"),
    ("None", "none"),
]

DENOISER_PREFILTERS = [
    ("Accurate", "accurate"),
    ("Fast", "fast"),
    ("None", "none"),
]

DENOISER_QUALITIES = [
    ("High", "high"),
    ("Balanced", "balanced"),
    ("Fast", "fast"),
]


# ---------------------------------------------------------------------------
# Physical Sky & Sun Control Panel
# ---------------------------------------------------------------------------

def show_sky_ui(prim_path="/CyclesPhysicalSky"):
    """Open an interactive Maya control panel for Cycles Physical Sky & Device selection."""
    from pxr import UsdLux

    if cmds.window(SKY_WIN_NAME, exists=True):
        cmds.deleteUI(SKY_WIN_NAME)

    stage_proxy, stage = tools._find_stage_and_sky(prim_path=prim_path, create_stage=True)
    cur = tools._parse_sky_uri("")
    cur_intensity = 0.25
    cur_exposure = -2.0

    if stage:
        prim = stage.GetPrimAtPath(prim_path)
        if prim and prim.IsValid():
            dome = UsdLux.DomeLight(prim)
            tf = dome.GetTextureFileAttr().Get()
            if tf:
                cur = tools._parse_sky_uri(tf.path)
            iv = dome.GetIntensityAttr().Get()
            if iv is not None:
                cur_intensity = float(iv)
            ev = dome.GetExposureAttr().Get()
            if ev is not None:
                cur_exposure = float(ev)
        else:
            tools.create_physical_sky(stage_proxy=stage_proxy, prim_path=prim_path)

    win = cmds.window(
        SKY_WIN_NAME,
        title="Cycles Physical Sky & Controls",
        widthHeight=(380, 465),
        sizeable=True,
    )
    cmds.columnLayout(adjustableColumn=True, rowSpacing=6, columnAttach=("both", 10))
    cmds.separator(height=6, style="none")

    # Device selector
    cmds.frameLayout(label="Compute Device", collapsable=False, marginHeight=6, marginWidth=6)
    cmds.rowLayout(numberOfColumns=3, adjustableColumn=1, columnWidth3=(115, 115, 115))
    cur_dev = os.environ.get("CYCLES_DEVICE", "OPTIX").upper()
    cmds.button(
        label="OptiX (GPU)" + (" *" if cur_dev == "OPTIX" else ""),
        command=lambda *_: (tools.set_device("OPTIX"), show_sky_ui(prim_path)),
    )
    cmds.button(
        label="CUDA (GPU)" + (" *" if cur_dev == "CUDA" else ""),
        command=lambda *_: (tools.set_device("CUDA"), show_sky_ui(prim_path)),
    )
    cmds.button(
        label="CPU" + (" *" if cur_dev == "CPU" else ""),
        command=lambda *_: (tools.set_device("CPU"), show_sky_ui(prim_path)),
    )
    cmds.setParent("..")
    cmds.setParent("..")

    # Sky controls
    cmds.frameLayout(label=f"Physical Sky ({prim_path})", collapsable=False, marginHeight=6, marginWidth=6)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=4)

    ctrls = {}

    def _apply(*_):
        idx = cmds.optionMenu(ctrls["type"], q=True, select=True) - 1
        sky_type = tools.SKY_MODELS[max(0, min(idx, len(tools.SKY_MODELS) - 1))][1]
        tools.create_physical_sky(
            stage_proxy=stage_proxy,
            prim_path=prim_path,
            sky_type=sky_type,
            sun_disc=cmds.checkBox(ctrls["sun_disc"], q=True, value=True),
            sun_elevation=cmds.floatSliderGrp(ctrls["elevation"], q=True, value=True),
            sun_rotation=cmds.floatSliderGrp(ctrls["rotation"], q=True, value=True),
            sun_size=cmds.floatSliderGrp(ctrls["sun_size"], q=True, value=True),
            sun_intensity=cmds.floatSliderGrp(ctrls["sun_intensity"], q=True, value=True),
            exposure=cmds.floatSliderGrp(ctrls["exposure"], q=True, value=True),
            intensity=cmds.floatSliderGrp(ctrls["intensity"], q=True, value=True),
            altitude=cmds.floatSliderGrp(ctrls["altitude"], q=True, value=True),
            air_density=cmds.floatSliderGrp(ctrls["air"], q=True, value=True),
            aerosol_density=cmds.floatSliderGrp(ctrls["aerosol"], q=True, value=True),
            ozone_density=cmds.floatSliderGrp(ctrls["ozone"], q=True, value=True),
        )

    ctrls["type"] = cmds.optionMenu(label="Sky Model  ", changeCommand=_apply)
    for label, _ in tools.SKY_MODELS:
        cmds.menuItem(label=label)
    for i, (_, val) in enumerate(tools.SKY_MODELS):
        if val == cur["type"]:
            cmds.optionMenu(ctrls["type"], e=True, select=i + 1)
            break

    ctrls["sun_disc"] = cmds.checkBox(label="Sun Disc", value=cur["sun_disc"], changeCommand=_apply)

    def _slider(key, label, vmin, vmax, val):
        ctrls[key] = cmds.floatSliderGrp(
            label=label,
            field=True,
            minValue=vmin,
            maxValue=vmax,
            fieldMinValue=-10000.0,
            fieldMaxValue=100000.0,
            value=val,
            columnWidth3=(105, 60, 165),
            dragCommand=_apply,
            changeCommand=_apply,
        )

    _slider("elevation", "Sun Elevation", -10.0, 90.0, cur["elevation"])
    _slider("rotation", "Sun Rotation", 0.0, 360.0, cur["rotation"])
    _slider("sun_size", "Sun Size (deg)", 0.1, 10.0, cur["sun_size"])
    _slider("sun_intensity", "Sun Intensity", 0.0, 10.0, cur["sun_intensity"])
    _slider("exposure", "Exposure", -8.0, 4.0, cur_exposure)
    _slider("intensity", "Intensity", 0.0, 5.0, cur_intensity)
    _slider("altitude", "Altitude (m)", 0.0, 10000.0, cur["altitude"])
    _slider("air", "Air Density", 0.0, 10.0, cur["air"])
    _slider("aerosol", "Aerosol (Dust)", 0.0, 10.0, cur["aerosol"])
    _slider("ozone", "Ozone Density", 0.0, 10.0, cur["ozone"])

    cmds.setParent("..")
    cmds.setParent("..")
    cmds.showWindow(win)
    return win


# ---------------------------------------------------------------------------
# Cycles Render Settings Window
# ---------------------------------------------------------------------------

def show_render_settings_ui():
    """Open the Cycles Render Settings window (Sampling, Denoising, Light Paths, Clamping, GI)."""
    tools.ensure_render_globals()

    if cmds.window(SETTINGS_WIN_NAME, exists=True):
        cmds.deleteUI(SETTINGS_WIN_NAME)

    win = cmds.window(
        SETTINGS_WIN_NAME,
        title="Cycles Render Settings",
        widthHeight=(420, 680),
        sizeable=True,
    )
    cmds.scrollLayout(horizontalScrollBarThickness=0, childResizable=True)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=8, columnAttach=("both", 10))
    cmds.separator(height=4, style="none")

    def _get(key, default):
        val = tools.get_render_setting(key, default)
        return default if val is None else val

    # --- Device & Viewport ---
    cmds.frameLayout(label="Device & Viewport", collapsable=True, collapse=False, marginHeight=6, marginWidth=6)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=6)
    cmds.rowLayout(numberOfColumns=3, adjustableColumn=1, columnWidth3=(125, 125, 125))
    cur_dev = os.environ.get("CYCLES_DEVICE", "OPTIX").upper()
    cmds.button(
        label="OptiX (GPU)" + (" *" if cur_dev == "OPTIX" else ""),
        command=lambda *_: (tools.set_device("OPTIX"), show_render_settings_ui()),
    )
    cmds.button(
        label="CUDA (GPU)" + (" *" if cur_dev == "CUDA" else ""),
        command=lambda *_: (tools.set_device("CUDA"), show_render_settings_ui()),
    )
    cmds.button(
        label="CPU" + (" *" if cur_dev == "CPU" else ""),
        command=lambda *_: (tools.set_device("CPU"), show_render_settings_ui()),
    )
    cmds.setParent("..")
    cmds.rowLayout(numberOfColumns=2, adjustableColumn=1, columnWidth2=(190, 190))
    cmds.button(label="Activate Cycles Viewport", command=lambda *_: tools.activate_cycles_viewport())
    cmds.button(label="Switch to Viewport 2.0", command=lambda *_: tools.activate_viewport2())
    cmds.setParent("..")
    cmds.setParent("..")
    cmds.setParent("..")

    def _int_slider(label, key, vmin, vmax, fmax, default):
        val = int(_get(key, default))
        ctrl = cmds.intSliderGrp(
            label=label,
            field=True,
            minValue=vmin,
            maxValue=vmax,
            fieldMinValue=vmin,
            fieldMaxValue=fmax,
            value=val,
            columnWidth3=(145, 65, 165),
            changeCommand=lambda v, k=key: tools.set_render_setting(k, int(v)),
        )
        return ctrl

    def _float_slider(label, key, vmin, vmax, fmax, default, pre=3):
        val = float(_get(key, default))
        ctrl = cmds.floatSliderGrp(
            label=label,
            field=True,
            precision=pre,
            minValue=vmin,
            maxValue=vmax,
            fieldMinValue=0.0,
            fieldMaxValue=fmax,
            value=val,
            columnWidth3=(145, 65, 165),
            changeCommand=lambda v, k=key: tools.set_render_setting(k, float(v)),
        )
        return ctrl

    def _checkbox(label, key, default):
        val = bool(_get(key, default))
        ctrl = cmds.checkBox(
            label=label,
            value=val,
            changeCommand=lambda v, k=key: tools.set_render_setting(k, bool(v)),
        )
        return ctrl

    def _option_menu(label, key, items, default):
        cur_val = str(_get(key, default)).lower()

        def _on_change(*_):
            idx = cmds.optionMenu(menu, q=True, select=True) - 1
            if 0 <= idx < len(items):
                tools.set_render_setting(key, items[idx][1])

        menu = cmds.optionMenu(label=f"{label}  ", changeCommand=_on_change)
        for lbl, _ in items:
            cmds.menuItem(label=lbl)
        for i, (_, val) in enumerate(items):
            if val == cur_val:
                cmds.optionMenu(menu, e=True, select=i + 1)
                break
        return menu

    # --- Sampling ---
    cmds.frameLayout(label="Sampling", collapsable=True, collapse=False, marginHeight=6, marginWidth=6)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=4)
    samples_ctrl = _int_slider("Max Samples", "cycles:samples", 1, 2048, 65536, 1024)

    def _set_samples_preset(n):
        cmds.intSliderGrp(samples_ctrl, e=True, value=n)
        tools.set_render_setting("cycles:samples", n)

    cmds.rowLayout(numberOfColumns=5, adjustableColumn=1, columnWidth5=(145, 56, 56, 56, 56))
    cmds.text(label="Sample Presets", align="right")
    for n in (32, 128, 512, 1024):
        cmds.button(label=str(n), command=lambda *_, v=n: _set_samples_preset(v))
    cmds.setParent("..")

    _float_slider("Time Limit (sec)", "cycles:time_limit", 0.0, 120.0, 86400.0, 0.0, pre=1)
    _checkbox("Adaptive Sampling", "cycles:integrator:use_adaptive_sampling", True)
    _float_slider("Noise Threshold", "cycles:integrator:adaptive_threshold", 0.001, 0.2, 1.0, 0.01, pre=4)
    _int_slider("Adaptive Min Samples", "cycles:integrator:adaptive_min_samples", 0, 256, 4096, 0)
    _checkbox("Use Light Tree", "cycles:integrator:use_light_tree", True)
    _int_slider("Seed", "cycles:integrator:seed", 0, 1000, 1000000, 0)
    cmds.setParent("..")
    cmds.setParent("..")

    # --- Denoising ---
    cmds.frameLayout(label="Denoising", collapsable=True, collapse=False, marginHeight=6, marginWidth=6)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=4)
    _checkbox("Use Denoiser", "cycles:integrator:use_denoise", False)
    _option_menu("Denoiser Type", "cycles:integrator:denoiser_type", DENOISER_TYPES, "openimagedenoise")
    _checkbox("Denoise on GPU", "cycles:integrator:denoise_use_gpu", True)
    _int_slider("Start Sample", "cycles:integrator:denoise_start_sample", 0, 64, 1024, 0)
    _option_menu("Prefilter", "cycles:integrator:denoiser_prefilter", DENOISER_PREFILTERS, "accurate")
    _option_menu("Quality", "cycles:integrator:denoiser_quality", DENOISER_QUALITIES, "high")
    cmds.setParent("..")
    cmds.setParent("..")

    # --- Light Paths (Bounces) ---
    cmds.frameLayout(label="Light Paths (Max Bounces)", collapsable=True, collapse=False, marginHeight=6, marginWidth=6)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=4)
    _int_slider("Total", "cycles:integrator:max_bounce", 0, 32, 128, 7)
    _int_slider("Diffuse", "cycles:integrator:max_diffuse_bounce", 0, 32, 128, 7)
    _int_slider("Glossy", "cycles:integrator:max_glossy_bounce", 0, 32, 128, 7)
    _int_slider("Transmission", "cycles:integrator:max_transmission_bounce", 0, 32, 128, 7)
    _int_slider("Volume", "cycles:integrator:max_volume_bounce", 0, 32, 128, 7)
    _int_slider("Transparent", "cycles:integrator:transparent_max_bounce", 0, 32, 128, 7)
    cmds.setParent("..")
    cmds.setParent("..")

    # --- Clamping & Caustics ---
    cmds.frameLayout(label="Clamping & Caustics", collapsable=True, collapse=True, marginHeight=6, marginWidth=6)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=4)
    _float_slider("Direct Clamp", "cycles:integrator:sample_clamp_direct", 0.0, 50.0, 1000.0, 0.0, pre=2)
    _float_slider("Indirect Clamp", "cycles:integrator:sample_clamp_indirect", 0.0, 50.0, 1000.0, 10.0, pre=2)
    _float_slider("Filter Glossy", "cycles:integrator:filter_glossy", 0.0, 10.0, 100.0, 1.0, pre=2)
    _checkbox("Reflective Caustics", "cycles:integrator:caustics_reflective", True)
    _checkbox("Refractive Caustics", "cycles:integrator:caustics_refractive", True)
    cmds.setParent("..")
    cmds.setParent("..")

    # --- Fast GI / Ambient Occlusion ---
    cmds.frameLayout(label="Fast GI / Ambient Occlusion", collapsable=True, collapse=True, marginHeight=6, marginWidth=6)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=4)
    _int_slider("AO Bounces", "cycles:integrator:ao_bounces", 0, 16, 64, 0)
    _float_slider("AO Factor", "cycles:integrator:ao_factor", 0.0, 1.0, 10.0, 0.0, pre=2)
    _float_slider("AO Distance", "cycles:integrator:ao_distance", 0.0, 100.0, 100000.0, 10.0, pre=2)
    cmds.setParent("..")
    cmds.setParent("..")

    # --- Utility Footer ---
    cmds.separator(height=4, style="in")
    cmds.rowLayout(numberOfColumns=2, adjustableColumn=1, columnWidth2=(190, 190))
    cmds.button(label="Refresh UI", command=lambda *_: show_render_settings_ui())
    cmds.button(label="Open Native Hydra Options", command=lambda *_: tools.open_native_hydra_options())
    cmds.setParent("..")
    cmds.separator(height=8, style="none")

    cmds.showWindow(win)
    return win


# ---------------------------------------------------------------------------
# Maya Top-Level Menu
# ---------------------------------------------------------------------------

def install_menu():
    """Install (or rebuild) the top-level 'Cycles' menu in Maya's main menu bar."""
    if cmds.about(batch=True):
        return None

    main_win = mel.eval("$tmpVar = $gMainWindow")
    if cmds.menu(MENU_NAME, exists=True):
        cmds.deleteUI(MENU_NAME, menu=True)

    menu = cmds.menu(MENU_NAME, label="Cycles", parent=main_win, tearOff=True)

    cmds.menuItem(
        label="Activate Cycles Viewport",
        annotation="Switch the active viewport to (Technology Preview) Hydra Cycles",
        command=lambda *_: tools.activate_cycles_viewport(),
    )
    cmds.menuItem(
        label="Switch to Viewport 2.0",
        annotation="Switch the active viewport back to Maya Viewport 2.0",
        command=lambda *_: tools.activate_viewport2(),
    )

    cmds.menuItem(divider=True, dividerLabel="Controls & Settings")
    cmds.menuItem(
        label="Cycles Render Settings...",
        annotation="Open Cycles Sampling, Denoising, Light Paths, and Clamping controls",
        command=lambda *_: show_render_settings_ui(),
    )
    cmds.menuItem(
        label="Physical Sky & Sun Controls...",
        annotation="Open Cycles Physical Sky, Atmosphere, and Compute Device panel",
        command=lambda *_: show_sky_ui(),
    )
    cmds.menuItem(
        label="Toggle Denoiser",
        annotation="Toggle Cycles viewport denoiser on/off",
        command=lambda *_: tools.toggle_denoiser(),
    )
    cmds.menuItem(
        label="Native Hydra Cycles Options...",
        annotation="Open Maya's built-in Hydra Cycles options window",
        command=lambda *_: tools.open_native_hydra_options(),
    )

    cmds.menuItem(divider=True, dividerLabel="Lights")
    cmds.menuItem(
        label="Create Physical Sky (Nishita)",
        annotation="Create or select CyclesPhysicalSky UsdLuxDomeLight",
        command=lambda *_: (tools.create_physical_sky(), show_sky_ui()),
    )
    cmds.menuItem(
        label="Create HDRI Dome Light...",
        annotation="Browse for an EXR/HDR image and create a UsdLuxDomeLight",
        command=lambda *_: tools.create_hdri_dome_light(),
    )
    cmds.menuItem(
        label="Create Area Light (USD RectLight)",
        annotation="Create a USD RectLight on the active stage",
        command=lambda *_: tools.create_rect_light(),
    )
    cmds.menuItem(
        label="Create Sphere Light (USD SphereLight)",
        annotation="Create a USD SphereLight on the active stage",
        command=lambda *_: tools.create_sphere_light(),
    )
    cmds.menuItem(
        label="Create Sun Light (USD DistantLight)",
        annotation="Create a USD DistantLight on the active stage",
        command=lambda *_: tools.create_distant_light(),
    )

    cmds.menuItem(divider=True, dividerLabel="Compute Device")
    dev_sub = cmds.menuItem(label="Compute Device", subMenu=True, tearOff=True)
    cmds.menuItem(label="OptiX (GPU)", parent=dev_sub, command=lambda *_: tools.set_device("OPTIX"))
    cmds.menuItem(label="CUDA (GPU)", parent=dev_sub, command=lambda *_: tools.set_device("CUDA"))
    cmds.menuItem(label="CPU", parent=dev_sub, command=lambda *_: tools.set_device("CPU"))
    cmds.setParent(menu, menu=True)

    cmds.menuItem(divider=True)
    cmds.menuItem(
        label="Rebuild Cycles Shelf",
        annotation="Recreate the Cycles shelf tab with default buttons",
        command=lambda *_: install_shelf(rebuild=True),
    )

    return menu


# ---------------------------------------------------------------------------
# Maya Shelf
# ---------------------------------------------------------------------------

SHELF_BUTTONS = [
    (
        "Cycles",
        "Toggle active viewport between Hydra Cycles and Viewport 2.0",
        "render.png",
        "import cycles_maya_tools; cycles_maya_tools.toggle_cycles_viewport()",
    ),
    (
        "Settings",
        "Open Cycles Render Settings (Samples, Denoiser, Bounces, Clamping)",
        "renderGlobals.png",
        "import cycles_maya_ui; cycles_maya_ui.show_render_settings_ui()",
    ),
    (
        "Sky UI",
        "Open Cycles Physical Sky & Sun Controls",
        "ambientLight.png",
        "import cycles_maya_ui; cycles_maya_ui.show_sky_ui()",
    ),
    (
        "+Sky",
        "Create Physical Sky (Nishita DomeLight) and open controls",
        "directionalLight.png",
        "import cycles_maya_tools, cycles_maya_ui; cycles_maya_tools.create_physical_sky(); cycles_maya_ui.show_sky_ui()",
    ),
    (
        "+HDRI",
        "Create USD DomeLight with an HDRI / EXR map",
        "fileTexture.png",
        "import cycles_maya_tools; cycles_maya_tools.create_hdri_dome_light()",
    ),
    (
        "+Area",
        "Create USD RectLight (Area Light)",
        "areaLight.png",
        "import cycles_maya_tools; cycles_maya_tools.create_rect_light()",
    ),
    (
        "+Sphere",
        "Create USD SphereLight",
        "pointLight.png",
        "import cycles_maya_tools; cycles_maya_tools.create_sphere_light()",
    ),
    (
        "Denoise",
        "Toggle Cycles Denoiser On/Off",
        "smooth.png",
        "import cycles_maya_tools; cycles_maya_tools.toggle_denoiser()",
    ),
    (
        "OptiX",
        "Switch Cycles Compute Device to OptiX (GPU)",
        "hardwareRender.png",
        "import cycles_maya_tools; cycles_maya_tools.set_device('OPTIX')",
    ),
    (
        "CPU",
        "Switch Cycles Compute Device to CPU",
        "out_time.png",
        "import cycles_maya_tools; cycles_maya_tools.set_device('CPU')",
    ),
]


def install_shelf(rebuild=False):
    """Create (or optionally rebuild) the 'Cycles' shelf tab in Maya."""
    if cmds.about(batch=True):
        return None

    shelf_top = mel.eval("$tmpVar = $gShelfTopLevel")
    if not cmds.tabLayout(shelf_top, exists=True):
        return None

    if cmds.shelfLayout(SHELF_NAME, exists=True):
        if not rebuild:
            return SHELF_NAME
        # Clear existing buttons cleanly without deleting the tab order
        children = cmds.shelfLayout(SHELF_NAME, q=True, childArray=True) or []
        for child in children:
            cmds.deleteUI(child)
        shelf = SHELF_NAME
    else:
        shelf = cmds.shelfLayout(SHELF_NAME, parent=shelf_top)

    for label, ann, icon, cmd in SHELF_BUTTONS:
        cmds.shelfButton(
            parent=shelf,
            label=label,
            imageOverlayLabel=label,
            annotation=ann,
            image1=icon,
            sourceType="python",
            command=cmd,
            style="iconOnly",
        )

    return shelf


def install_ui(rebuild_shelf=False):
    """Install both the Cycles top-level menu and shelf."""
    install_menu()
    install_shelf(rebuild=rebuild_shelf)
    print("[hdCycles] Installed Cycles menu and shelf.")
