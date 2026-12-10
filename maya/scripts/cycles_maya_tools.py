"""Helper utilities for Cycles (hdCycles) in Maya 2027."""

import json
import os
import tempfile
import urllib.parse
import maya.cmds as cmds
import maya.mel as mel


HYDRA_RENDERER_ID = "HdCyclesPlugin"
HYDRA_OVERRIDE_NAME = "mayaHydraRenderOverride_HdCyclesPlugin"

COMPUTE_DEVICES = [
    ("OptiX", "OPTIX"),
    ("OptiX + CPU", "OPTIX+CPU"),
    ("CUDA", "CUDA"),
    ("CUDA + CPU", "CUDA+CPU"),
    ("CPU", "CPU"),
]

SKY_MODELS = [
    ("Multiple Scattering (Nishita)", "multiple_scattering"),
    ("Single Scattering (Nishita)", "single_scattering"),
    ("Hosek-Wilkie", "hosek_wilkie"),
    ("Preetham", "preetham"),
]

DISPLAY_PASSES = [
    ("Beauty (Combined)", "combined"),
    ("Diffuse Color (Albedo)", "diffuse_color"),
    ("Diffuse Direct", "diffuse_direct"),
    ("Diffuse Indirect", "diffuse_indirect"),
    ("Glossy Color", "glossy_color"),
    ("Glossy Direct", "glossy_direct"),
    ("Glossy Indirect", "glossy_indirect"),
    ("Transmission Color", "transmission_color"),
    ("Transmission Direct", "transmission_direct"),
    ("Transmission Indirect", "transmission_indirect"),
    ("Emission", "emission"),
    ("Background", "background"),
    ("Ambient Occlusion (AO)", "ao"),
    ("Normal", "normal"),
    ("Depth (Z)", "depth"),
    ("Mist", "mist"),
    ("Position (World)", "position"),
    ("UV", "uv"),
    ("Roughness", "roughness"),
    ("Denoising Albedo", "denoising_albedo"),
    ("Denoising Normal", "denoising_normal"),
    ("Sample Count", "sample_count"),
]

_DISPLAY_PASS_LABELS = {key: label for label, key in DISPLAY_PASSES}


def _build_sky_uri(sky_type="multiple_scattering", sun_disc=True, sun_size=0.545,
                   sun_intensity=1.0, sun_elevation=25.0, sun_rotation=45.0,
                   altitude=100.0, air_density=1.0, aerosol_density=1.0, ozone_density=1.0):
    return (
        f"cycles:sky?type={sky_type}"
        f"&sun_disc={1 if sun_disc else 0}"
        f"&sun_size={float(sun_size)}"
        f"&sun_intensity={float(sun_intensity)}"
        f"&elevation={float(sun_elevation)}"
        f"&rotation={float(sun_rotation)}"
        f"&altitude={float(altitude)}"
        f"&air={float(air_density)}"
        f"&aerosol={float(aerosol_density)}"
        f"&ozone={float(ozone_density)}"
    )


def _parse_sky_uri(uri):
    params = {
        "type": "multiple_scattering",
        "sun_disc": True,
        "sun_size": 0.545,
        "sun_intensity": 1.0,
        "elevation": 25.0,
        "rotation": 45.0,
        "altitude": 100.0,
        "air": 1.0,
        "aerosol": 1.0,
        "ozone": 1.0,
    }
    if uri and uri.startswith("cycles:sky?"):
        q = urllib.parse.parse_qs(uri.split("?", 1)[1])
        if "type" in q:
            params["type"] = q["type"][0]
        if "sun_disc" in q:
            params["sun_disc"] = q["sun_disc"][0] in ("1", "true", "True")
        for k in ("sun_size", "sun_intensity", "elevation", "rotation", "altitude", "air", "aerosol", "ozone"):
            if k in q:
                try:
                    params[k] = float(q[k][0])
                except ValueError:
                    pass
    return params


def get_icon_path(icon_name):
    """Resolve a Cycles icon file from the sibling ../icons/ directory."""
    scripts_dir = os.path.dirname(os.path.abspath(__file__))
    icons_dir = os.path.normpath(os.path.join(scripts_dir, "..", "icons"))
    candidate = os.path.join(icons_dir, icon_name)
    if os.path.isfile(candidate):
        return candidate.replace("\\", "/")
    return icon_name


