"""Maya Menu, Shelf, Live Monitor, Physical Sky UI, and Render Settings UI for Cycles (hdCycles)."""

import os
import maya.cmds as cmds
import maya.mel as mel

import cycles_maya_tools as tools


MENU_NAME = "CyclesMainMenu"
SHELF_NAME = "Cycles"
SKY_WIN_NAME = "CyclesPhysicalSkyUI"
SETTINGS_WIN_NAME = "CyclesRenderSettingsUI"
MONITOR_WIN_NAME = "CyclesLiveMonitorUI"

# Exact integer enum values from cycles/src/device/denoise.h
DENOISER_TYPES = [
    ("OptiX (GPU)", 2),
    ("OpenImageDenoise", 4),
    ("None", 0),
]

DENOISER_PREFILTERS = [
    ("Accurate", 3),
    ("Fast", 2),
    ("None", 1),
]

DENOISER_QUALITIES = [
    ("High", 1),
    ("Balanced", 2),
    ("Fast", 3),
]

_MONITOR_TIMER = None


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
# Live Render Monitor & AOV Bar
# ---------------------------------------------------------------------------

def _stop_monitor_timer():
    global _MONITOR_TIMER
    if _MONITOR_TIMER is not None:
        try:
            _MONITOR_TIMER.stop()
            _MONITOR_TIMER.deleteLater()
        except Exception:
            pass
        _MONITOR_TIMER = None


def _fmt_duration(seconds):
    try:
        secs = max(0.0, float(seconds))
    except Exception:
        return "0.0s"
    if secs < 60.0:
        return f"{secs:.1f}s"
    mins, rem = divmod(int(secs), 60)
    if mins < 60:
        return f"{mins}m {rem:02d}s"
    hrs, mins = divmod(mins, 60)
    return f"{hrs}h {mins:02d}m {rem:02d}s"