def _find_stage_and_sky(stage_proxy=None, prim_path="/CyclesPhysicalSky", create_stage=True):
    import mayaUsd.ufe
    proxies = cmds.ls(type="mayaUsdProxyShape", long=True) or []
    if stage_proxy:
        matched = cmds.ls(stage_proxy, long=True) or []
        stage_proxy = matched[0] if matched else stage_proxy
    elif proxies:
        stage_proxy = proxies[0]
    elif create_stage:
        xform = cmds.createNode("transform", name="cyclesSkyStage")
        stage_proxy = cmds.ls(
            cmds.createNode("mayaUsdProxyShape", name="cyclesSkyStageShape", parent=xform),
            long=True,
        )[0]
    else:
        return None, None
    stage = mayaUsd.ufe.getStage(stage_proxy)
    return stage_proxy, stage


def find_existing_physical_sky(stage_proxy=None, prim_path=None):
    """Search active USD stages for an existing Cycles Physical Sky DomeLight.

    Returns (stage_proxy, stage, prim_path) or (None, None, None) if none exists.
    Never modifies or overwrites any USD prim.
    """
    import mayaUsd.ufe
    from pxr import UsdLux

    proxies = []
    if stage_proxy:
        matched = cmds.ls(stage_proxy, long=True) or []
        proxies.extend(matched if matched else [stage_proxy])
    for p in cmds.ls(type="mayaUsdProxyShape", long=True) or []:
        if p not in proxies:
            proxies.append(p)

    # First pass: exact prim_path match or explicit cycles:sky? URI DomeLight
    for proxy in proxies:
        try:
            stage = mayaUsd.ufe.getStage(proxy)
        except Exception:
            stage = None
        if not stage:
            continue

        if prim_path:
            prim = stage.GetPrimAtPath(prim_path)
            if prim and prim.IsValid() and prim.IsA(UsdLux.DomeLight):
                return proxy, stage, str(prim.GetPath())

        for prim in stage.Traverse():
            if not prim.IsA(UsdLux.DomeLight):
                continue
            dome = UsdLux.DomeLight(prim)
            tf = dome.GetTextureFileAttr().Get()
            uri = (tf.path or tf.resolvedPath) if tf else ""
            if uri.startswith("cycles:sky?"):
                return proxy, stage, str(prim.GetPath())

    # Second pass: DomeLight named CyclesPhysicalSky even if texture URI was cleared
    for proxy in proxies:
        try:
            stage = mayaUsd.ufe.getStage(proxy)
        except Exception:
            stage = None
        if not stage:
            continue
        for prim in stage.Traverse():
            if prim.IsA(UsdLux.DomeLight) and prim.GetName() == "CyclesPhysicalSky":
                return proxy, stage, str(prim.GetPath())

    return None, None, None


def read_physical_sky_state(stage_proxy=None, prim_path=None):
    """Read existing Physical Sky parameters without modifying the stage.

    Returns (stage_proxy, stage, prim_path, params_dict, intensity, exposure).
    If no sky exists yet, stage/prim_path will be None and defaults are returned.
    """
    from pxr import UsdLux

    cur = _parse_sky_uri("")
    cur_intensity = 0.25
    cur_exposure = -2.0

    found_proxy, found_stage, found_path = find_existing_physical_sky(
        stage_proxy=stage_proxy, prim_path=prim_path
    )
    if found_stage and found_path:
        prim = found_stage.GetPrimAtPath(found_path)
        if prim and prim.IsValid():
            dome = UsdLux.DomeLight(prim)
            tf = dome.GetTextureFileAttr().Get()
            if tf:
                uri = tf.path or tf.resolvedPath or ""
                if uri:
                    cur = _parse_sky_uri(uri)
            iv = dome.GetIntensityAttr().Get()
            if iv is not None:
                cur_intensity = float(iv)
            ev = dome.GetExposureAttr().Get()
            if ev is not None:
                cur_exposure = float(ev)
    return found_proxy, found_stage, found_path, cur, cur_intensity, cur_exposure


def ensure_physical_sky(stage_proxy=None, prim_path="/CyclesPhysicalSky"):
    """Find an existing Cycles Physical Sky or create one with defaults ONLY if none exists.

    Returns (stage_proxy, stage, prim_path). Never resets an existing sky.
    """
    found_proxy, found_stage, found_path = find_existing_physical_sky(
        stage_proxy=stage_proxy, prim_path=prim_path
    )
    if found_stage and found_path:
        return found_proxy, found_stage, found_path

    proxy, stage = _find_stage_and_sky(stage_proxy=stage_proxy, prim_path=prim_path, create_stage=True)
    create_physical_sky(stage_proxy=proxy, prim_path=prim_path)
    return proxy, stage, prim_path


def _unique_prim_path(stage, base_path):
    if not stage.GetPrimAtPath(base_path).IsValid():
        return base_path
    idx = 1
    while stage.GetPrimAtPath(f"{base_path}{idx}").IsValid():
        idx += 1
    return f"{base_path}{idx}"


def _active_model_panel():
    panel = cmds.getPanel(withFocus=True)
    if panel and cmds.getPanel(typeOf=panel) == "modelPanel":
        return panel
    panels = cmds.getPanel(type="modelPanel") or []
    for p in panels:
        if cmds.modelEditor(p, q=True, activeView=True):
            return p
    return panels[0] if panels else None


def activate_cycles_viewport(panel=None):
    """Switch the active (or specified) viewport to Hydra Cycles."""
    panel = panel or _active_model_panel()
    if not panel:
        cmds.warning("[hdCycles] No modelPanel found.")
        return False
    if not cmds.pluginInfo("mayaHydra", q=True, loaded=True):
        try:
            cmds.loadPlugin("mayaHydra")
        except Exception as exc:
            cmds.warning(f"[hdCycles] Could not load mayaHydra plugin: {exc}")
            return False
    cmds.modelEditor(panel, e=True, rendererOverrideName=HYDRA_OVERRIDE_NAME)
    cmds.refresh(f=True)
    return True


def activate_viewport2(panel=None):
    """Switch the active (or specified) viewport back to Viewport 2.0."""
    panel = panel or _active_model_panel()
    if not panel:
        return False
    cmds.modelEditor(panel, e=True, rendererOverrideName="")
    cmds.refresh(f=True)
    return True


def toggle_cycles_viewport(panel=None):
    """Toggle active viewport between Hydra Cycles and Viewport 2.0."""
    panel = panel or _active_model_panel()
    if not panel:
        return False
    cur = cmds.modelEditor(panel, q=True, rendererOverrideName=True)
    if cur == HYDRA_OVERRIDE_NAME:
        return activate_viewport2(panel)
    return activate_cycles_viewport(panel)


def create_physical_sky(stage_proxy=None, prim_path="/CyclesPhysicalSky",
                        sun_elevation=25.0, sun_rotation=45.0,
                        sun_intensity=1.0, sun_size=0.545, sun_disc=True,
                        altitude=100.0, air_density=1.0, aerosol_density=1.0,
                        ozone_density=1.0, sky_type="multiple_scattering",
                        exposure=-2.0, intensity=0.25):
    """Create or update a UsdLuxDomeLight for Cycles' Physical Sky & Sun."""
    from pxr import UsdLux, Sdf

    stage_proxy, stage = _find_stage_and_sky(stage_proxy, prim_path, create_stage=True)
    if stage is None:
        raise RuntimeError(f"Could not get USD stage from {stage_proxy}")

    dome = UsdLux.DomeLight.Define(stage, prim_path)
    dome.CreateIntensityAttr().Set(float(intensity))
    dome.CreateExposureAttr().Set(float(exposure))

    uri = _build_sky_uri(
        sky_type=sky_type,
        sun_disc=sun_disc,
        sun_size=sun_size,
        sun_intensity=sun_intensity,
        sun_elevation=sun_elevation,
        sun_rotation=sun_rotation,
        altitude=altitude,
        air_density=air_density,
        aerosol_density=aerosol_density,
        ozone_density=ozone_density,
    )
    dome.CreateTextureFileAttr().Set(Sdf.AssetPath(uri))
    return dome


def update_physical_sky(stage_proxy=None, prim_path="/CyclesPhysicalSky", **kwargs):
    """Update an existing Cycles Physical Sky DomeLight's parameters live."""
    return create_physical_sky(stage_proxy=stage_proxy, prim_path=prim_path, **kwargs)


def create_hdri_dome_light(file_path=None, stage_proxy=None, intensity=1.0, exposure=0.0):
    """Create a UsdLuxDomeLight with an HDRI/EXR environment map."""
    from pxr import UsdLux, Sdf

    if not file_path:
        picked = cmds.fileDialog2(
            fileMode=1,
            caption="Select HDRI / EXR Environment Map",
            fileFilter="HDR Images (*.exr *.hdr *.tx *.png *.jpg);;All Files (*.*)",
        )
        if not picked:
            return None
        file_path = picked[0]

    stage_proxy, stage = _find_stage_and_sky(stage_proxy, create_stage=True)
    prim_path = _unique_prim_path(stage, "/CyclesHDRIDome")
    dome = UsdLux.DomeLight.Define(stage, prim_path)
    dome.CreateIntensityAttr().Set(float(intensity))
    dome.CreateExposureAttr().Set(float(exposure))
    dome.CreateTextureFileAttr().Set(Sdf.AssetPath(file_path))
    print(f"[hdCycles] Created HDRI DomeLight at {prim_path}: {file_path}")
    return dome