def show_monitor_ui():
    """Open the compact floating Cycles Live Monitor & AOV Switcher window."""
    global _MONITOR_TIMER

    tools.ensure_render_globals()
    _stop_monitor_timer()

    if cmds.window(MONITOR_WIN_NAME, exists=True):
        cmds.deleteUI(MONITOR_WIN_NAME)

    win = cmds.window(
        MONITOR_WIN_NAME,
        title="Cycles Live Monitor & AOV",
        widthHeight=(410, 215),
        sizeable=True,
        closeCommand=lambda *_: _stop_monitor_timer(),
    )
    cmds.columnLayout(adjustableColumn=True, rowSpacing=6, columnAttach=("both", 10))
    cmds.separator(height=4, style="none")

    header_lbl = cmds.text(label="Device: --  |  Resolution: --", align="left", font="boldLabelFont")
    progress_bar = cmds.progressBar(maxValue=100, width=380, height=18, progress=0)
    status_lbl = cmds.text(label="Status: Waiting for Cycles viewport...", align="left")
    mem_lbl = cmds.text(label="Memory: --  |  Denoise: --", align="left")

    cmds.separator(height=4, style="in")

    updating_ui = {"busy": False}

    def _on_aov_change(*_):
        if updating_ui["busy"]:
            return
        idx = cmds.optionMenu(aov_menu, q=True, select=True) - 1
        if 0 <= idx < len(tools.DISPLAY_PASSES):
            tools.set_display_pass(tools.DISPLAY_PASSES[idx][1])

    aov_menu = cmds.optionMenu(label="Display AOV  ", changeCommand=_on_aov_change)
    for label, _ in tools.DISPLAY_PASSES:
        cmds.menuItem(label=label)

    cur_pass = tools.get_display_pass()
    for i, (_, key) in enumerate(tools.DISPLAY_PASSES):
        if key == cur_pass:
            cmds.optionMenu(aov_menu, e=True, select=i + 1)
            break

    cmds.rowLayout(numberOfColumns=5, adjustableColumn=3, columnWidth5=(76, 86, 118, 56, 46))
    pause_btn = cmds.button(label="Pause", command=lambda *_: (tools.toggle_pause(), _poll_stats()))
    denoise_btn = cmds.button(label="Denoise", command=lambda *_: (tools.toggle_denoiser(), _poll_stats()))
    cmds.button(
        label="Save EXR / PNG...",
        backgroundColor=(0.24, 0.42, 0.56),
        command=lambda *_: tools.save_snapshot(),
    )
    cmds.button(label="Settings", command=lambda *_: show_render_settings_ui())
    cmds.button(label="Sky", command=lambda *_: show_sky_ui())
    cmds.setParent("..")

    cmds.separator(height=4, style="none")

    def _poll_stats():
        if not cmds.window(MONITOR_WIN_NAME, exists=True):
            _stop_monitor_timer()
            return

        stats = tools.read_render_stats()
        if not stats:
            cmds.text(header_lbl, e=True, label="Device: --  |  Idle (activate Hydra Cycles viewport)")
            cmds.progressBar(progress_bar, e=True, progress=0)
            cmds.text(status_lbl, e=True, label="Status: Waiting for Cycles render session...")
            cmds.text(mem_lbl, e=True, label="Memory: --  |  Denoise: --")
            return

        active = bool(stats.get("active", False))
        dev_type = stats.get("device_type", "CPU")
        dev_name = stats.get("device_name", "")
        width = int(stats.get("width", 0))
        height = int(stats.get("height", 0))
        samples = int(stats.get("samples", 0))
        max_samples = int(stats.get("max_samples", 0))
        pct = max(0.0, min(100.0, float(stats.get("percent_done", 0.0))))
        rtime = float(stats.get("render_time", 0.0))
        eta = float(stats.get("remaining_time", 0.0))
        mem_used = float(stats.get("mem_used_mb", 0.0))
        mem_peak = float(stats.get("mem_peak_mb", 0.0))
        paused = bool(stats.get("paused", False))
        converged = bool(stats.get("converged", False))
        denoise_on = bool(stats.get("use_denoise", False))
        dpass = str(stats.get("display_pass", "combined")).lower()

        res_str = f"{width}x{height}" if (width > 0 and height > 0) else "--"
        dev_short = dev_name if dev_name else dev_type
        if len(dev_short) > 34:
            dev_short = dev_short[:31] + "..."
        cmds.text(header_lbl, e=True, label=f"{dev_type} ({dev_short})  |  {res_str}")

        if not active:
            cmds.progressBar(progress_bar, e=True, progress=0)
            cmds.text(status_lbl, e=True, label="Status: Idle (Viewport 2.0 or inactive)")
        else:
            cmds.progressBar(progress_bar, e=True, progress=int(round(pct)))
            if paused:
                state = "Paused"
            elif converged or pct >= 99.9:
                state = "Done"
            else:
                state = "Rendering"
            eta_part = f"  |  ETA {_fmt_duration(eta)}" if (state == "Rendering" and eta > 0.1) else ""
            cmds.text(
                status_lbl,
                e=True,
                label=f"{state}: Sample {samples} / {max_samples} ({pct:.1f}%)  |  {_fmt_duration(rtime)}{eta_part}",
            )

        cmds.text(
            mem_lbl,
            e=True,
            label=f"Mem: {mem_used:.1f} MB (Peak {mem_peak:.1f} MB)  |  Denoise: {'ON' if denoise_on else 'OFF'}",
        )
        cmds.button(pause_btn, e=True, label=("Resume" if paused else "Pause"))
        cmds.button(denoise_btn, e=True, label=("Denoise: ON" if denoise_on else "Denoise: OFF"))

        updating_ui["busy"] = True
        try:
            for i, (_, key) in enumerate(tools.DISPLAY_PASSES):
                if key == dpass:
                    if cmds.optionMenu(aov_menu, q=True, select=True) != i + 1:
                        cmds.optionMenu(aov_menu, e=True, select=i + 1)
                    break
        finally:
            updating_ui["busy"] = False

    _poll_stats()

    try:
        try:
            from PySide6 import QtCore
        except ImportError:
            from PySide2 import QtCore

        timer = QtCore.QTimer()
        timer.setInterval(400)
        timer.timeout.connect(_poll_stats)
        timer.start()
        _MONITOR_TIMER = timer
    except Exception as exc:
        cmds.warning(f"[hdCycles] Live Monitor auto-refresh unavailable: {exc}")

    cmds.showWindow(win)
    return win


# ---------------------------------------------------------------------------
# Cycles Render Settings Window
# ---------------------------------------------------------------------------

def show_render_settings_ui():
    """Open the Cycles Render Settings window (AOVs, Snapshot, Sampling, Denoising, Light Paths, Clamping, GI)."""
    tools.ensure_render_globals()

    if cmds.window(SETTINGS_WIN_NAME, exists=True):
        cmds.deleteUI(SETTINGS_WIN_NAME)

    win = cmds.window(
        SETTINGS_WIN_NAME,
        title="Cycles Render Settings",
        widthHeight=(430, 740),
        sizeable=True,
    )
    cmds.scrollLayout(horizontalScrollBarThickness=0, childResizable=True)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=8, columnAttach=("both", 10))
    cmds.separator(height=4, style="none")

    def _get(key, default):
        val = tools.get_render_setting(key, default)
        return default if val is None else val

    # --- Device & Viewport ---
    cmds.frameLayout(label="Device, Viewport & AOV Output", collapsable=True, collapse=False, marginHeight=6, marginWidth=6)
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
    cmds.rowLayout(numberOfColumns=2, adjustableColumn=1, columnWidth2=(195, 195))
    cmds.button(label="Activate Cycles Viewport", command=lambda *_: tools.activate_cycles_viewport())
    cmds.button(label="Switch to Viewport 2.0", command=lambda *_: tools.activate_viewport2())
    cmds.setParent("..")

    cur_aov = str(_get("cycles:display_pass", "combined")).lower()

    def _on_settings_aov(*_):
        idx = cmds.optionMenu(settings_aov_menu, q=True, select=True) - 1
        if 0 <= idx < len(tools.DISPLAY_PASSES):
            tools.set_display_pass(tools.DISPLAY_PASSES[idx][1])

    settings_aov_menu = cmds.optionMenu(label="Viewport AOV  ", changeCommand=_on_settings_aov)
    for lbl, _ in tools.DISPLAY_PASSES:
        cmds.menuItem(label=lbl)
    for i, (_, val) in enumerate(tools.DISPLAY_PASSES):
        if val == cur_aov:
            cmds.optionMenu(settings_aov_menu, e=True, select=i + 1)
            break

    cmds.rowLayout(numberOfColumns=3, adjustableColumn=2, columnWidth3=(115, 155, 115))
    cmds.button(label="Pause / Resume", command=lambda *_: tools.toggle_pause())
    cmds.button(
        label="Save Snapshot (EXR / PNG)...",
        backgroundColor=(0.24, 0.42, 0.56),
        command=lambda *_: tools.save_snapshot(),
    )
    cmds.button(label="Live Monitor...", command=lambda *_: show_monitor_ui())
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
        cur_val = _get(key, default)

        def _on_change(*_):
            idx = cmds.optionMenu(menu, q=True, select=True) - 1
            if 0 <= idx < len(items):
                tools.set_render_setting(key, items[idx][1])

        menu = cmds.optionMenu(label=f"{label}  ", changeCommand=_on_change)
        for lbl, _ in items:
            cmds.menuItem(label=lbl)
        for i, (_, val) in enumerate(items):
            if val == cur_val or str(val).lower() == str(cur_val).lower():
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
    _option_menu("Denoiser Type", "cycles:integrator:denoiser_type", DENOISER_TYPES, 4)
    _checkbox("Denoise on GPU", "cycles:integrator:denoise_use_gpu", True)
    _int_slider("Start Sample", "cycles:integrator:denoise_start_sample", 0, 64, 1024, 0)
    _option_menu("Prefilter", "cycles:integrator:denoiser_prefilter", DENOISER_PREFILTERS, 3)
    _option_menu("Quality", "cycles:integrator:denoiser_quality", DENOISER_QUALITIES, 1)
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

    cmds.menuItem(divider=True, dividerLabel="Controls & Output")
    cmds.menuItem(
        label="Live Render Monitor & AOV Bar...",
        annotation="Open floating Cycles progress bar, stats HUD, AOV switcher, and snapshot controls",
        command=lambda *_: show_monitor_ui(),
    )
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
        label="Save Snapshot (EXR / PNG)...",
        annotation="Save current Cycles viewport buffer directly to 32-bit EXR or 8-bit PNG/JPG",
        command=lambda *_: tools.save_snapshot(),
    )
    cmds.menuItem(
        label="Pause / Resume Render",
        annotation="Pause or resume Cycles interactive rendering without resetting samples",
        command=lambda *_: tools.toggle_pause(),
    )
    cmds.menuItem(
        label="Toggle Denoiser",
        annotation="Toggle Cycles viewport denoiser on/off",
        command=lambda *_: tools.toggle_denoiser(),
    )

    aov_sub = cmds.menuItem(label="Display AOV", subMenu=True, tearOff=True)
    for lbl, key in tools.DISPLAY_PASSES:
        cmds.menuItem(
            label=lbl,
            parent=aov_sub,
            command=lambda *_, k=key: tools.set_display_pass(k),
        )
    cmds.setParent(menu, menu=True)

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
        "Monitor",
        "Open Cycles Live Render Monitor, Progress HUD & AOV Bar",
        "renderView.png",
        "import cycles_maya_ui; cycles_maya_ui.show_monitor_ui()",
    ),
    (
        "Snap",
        "Save Cycles Render Snapshot (32-bit EXR or 8-bit PNG/JPG)",
        "camera.png",
        "import cycles_maya_tools; cycles_maya_tools.save_snapshot()",
    ),
    (
        "Pause",
        "Pause / Resume active Cycles viewport render",
        "pause.png",
        "import cycles_maya_tools; cycles_maya_tools.toggle_pause()",
    ),
    (
        "Settings",
        "Open Cycles Render Settings (AOVs, Samples, Denoiser, Bounces, Clamping)",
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