def create_rect_light(stage_proxy=None, width=2.0, height=2.0, intensity=10.0, exposure=0.0):
    """Create a USD RectLight (Area Light) positioned above the origin."""
    from pxr import UsdLux, UsdGeom, Gf

    stage_proxy, stage = _find_stage_and_sky(stage_proxy, create_stage=True)
    prim_path = _unique_prim_path(stage, "/CyclesAreaLight")
    light = UsdLux.RectLight.Define(stage, prim_path)
    light.CreateWidthAttr().Set(float(width))
    light.CreateHeightAttr().Set(float(height))
    light.CreateIntensityAttr().Set(float(intensity))
    light.CreateExposureAttr().Set(float(exposure))
    xf = UsdGeom.Xformable(light.GetPrim())
    xf.AddTranslateOp().Set(Gf.Vec3d(0.0, 5.0, 5.0))
    xf.AddRotateXYZOp().Set(Gf.Vec3f(-45.0, 0.0, 0.0))
    print(f"[hdCycles] Created RectLight at {prim_path}")
    return light


def create_sphere_light(stage_proxy=None, radius=0.5, intensity=50.0, exposure=0.0):
    """Create a USD SphereLight positioned above the origin."""
    from pxr import UsdLux, UsdGeom, Gf

    stage_proxy, stage = _find_stage_and_sky(stage_proxy, create_stage=True)
    prim_path = _unique_prim_path(stage, "/CyclesSphereLight")
    light = UsdLux.SphereLight.Define(stage, prim_path)
    light.CreateRadiusAttr().Set(float(radius))
    light.CreateIntensityAttr().Set(float(intensity))
    light.CreateExposureAttr().Set(float(exposure))
    xf = UsdGeom.Xformable(light.GetPrim())
    xf.AddTranslateOp().Set(Gf.Vec3d(3.0, 4.0, 3.0))
    print(f"[hdCycles] Created SphereLight at {prim_path}")
    return light


def create_distant_light(stage_proxy=None, angle=0.53, intensity=3.0, exposure=0.0):
    """Create a USD DistantLight (Sun) angled downward."""
    from pxr import UsdLux, UsdGeom, Gf

    stage_proxy, stage = _find_stage_and_sky(stage_proxy, create_stage=True)
    prim_path = _unique_prim_path(stage, "/CyclesSunLight")
    light = UsdLux.DistantLight.Define(stage, prim_path)
    light.CreateAngleAttr().Set(float(angle))
    light.CreateIntensityAttr().Set(float(intensity))
    light.CreateExposureAttr().Set(float(exposure))
    xf = UsdGeom.Xformable(light.GetPrim())
    xf.AddRotateXYZOp().Set(Gf.Vec3f(-45.0, 35.0, 0.0))
    print(f"[hdCycles] Created DistantLight at {prim_path}")
    return light


def set_device(device="OPTIX", refresh_viewport=True):
    """Switch Cycles compute device ('OPTIX', 'OPTIX+CPU', 'CUDA', 'CUDA+CPU', or 'CPU')."""
    device = device.strip().upper().replace(" ", "")
    os.environ["CYCLES_DEVICE"] = device
    print(f"[hdCycles] Set CYCLES_DEVICE = {device}")
    try:
        cmds.inViewMessage(amg=f"Cycles Device: <hl>{device}</hl>", pos="topCenter", fade=True)
    except Exception:
        pass
    if refresh_viewport:
        for panel in cmds.getPanel(type="modelPanel") or []:
            override = cmds.modelEditor(panel, q=True, rendererOverrideName=True)
            if override == HYDRA_OVERRIDE_NAME:
                cmds.modelEditor(panel, e=True, rendererOverrideName="")
                cmds.refresh(f=True)
                cmds.modelEditor(panel, e=True, rendererOverrideName=override)
                cmds.refresh(f=True)


# --- Render Settings helpers (backed by mayaHydra defaultRenderGlobals) ---

def ensure_render_globals():
    """Ensure mayaHydra has created Cycles render setting attributes on defaultRenderGlobals."""
    if not cmds.pluginInfo("mayaHydra", q=True, loaded=True):
        try:
            cmds.loadPlugin("mayaHydra")
        except Exception:
            return False
    try:
        mel.eval(f'mayaHydra -createRenderGlobals -r "{HYDRA_RENDERER_ID}" -userDefaults;')
        return True
    except Exception as exc:
        cmds.warning(f"[hdCycles] Could not initialize Hydra render globals: {exc}")
        return False


def find_render_setting_attr(setting_key):
    """Find the Maya attribute name on defaultRenderGlobals for a Cycles Hydra setting key.

    Example keys: 'cycles:samples', 'cycles:time_limit', 'cycles:integrator:use_denoise'.
    """
    ud_attrs = cmds.listAttr("defaultRenderGlobals", userDefined=True) or []
    if not ud_attrs:
        ensure_render_globals()
        ud_attrs = cmds.listAttr("defaultRenderGlobals", userDefined=True) or []

    # Exact / escaped matches (mayaHydra escapes ':' as '_mtohc_' or '_')
    escaped_mtohc = setting_key.replace(":", "_mtohc_")
    escaped_under = setting_key.replace(":", "_")
    leaf = setting_key.split(":")[-1]

    candidates = [
        setting_key,
        escaped_mtohc,
        f"{HYDRA_RENDERER_ID}_{escaped_mtohc}",
        f"{HYDRA_RENDERER_ID}_{escaped_under}",
        escaped_under,
    ]
    for cand in candidates:
        if cand in ud_attrs:
            return cand

    # Substring match preferring attrs containing both cycles/integrator and the leaf name
    parts = [p for p in setting_key.split(":") if p]
    for attr in ud_attrs:
        if attr.endswith(leaf) and all(p in attr for p in parts):
            return attr
    for attr in ud_attrs:
        if attr.endswith("_" + leaf) or attr == leaf:
            return attr
    return None


def get_render_setting(setting_key, default=None):
    """Read a Cycles render setting from defaultRenderGlobals."""
    attr = find_render_setting_attr(setting_key)
    if not attr:
        return default
    try:
        plug = f"defaultRenderGlobals.{attr}"
        atype = cmds.getAttr(plug, type=True)
        if atype == "enum":
            return cmds.getAttr(plug, asString=True)
        return cmds.getAttr(plug)
    except Exception:
        return default


def set_render_setting(setting_key, value, refresh=True):
    """Set a Cycles render setting on defaultRenderGlobals and push it live to HdCycles."""
    attr = find_render_setting_attr(setting_key)
    if not attr:
        ensure_render_globals()
        attr = find_render_setting_attr(setting_key)
    if not attr:
        cmds.warning(f"[hdCycles] Render setting attribute not found for '{setting_key}'. "
                     f"Activate Hydra Cycles in a viewport once and try again.")
        return False

    plug = f"defaultRenderGlobals.{attr}"
    atype = cmds.getAttr(plug, type=True)
    try:
        if atype == "string":
            cmds.setAttr(plug, str(value), type="string")
        elif atype == "bool":
            cmds.setAttr(plug, bool(value))
        elif atype in ("long", "short", "byte"):
            cmds.setAttr(plug, int(value))
        elif atype == "enum":
            if isinstance(value, str):
                fields = cmds.attributeQuery(attr, node="defaultRenderGlobals", listEnum=True) or []
                names = fields[0].split(":") if fields else []
                idx = names.index(value) if value in names else 0
                cmds.setAttr(plug, idx)
            else:
                cmds.setAttr(plug, int(value))
        else:
            cmds.setAttr(plug, float(value))
    except Exception as exc:
        cmds.warning(f"[hdCycles] Failed setting {plug} = {value!r}: {exc}")
        return False

    try:
        mel.eval(f'mayaHydra -r "{HYDRA_RENDERER_ID}" -updateRenderGlobals "{attr}";')
    except Exception:
        pass
    if refresh:
        cmds.refresh(f=True)
    return True


def toggle_denoiser():
    """Toggle Cycles denoiser on/off live."""
    ensure_render_globals()
    cur = bool(get_render_setting("cycles:integrator:use_denoise", False))
    new_val = not cur
    if set_render_setting("cycles:integrator:use_denoise", new_val):
        state = "ON" if new_val else "OFF"
        cmds.inViewMessage(amg=f"Cycles Denoiser: <hl>{state}</hl>", pos="topCenter", fade=True)
    return new_val


def get_display_pass():
    """Return the active Cycles viewport display pass token (e.g. 'combined', 'normal')."""
    val = get_render_setting("cycles:display_pass", "combined")
    return str(val).lower() if val else "combined"


def set_display_pass(pass_name="combined"):
    """Switch the live Cycles viewport display pass / AOV."""
    ensure_render_globals()
    pass_key = str(pass_name).strip().lower() or "combined"
    if set_render_setting("cycles:display_pass", pass_key):
        label = _DISPLAY_PASS_LABELS.get(pass_key, pass_key)
        cmds.inViewMessage(amg=f"Cycles AOV: <hl>{label}</hl>", pos="topCenter", fade=True)
        return True
    return False


def is_paused():
    """Return whether Cycles viewport rendering is currently paused."""
    stats = read_render_stats()
    if stats and stats.get("active"):
        return bool(stats.get("paused", False))
    return bool(get_render_setting("cycles:paused", False))


def set_paused(paused):
    """Pause or resume Cycles interactive rendering without resetting samples."""
    ensure_render_globals()
    paused = bool(paused)
    if set_render_setting("cycles:paused", paused, refresh=True):
        state = "Paused" if paused else "Resumed"
        cmds.inViewMessage(amg=f"Cycles Render: <hl>{state}</hl>", pos="topCenter", fade=True)
        return True
    return False


def toggle_pause():
    """Toggle pause/resume on the active Cycles viewport render."""
    new_state = not is_paused()
    set_paused(new_state)
    return new_state


def save_snapshot(file_path=None):
    """Save the current Cycles viewport render buffer directly to EXR, PNG, JPG, TIF, or HDR.

    .exr / .hdr files are written as full 32-bit float linear RGBA; .png / .jpg / .tif
    files are converted linear -> sRGB 8-bit. Does not reset the ongoing render.
    """
    ensure_render_globals()

    if not file_path:
        picked = cmds.fileDialog2(
            fileMode=0,
            caption="Save Cycles Render Snapshot",
            fileFilter=(
                "OpenEXR 32-bit Linear (*.exr);;"
                "PNG 8-bit sRGB (*.png);;"
                "JPEG 8-bit sRGB (*.jpg);;"
                "TIFF 8-bit sRGB (*.tif);;"
                "Radiance HDR (*.hdr)"
            ),
            okCaption="Save Snapshot",
        )
        if not picked:
            return None
        file_path = picked[0]

    file_path = os.path.normpath(file_path)
    if not os.path.splitext(file_path)[1]:
        file_path += ".exr"

    # Trigger snapshot write in hdCycles (without resetting samples)
    ok = set_render_setting("cycles:snapshot_path", file_path, refresh=False)
    # Clear attribute afterwards so saving again to the same path always re-triggers
    set_render_setting("cycles:snapshot_path", "", refresh=False)

    if ok and os.path.isfile(file_path) and os.path.getsize(file_path) > 0:
        size_mb = os.path.getsize(file_path) / (1024.0 * 1024.0)
        base = os.path.basename(file_path)
        cmds.inViewMessage(
            amg=f"Saved Cycles Snapshot: <hl>{base}</hl> ({size_mb:.2f} MB)",
            pos="topCenter",
            fade=True,
        )
        print(f"[hdCycles] Saved snapshot: {file_path} ({size_mb:.2f} MB)")
        return file_path

    cmds.warning(
        "[hdCycles] Snapshot did not write. Make sure '(Technology Preview) Hydra Cycles' "
        "is active in a viewport and has rendered at least 1 sample."
    )
    return None


def export_viewport_aovs(file_path=None, mode=None):
    """Export all enabled AOVs from the active Cycles viewport (Multi-Layer EXR or Separate Files)."""
    import cycles_maya_render as render_mod

    ensure_render_globals()
    enabled = render_mod.get_enabled_aovs()
    aov_mode = mode or render_mod.get_aov_mode()
    set_render_setting("cycles:enabled_aovs", ",".join(enabled), refresh=False)

    if not file_path:
        picked = cmds.fileDialog2(
            fileMode=0,
            caption=f"Export Cycles AOVs ({len(enabled)} passes, {aov_mode})",
            fileFilter=(
                "OpenEXR 32-bit Linear (*.exr);;"
                "PNG 8-bit sRGB (*.png);;"
                "TIFF 8-bit sRGB (*.tif);;"
                "JPEG 8-bit sRGB (*.jpg)"
            ),
            okCaption="Export AOVs",
        )
        if not picked:
            return None
        file_path = picked[0]

    file_path = os.path.normpath(file_path)
    if not os.path.splitext(file_path)[1]:
        file_path += ".exr"

    spec = f"{file_path}|{aov_mode}"
    ok = set_render_setting("cycles:export_aovs", spec, refresh=False)
    set_render_setting("cycles:export_aovs", "", refresh=False)

    if ok and os.path.isfile(file_path) and os.path.getsize(file_path) > 0:
        size_mb = os.path.getsize(file_path) / (1024.0 * 1024.0)
        base = os.path.basename(file_path)
        cmds.inViewMessage(
            amg=f"Exported {len(enabled)} Cycles AOVs ({aov_mode}): <hl>{base}</hl> ({size_mb:.2f} MB)",
            pos="topCenter",
            fade=True,
        )
        print(f"[hdCycles] Exported AOVs ({aov_mode}, {enabled}): {file_path} ({size_mb:.2f} MB)")
        return file_path

    cmds.warning(
        "[hdCycles] AOV export did not write. Activate Hydra Cycles in a viewport, "
        "let at least 1 sample render, and try again."
    )
    return None


# --- HDRI DomeLight discovery & World Light switching ---

def find_hdri_dome_light():
    """Find an existing non-sky UsdLuxDomeLight across all active USD stages.

    Returns (stage_proxy, stage, prim_path) or (None, None, None).
    """
    import mayaUsd.ufe
    from pxr import UsdLux

    for proxy in cmds.ls(type="mayaUsdProxyShape", long=True) or []:
        try:
            stage = mayaUsd.ufe.getStage(proxy)
        except Exception:
            stage = None
        if not stage:
            continue
        for prim in stage.Traverse():
            if not prim.IsA(UsdLux.DomeLight):
                continue
            dome = UsdLux.DomeLight(prim)
            tf = dome.GetTextureFileAttr().Get()
            uri = (tf.path or tf.resolvedPath) if tf else ""
            if uri.startswith("cycles:sky?") or prim.GetName() == "CyclesPhysicalSky":
                continue
            return proxy, stage, str(prim.GetPath())
    return None, None, None


def read_hdri_dome_state():
    """Read current HDRI DomeLight attributes without modifying the stage."""
    from pxr import UsdLux, UsdGeom, Gf

    proxy, stage, prim_path = find_hdri_dome_light()
    state = {
        "stage_proxy": proxy,
        "prim_path": prim_path,
        "file_path": "",
        "intensity": 1.0,
        "exposure": 0.0,
        "rotation_y": 0.0,
        "color": (1.0, 1.0, 1.0),
        "visible": True,
    }
    if not stage or not prim_path:
        return state

    prim = stage.GetPrimAtPath(prim_path)
    if not prim or not prim.IsValid():
        return state

    dome = UsdLux.DomeLight(prim)
    tf = dome.GetTextureFileAttr().Get()
    if tf:
        state["file_path"] = tf.path or tf.resolvedPath or ""
    iv = dome.GetIntensityAttr().Get()
    if iv is not None:
        state["intensity"] = float(iv)
    ev = dome.GetExposureAttr().Get()
    if ev is not None:
        state["exposure"] = float(ev)
    cv = dome.GetColorAttr().Get()
    if cv is not None:
        state["color"] = (float(cv[0]), float(cv[1]), float(cv[2]))

    img = UsdGeom.Imageable(prim)
    vis = img.GetVisibilityAttr().Get()
    state["visible"] = (vis != UsdGeom.Tokens.invisible)

    xf = UsdGeom.Xformable(prim)
    for op in xf.GetOrderedXformOps():
        if op.GetOpType() == UsdGeom.XformOp.TypeRotateY:
            val = op.Get()
            if val is not None:
                state["rotation_y"] = float(val)
        elif op.GetOpType() == UsdGeom.XformOp.TypeRotateXYZ:
            val = op.Get()
            if val is not None:
                state["rotation_y"] = float(val[1])
    return state


def update_hdri_dome(file_path=None, intensity=None, exposure=None, rotation_y=None, color=None, visible=None):
    """Create or update an HDRI UsdLuxDomeLight live without resetting untouched fields."""
    from pxr import UsdLux, UsdGeom, Sdf, Gf

    proxy, stage, prim_path = find_hdri_dome_light()
    if not stage or not prim_path:
        proxy, stage = _find_stage_and_sky(create_stage=True)
        prim_path = _unique_prim_path(stage, "/CyclesHDRIDome")
        dome = UsdLux.DomeLight.Define(stage, prim_path)
    else:
        dome = UsdLux.DomeLight(stage.GetPrimAtPath(prim_path))

    prim = dome.GetPrim()
    if file_path is not None:
        dome.CreateTextureFileAttr().Set(Sdf.AssetPath(str(file_path)))
    if intensity is not None:
        dome.CreateIntensityAttr().Set(float(intensity))
    if exposure is not None:
        dome.CreateExposureAttr().Set(float(exposure))
    if color is not None:
        dome.CreateColorAttr().Set(Gf.Vec3f(float(color[0]), float(color[1]), float(color[2])))
    if visible is not None:
        img = UsdGeom.Imageable(prim)
        img.CreateVisibilityAttr().Set(UsdGeom.Tokens.inherited if visible else UsdGeom.Tokens.invisible)
    if rotation_y is not None:
        xf = UsdGeom.Xformable(prim)
        rot_op = None
        for op in xf.GetOrderedXformOps():
            if op.GetOpType() == UsdGeom.XformOp.TypeRotateY:
                rot_op = op
                break
        if rot_op is None:
            rot_op = xf.AddRotateYOp()
        rot_op.Set(float(rotation_y))

    return proxy, stage, prim_path


def switch_world_light(mode="hdri"):
    """Toggle visibility between Physical Sky and HDRI DomeLight so Cycles renders the chosen world."""
    from pxr import UsdGeom

    use_hdri = (str(mode).lower() == "hdri")
    _, sky_stage, sky_path = find_existing_physical_sky()
    _, hdri_stage, hdri_path = find_hdri_dome_light()

    if sky_stage and sky_path:
        sky_prim = sky_stage.GetPrimAtPath(sky_path)
        if sky_prim and sky_prim.IsValid():
            UsdGeom.Imageable(sky_prim).CreateVisibilityAttr().Set(
                UsdGeom.Tokens.invisible if use_hdri else UsdGeom.Tokens.inherited
            )
    if hdri_stage and hdri_path:
        hdri_prim = hdri_stage.GetPrimAtPath(hdri_path)
        if hdri_prim and hdri_prim.IsValid():
            UsdGeom.Imageable(hdri_prim).CreateVisibilityAttr().Set(
                UsdGeom.Tokens.inherited if use_hdri else UsdGeom.Tokens.invisible
            )

    label = "HDRI Dome Light" if use_hdri else "Physical Sky"
    cmds.inViewMessage(amg=f"Cycles World Light: <hl>{label}</hl>", pos="topCenter", fade=True)
    return True


def get_stats_file_path():
    """Return path to the live stats JSON written by hdCycles."""
    return os.path.join(tempfile.gettempdir(), "hdcycles_stats.json")


def read_render_stats():
    """Read live render statistics written by hdCycles (%TEMP%/hdcycles_stats.json)."""
    path = get_stats_file_path()
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def open_native_hydra_options():
    """Open Maya's built-in Hydra Cycles option box (or defaultRenderGlobals in Attribute Editor)."""
    ensure_render_globals()
    candidates = [
        f"{HYDRA_OVERRIDE_NAME}OptionBox",
        f"{HYDRA_OVERRIDE_NAME}OptionsWindow",
    ]
    for proc in candidates:
        try:
            kind = mel.eval(f'whatIs "{proc}";')
            if kind and kind != "Unknown":
                mel.eval(f"{proc}();")
                return True
        except Exception:
            pass
    # Fallback: open defaultRenderGlobals in Attribute Editor where mayaHydra stores Cycles attrs
    try:
        mel.eval('showEditor "defaultRenderGlobals";')
        return True
    except Exception as exc:
        cmds.warning(f"[hdCycles] Could not open native Hydra options: {exc}")
        return False


# --- Convenience UI entry points (delegated to cycles_maya_ui) ---

def show_sky_ui(prim_path="/CyclesPhysicalSky"):
    import cycles_maya_ui
    return cycles_maya_ui.show_sky_ui(prim_path=prim_path)


def show_render_settings_ui():
    import cycles_maya_ui
    return cycles_maya_ui.show_render_settings_ui()


def show_monitor_ui():
    import cycles_maya_ui
    return cycles_maya_ui.show_monitor_ui()


def install_menu():
    import cycles_maya_ui
    return cycles_maya_ui.install_menu()


def install_shelf(rebuild=False):
    import cycles_maya_ui
    return cycles_maya_ui.install_shelf(rebuild=rebuild)


def install_ui(rebuild_shelf=False):
    import cycles_maya_ui
    return cycles_maya_ui.install_ui(rebuild_shelf=rebuild_shelf)
