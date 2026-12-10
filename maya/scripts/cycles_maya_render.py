"""Production offscreen rendering engine for Cycles USD in Maya 2027.

Reads Camera, Resolution, Output Path/Prefix, Format, Frame Padding, Frame Range,
and Enabled AOVs directly from Maya's native Render Settings (defaultRenderGlobals &
defaultResolution), composes active USD stages + live edits + optional native Maya
geometry, runs an isolated mayapy/hdCycles worker with live progress & cancel support,
and loads single-frame renders into Maya's RenderView.
"""

import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time

import maya.cmds as cmds
import maya.mel as mel

import cycles_maya_tools as tools

try:
    from PySide6 import QtCore, QtWidgets
    import shiboken6 as shiboken
except ImportError:
    from PySide2 import QtCore, QtWidgets
    import shiboken2 as shiboken


# Image format options for Cycles USD production rendering
OUTPUT_FORMATS = [
    ("OpenEXR (32-bit Linear)", "exr"),
    ("PNG (8-bit sRGB)", "png"),
    ("JPEG (8-bit sRGB)", "jpg"),
    ("TIFF (8-bit sRGB)", "tif"),
    ("Radiance HDR (32-bit Linear)", "hdr"),
]

AOV_MODES = [
    ("Multi-Layer OpenEXR (Single File)", "multilayer"),
    ("Separate File per AOV", "separate"),
]

AOV_PRESETS = {
    "Beauty Only": ["combined"],
    "Lookdev Basic": [
        "combined",
        "diffuse_color",
        "diffuse_direct",
        "diffuse_indirect",
        "glossy_direct",
        "glossy_indirect",
        "ao",
        "normal",
        "depth",
    ],
    "Comp Full": [
        "combined",
        "diffuse_color",
        "diffuse_direct",
        "diffuse_indirect",
        "glossy_color",
        "glossy_direct",
        "glossy_indirect",
        "transmission_color",
        "transmission_direct",
        "transmission_indirect",
        "emission",
        "background",
        "ao",
        "normal",
        "depth",
        "mist",
        "position",
        "uv",
        "denoising_albedo",
        "denoising_normal",
    ],
}

# Maya defaultRenderGlobals.imageFormat numeric ID -> extension fallback
_MAYA_FMT_TO_EXT = {
    3: "tif",
    4: "tif",
    8: "jpg",
    32: "png",
    40: "exr",
    51: "exr",
}

# Cycles integrator settings mirrored to offscreen worker
_OFFSCREEN_SETTING_KEYS = [
    "cycles:samples",
    "cycles:time_limit",
    "cycles:integrator:use_adaptive_sampling",
    "cycles:integrator:adaptive_threshold",
    "cycles:integrator:adaptive_min_samples",
    "cycles:integrator:use_light_tree",
    "cycles:integrator:seed",
    "cycles:integrator:use_denoise",
    "cycles:integrator:denoiser_type",
    "cycles:integrator:denoise_use_gpu",
    "cycles:integrator:denoise_start_sample",
    "cycles:integrator:denoiser_prefilter",
    "cycles:integrator:denoiser_quality",
    "cycles:integrator:max_bounce",
    "cycles:integrator:max_diffuse_bounce",
    "cycles:integrator:max_glossy_bounce",
    "cycles:integrator:max_transmission_bounce",
    "cycles:integrator:max_volume_bounce",
    "cycles:integrator:transparent_max_bounce",
    "cycles:integrator:sample_clamp_direct",
    "cycles:integrator:sample_clamp_indirect",
    "cycles:integrator:filter_glossy",
    "cycles:integrator:caustics_reflective",
    "cycles:integrator:caustics_refractive",
    "cycles:integrator:volume_step_rate",
    "cycles:integrator:volume_max_steps",
    "cycles:integrator:volume_ray_marching",
    "cycles:integrator:use_guiding",
    "cycles:integrator:use_surface_guiding",
    "cycles:integrator:use_volume_guiding",
    "cycles:integrator:guiding_training_samples",
    "cycles:integrator:ao_bounces",
    "cycles:integrator:ao_factor",
    "cycles:integrator:ao_distance",
]


# ---------------------------------------------------------------------------
# Persistent AOV & Output Format Storage on defaultRenderGlobals
# ---------------------------------------------------------------------------

def _ensure_cycles_usd_attrs():
    if not cmds.objExists("defaultRenderGlobals"):
        return
    if not cmds.attributeQuery("cyclesUsdEnabledAovs", node="defaultRenderGlobals", exists=True):
        cmds.addAttr("defaultRenderGlobals", longName="cyclesUsdEnabledAovs", dataType="string")
        cmds.setAttr("defaultRenderGlobals.cyclesUsdEnabledAovs", "combined", type="string")
    if not cmds.attributeQuery("cyclesUsdAovMode", node="defaultRenderGlobals", exists=True):
        cmds.addAttr("defaultRenderGlobals", longName="cyclesUsdAovMode", dataType="string")
        cmds.setAttr("defaultRenderGlobals.cyclesUsdAovMode", "multilayer", type="string")
    if not cmds.attributeQuery("cyclesUsdOutputFormat", node="defaultRenderGlobals", exists=True):
        cmds.addAttr("defaultRenderGlobals", longName="cyclesUsdOutputFormat", dataType="string")
        cmds.setAttr("defaultRenderGlobals.cyclesUsdOutputFormat", "exr", type="string")


def get_enabled_aovs():
    """Return list of enabled AOV keys persisted on defaultRenderGlobals."""
    _ensure_cycles_usd_attrs()
    raw = cmds.getAttr("defaultRenderGlobals.cyclesUsdEnabledAovs") or "combined"
    valid = {k for _, k in tools.DISPLAY_PASSES}
    aovs = []
    for tok in str(raw).replace(";", ",").split(","):
        t = tok.strip().lower()
        if t in valid and t not in aovs:
            aovs.append(t)
    if "combined" not in aovs:
        aovs.insert(0, "combined")
    return aovs


def set_enabled_aovs(aov_list):
    """Persist enabled AOVs on defaultRenderGlobals and push to live viewport delegate."""
    _ensure_cycles_usd_attrs()
    valid = {k for _, k in tools.DISPLAY_PASSES}
    cleaned = []
    for tok in aov_list:
        t = str(tok).strip().lower()
        if t in valid and t not in cleaned:
            cleaned.append(t)
    if "combined" not in cleaned:
        cleaned.insert(0, "combined")
    csv = ",".join(cleaned)
    cmds.setAttr("defaultRenderGlobals.cyclesUsdEnabledAovs", csv, type="string")
    try:
        tools.set_render_setting("cycles:enabled_aovs", csv, refresh=False)
    except Exception:
        pass
    return cleaned


def get_aov_mode():
    """Return 'multilayer' or 'separate'."""
    _ensure_cycles_usd_attrs()
    mode = str(cmds.getAttr("defaultRenderGlobals.cyclesUsdAovMode") or "multilayer").lower()
    return mode if mode in ("multilayer", "separate") else "multilayer"


def set_aov_mode(mode):
    _ensure_cycles_usd_attrs()
    m = "separate" if str(mode).lower() == "separate" else "multilayer"
    cmds.setAttr("defaultRenderGlobals.cyclesUsdAovMode", m, type="string")
    return m


def get_output_format():
    """Return preferred output format extension ('exr', 'png', 'jpg', 'tif', 'hdr')."""
    _ensure_cycles_usd_attrs()
    fmt = str(cmds.getAttr("defaultRenderGlobals.cyclesUsdOutputFormat") or "").strip().lower()
    if fmt in ("exr", "png", "jpg", "tif", "hdr"):
        return fmt
    try:
        maya_fmt = int(cmds.getAttr("defaultRenderGlobals.imageFormat"))
        return _MAYA_FMT_TO_EXT.get(maya_fmt, "exr")
    except Exception:
        return "exr"


def set_output_format(ext):
    _ensure_cycles_usd_attrs()
    e = str(ext).strip().lower().lstrip(".")
    if e not in ("exr", "png", "jpg", "tif", "hdr"):
        e = "exr"
    cmds.setAttr("defaultRenderGlobals.cyclesUsdOutputFormat", e, type="string")
    return e


# ---------------------------------------------------------------------------
# Reading Maya Render Settings (Camera, Resolution, Output Path, Frames)
# ---------------------------------------------------------------------------

def get_render_resolution():
    """Read (width, height) from Maya's defaultResolution."""
    try:
        w = max(16, int(cmds.getAttr("defaultResolution.width")))
        h = max(16, int(cmds.getAttr("defaultResolution.height")))
        return w, h
    except Exception:
        return 960, 540


def get_renderable_cameras():
    """Return list of Maya camera shape names marked renderable in Render Settings."""
    cams = []
    for shape in cmds.ls(type="camera", long=True) or []:
        try:
            if cmds.getAttr(f"{shape}.renderable"):
                cams.append(shape)
        except Exception:
            pass
    if cams:
        return cams
    # Fallback to active modelPanel camera, then persp
    panel = tools._active_model_panel()
    if panel:
        try:
            cam = cmds.modelPanel(panel, q=True, camera=True)
            shapes = cmds.listRelatives(cam, shapes=True, fullPath=True, type="camera") or []
            if shapes:
                return [shapes[0]]
            if cmds.nodeType(cam) == "camera":
                return [cmds.ls(cam, long=True)[0]]
        except Exception:
            pass
    for fallback in ("perspShape", "persp"):
        if cmds.objExists(fallback):
            shapes = cmds.listRelatives(fallback, shapes=True, fullPath=True, type="camera") or []
            return [shapes[0] if shapes else cmds.ls(fallback, long=True)[0]]
    return []


def resolve_camera_shape(camera=None):
    """Resolve a camera transform or shape name to a full camera shape path."""
    if camera:
        if cmds.objExists(camera):
            full = cmds.ls(camera, long=True)[0]
            if cmds.nodeType(full) == "camera":
                return full
            shapes = cmds.listRelatives(full, shapes=True, fullPath=True, type="camera") or []
            if shapes:
                return shapes[0]
    cams = get_renderable_cameras()
    if not cams:
        raise RuntimeError("No renderable Maya camera found in the scene.")
    return cams[0]


def get_maya_camera_matrices(cam_shape, width, height):
    """Compute exact (worldToView, projection) 16-float row-major matrices matching Maya's Resolution Gate."""
    from maya.api import OpenMaya as om

    sel = om.MSelectionList()
    sel.add(cam_shape)
    dag = sel.getDagPath(0)
    cam_fn = om.MFnCamera(dag)

    # World-to-View = inverse of camera world inclusive matrix
    cam_world = dag.inclusiveMatrix()
    world_to_view = cam_world.inverse()

    aspect = float(width) / float(max(1, height))
    near_clip = max(1e-4, float(cam_fn.nearClippingPlane))
    far_clip = max(near_clip + 1.0, float(cam_fn.farClippingPlane))

    # Match Maya's exact Film Gate + Film Fit + Overscan frustum
    h_ap = float(cam_fn.horizontalFilmAperture) * 25.4  # inches -> mm
    v_ap = float(cam_fn.verticalFilmAperture) * 25.4
    film_aspect = h_ap / max(1e-6, v_ap)
    fit = cam_fn.filmFit

    if fit == om.MFnCamera.kFillFilmFit:
        use_horizontal = (aspect >= film_aspect)
    elif fit == om.MFnCamera.kHorizontalFilmFit:
        use_horizontal = True
    elif fit == om.MFnCamera.kVerticalFilmFit:
        use_horizontal = False
    else:  # kOverscanFilmFit
        use_horizontal = (aspect < film_aspect)

    h_offset = float(cam_fn.horizontalFilmOffset) * 25.4
    v_offset = float(cam_fn.verticalFilmOffset) * 25.4
    overscan = float(cam_fn.overscan) if hasattr(cam_fn, "overscan") else 1.0
    is_ortho = bool(cmds.getAttr(f"{cam_shape}.orthographic"))

    if is_ortho:
        ortho_w = float(cam_fn.orthoWidth) * overscan
        if use_horizontal:
            half_w = 0.5 * ortho_w
            half_h = half_w / aspect
        else:
            half_h = 0.5 * ortho_w / film_aspect
            half_w = half_h * aspect
        left, right = -half_w, half_w
        bottom, top = -half_h, half_h
        # Row-major OpenGL/USD orthographic projection matrix
        sx = 2.0 / (right - left)
        sy = 2.0 / (top - bottom)
        sz = -2.0 / (far_clip - near_clip)
        tx = -(right + left) / (right - left)
        ty = -(top + bottom) / (top - bottom)
        tz = -(far_clip + near_clip) / (far_clip - near_clip)
        proj_list = [
            sx, 0.0, 0.0, 0.0,
            0.0, sy, 0.0, 0.0,
            0.0, 0.0, sz, 0.0,
            tx, ty, tz, 1.0,
        ]
    else:
        focal = max(1e-4, float(cam_fn.focalLength))
        if use_horizontal:
            half_w_mm = 0.5 * h_ap * overscan
            half_h_mm = half_w_mm / aspect
        else:
            half_h_mm = 0.5 * v_ap * overscan
            half_w_mm = half_h_mm * aspect

        scale_near = near_clip / focal
        left = (-half_w_mm + h_offset) * scale_near
        right = (half_w_mm + h_offset) * scale_near
        bottom = (-half_h_mm + v_offset) * scale_near
        top = (half_h_mm + v_offset) * scale_near

        # Row-major OpenGL/USD perspective projection (GfMatrix4d convention: v_row * M)
        m00 = 2.0 * near_clip / (right - left)
        m11 = 2.0 * near_clip / (top - bottom)
        m20 = (right + left) / (right - left)
        m21 = (top + bottom) / (top - bottom)
        m22 = -(far_clip + near_clip) / (far_clip - near_clip)
        m32 = -(2.0 * far_clip * near_clip) / (far_clip - near_clip)
        proj_list = [
            m00, 0.0, 0.0, 0.0,
            0.0, m11, 0.0, 0.0,
            m20, m21, m22, -1.0,
            0.0, 0.0, m32, 0.0,
        ]

    w2v_list = [float(world_to_view[i]) for i in range(16)]
    return w2v_list, proj_list


def get_output_directory():
    """Return Maya's project images directory."""
    root = cmds.workspace(q=True, rootDirectory=True) or tempfile.gettempdir()
    img_rule = cmds.workspace(fileRuleEntry="images") or "images"
    out_dir = img_rule if os.path.isabs(img_rule) else os.path.join(root, img_rule)
    os.makedirs(out_dir, exist_ok=True)
    return os.path.normpath(out_dir)


def get_file_prefix():
    """Read file name prefix from defaultRenderGlobals, falling back to Maya scene name."""
    prefix = ""
    try:
        prefix = str(cmds.getAttr("defaultRenderGlobals.imageFilePrefix") or "").strip()
    except Exception:
        pass
    if not prefix:
        scene_path = cmds.file(q=True, sceneName=True) or ""
        if scene_path:
            prefix = os.path.splitext(os.path.basename(scene_path))[0]
    if not prefix:
        prefix = "cycles_usd_render"
    # Resolve simple Maya tokens (<Scene>, <Camera>)
    scene_name = os.path.splitext(os.path.basename(cmds.file(q=True, sceneName=True) or "untitled"))[0]
    prefix = prefix.replace("<Scene>", scene_name)
    return prefix


def get_frame_range():
    """Read (start_frame, end_frame, by_frame, padding) from defaultRenderGlobals."""
    try:
        start = float(cmds.getAttr("defaultRenderGlobals.startFrame"))
        end = float(cmds.getAttr("defaultRenderGlobals.endFrame"))
        step = max(0.01, float(cmds.getAttr("defaultRenderGlobals.byFrameStep")))
        pad = max(1, int(cmds.getAttr("defaultRenderGlobals.extensionPadding")))
    except Exception:
        cur = float(cmds.currentTime(q=True))
        return cur, cur, 1.0, 4
    if end < start:
        end = start
    return start, end, step, pad


def build_frame_output_path(output_dir, prefix, frame, padding, ext, camera_name=None, animated=True):
    """Build formatted output image path (e.g. C:/proj/images/shot.0001.exr)."""
    clean_prefix = prefix
    if camera_name:
        short_cam = camera_name.split("|")[-1].replace("Shape", "")
        clean_prefix = clean_prefix.replace("<Camera>", short_cam)
    clean_prefix = clean_prefix.replace("\\", "/").lstrip("/")

    ext = ext.lstrip(".").lower()
    if animated:
        frame_str = f"{int(round(frame)):0{int(padding)}d}"
        rel = f"{clean_prefix}.{frame_str}.{ext}"
    else:
        rel = f"{clean_prefix}.{ext}"

    full = os.path.normpath(os.path.join(output_dir, rel))
    parent = os.path.dirname(full)
    if parent:
        os.makedirs(parent, exist_ok=True)
    return full


# ---------------------------------------------------------------------------
# Live Scene Export / Composition for Offscreen Worker
# ---------------------------------------------------------------------------

def _export_layer_with_absolute_assets(layer, dst_path):
    """Export an Sdf.Layer to dst_path while resolving relative asset paths to absolute paths."""
    from pxr import Sdf, UsdUtils

    base_dir = os.path.dirname(layer.realPath) if layer.realPath else ""

    def _resolve(asset_path):
        if not asset_path:
            return asset_path
        if asset_path.startswith("cycles:") or os.path.isabs(asset_path):
            return asset_path
        if base_dir:
            cand = os.path.normpath(os.path.join(base_dir, asset_path))
            # Support UDIM patterns (<UDIM>) by checking parent directory
            if os.path.exists(cand) or "<UDIM>" in asset_path or os.path.isdir(os.path.dirname(cand)):
                return cand.replace("\\", "/")
        return asset_path

    tmp_layer = Sdf.Layer.CreateAnonymous("cycles_export_tmp.usda")
    tmp_layer.TransferContent(layer)
    if base_dir:
        UsdUtils.ModifyAssetPaths(tmp_layer, _resolve)
    tmp_layer.Export(dst_path)
    return dst_path


def export_scene_for_render(job_dir, frame_range=None):
    """Compose all active Maya USD stages (including live edits) + native Maya geo into job_dir/scene.usda."""
    import mayaUsd.ufe
    from pxr import Sdf, Usd, UsdGeom, Gf

    scene_path = os.path.join(job_dir, "scene.usda")
    stage = Usd.Stage.CreateNew(scene_path)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    UsdGeom.SetStageMetersPerUnit(stage, 0.01)

    sublayers = []
    proxies = cmds.ls(type="mayaUsdProxyShape", long=True) or []
    meters_per_unit = None

    for idx, proxy in enumerate(proxies):
        try:
            # Skip hidden proxy shapes
            if not cmds.getAttr(f"{proxy}.visibility"):
                continue
            p_stage = mayaUsd.ufe.getStage(proxy)
        except Exception:
            p_stage = None
        if not p_stage:
            continue

        if meters_per_unit is None:
            try:
                meters_per_unit = UsdGeom.GetStageMetersPerUnit(p_stage)
            except Exception:
                pass

        # 1. Session layer (strongest - captures unsaved Physical Sky / LookdevX / light edits!)
        sess = p_stage.GetSessionLayer()
        if sess and not sess.empty:
            sess_file = os.path.join(job_dir, f"proxy_{idx}_session.usda")
            _export_layer_with_absolute_assets(sess, sess_file)
            sublayers.append(sess_file.replace("\\", "/"))

        # 2. Root layer (direct on-disk path if clean, or exported with absolute asset paths if dirty/anon)
        root_layer = p_stage.GetRootLayer()
        if root_layer:
            if root_layer.realPath and os.path.isfile(root_layer.realPath) and not root_layer.dirty:
                sublayers.append(root_layer.realPath.replace("\\", "/"))
            elif not root_layer.empty:
                root_file = os.path.join(job_dir, f"proxy_{idx}_root.usda")
                _export_layer_with_absolute_assets(root_layer, root_file)
                sublayers.append(root_file.replace("\\", "/"))

    if meters_per_unit is not None:
        UsdGeom.SetStageMetersPerUnit(stage, float(meters_per_unit))

    # Optional: export visible native Maya meshes / lights if present outside USD stages
    maya_meshes = [
        m for m in (cmds.ls(type="mesh", long=True) or [])
        if not cmds.getAttr(f"{m}.intermediateObject") and cmds.getAttr(f"{m}.visibility")
    ]
    maya_lights = [
        lt for lt in (cmds.ls(lights=True, long=True) or [])
        if cmds.getAttr(f"{lt}.visibility")
    ]
    if (maya_meshes or maya_lights) and cmds.pluginInfo("mayaUsdPlugin", q=True, loaded=True):
        maya_usd_file = os.path.join(job_dir, "maya_native_scene.usd")
        try:
            export_kwargs = {
                "file": maya_usd_file,
                "exportVisibility": True,
                "exportUVs": True,
                "exportColorSets": True,
                "shadingMode": "useRegistry",
                "convertMaterialsTo": ["UsdPreviewSurface"],
                "exportDisplayColor": True,
            }
            if frame_range is not None:
                export_kwargs["frameRange"] = frame_range
                export_kwargs["frameStride"] = 1.0
            cmds.mayaUSDExport(**export_kwargs)
            if os.path.isfile(maya_usd_file):
                sublayers.append(maya_usd_file.replace("\\", "/"))
        except Exception as exc:
            print(f"[CyclesUSD] Native Maya geo export skipped/warning: {exc}")

    if sublayers:
        stage.GetRootLayer().subLayerPaths = sublayers
    stage.GetRootLayer().Save()
    return scene_path


def _collect_cycles_settings():
    """Collect all current Cycles Hydra render settings from defaultRenderGlobals."""
    tools.ensure_render_globals()
    out = {}
    for key in _OFFSCREEN_SETTING_KEYS:
        val = tools.get_render_setting(key, None)
        if val is not None:
            # Clamp Cycles FLT_MAX distances safely
            if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
                continue
            out[key] = val
    return out


def _find_mayapy():
    maya_loc = os.environ.get("MAYA_LOCATION", "")
    candidates = [
        os.path.join(maya_loc, "bin", "mayapy.exe") if maya_loc else "",
        os.path.join(os.path.dirname(sys.executable), "mayapy.exe"),
        r"C:\Program Files\Autodesk\Maya2027\bin\mayapy.exe",
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    raise RuntimeError("Could not locate mayapy.exe for Cycles USD offscreen rendering.")


def _find_hydra_dir():
    scripts_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.normpath(os.path.join(scripts_dir, "..", "hydra"))


# ---------------------------------------------------------------------------
# Progress Dialog & Cancelable Worker Execution
# ---------------------------------------------------------------------------

class _RenderProgressDialog(QtWidgets.QDialog):
    def __init__(self, title, total_frames, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(440)
        self.canceled = False
        self.setStyleSheet("""
            QDialog { background-color: #383838; color: #EAECEF; font-family: "Segoe UI", sans-serif; font-size: 9pt; }
            QLabel { color: #DCE0E6; }
            QProgressBar { background-color: #232529; border: 1px solid #4D525C; border-radius: 4px; text-align: center; color: #FFFFFF; font-weight: 600; min-height: 20px; }
            QProgressBar::chunk { background-color: #D97724; border-radius: 3px; }
            QPushButton { background-color: #6B3434; color: #FFFFFF; border: 1px solid #8A4545; border-radius: 4px; padding: 6px 14px; font-weight: 600; }
            QPushButton:hover { background-color: #823E3E; }
        """)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)

        self.header_lbl = QtWidgets.QLabel(f"Preparing Cycles USD render ({total_frames} frame(s))...")
        self.progress = QtWidgets.QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.detail_lbl = QtWidgets.QLabel("Starting worker...")
        self.detail_lbl.setStyleSheet("color: #A2AAB5;")

        self.cancel_btn = QtWidgets.QPushButton("Cancel Render")
        self.cancel_btn.clicked.connect(self._on_cancel)

        layout.addWidget(self.header_lbl)
        layout.addWidget(self.progress)
        layout.addWidget(self.detail_lbl)
        layout.addWidget(self.cancel_btn, 0, QtCore.Qt.AlignRight)

    def _on_cancel(self):
        self.canceled = True
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.setText("Canceling...")
        self.detail_lbl.setText("Canceling render worker...")


def _maya_main_win():
    try:
        from maya import OpenMayaUI as omui
        ptr = omui.MQtUtil.mainWindow()
        if ptr is not None:
            return shiboken.wrapInstance(int(ptr), QtWidgets.QWidget)
    except Exception:
        pass
    return None


def _run_worker(job_dict, title="Cycles USD Render"):
    """Write job.json, execute cycles_render_worker.py with live Maya progress & cancel."""
    job_dir = job_dict["job_dir"]
    job_path = os.path.join(job_dir, "job.json")
    with open(job_path, "w", encoding="utf-8") as f:
        json.dump(job_dict, f, indent=2)

    mayapy = _find_mayapy()
    worker_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cycles_render_worker.py")

    creationflags = 0
    if os.name == "nt":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    proc = subprocess.Popen(
        [mayapy, "-u", worker_script, job_path],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        creationflags=creationflags,
    )

    is_batch = cmds.about(batch=True)
    dlg = None
    if not is_batch:
        dlg = _RenderProgressDialog(title, len(job_dict["frames"]), parent=_maya_main_win())
        dlg.show()
        QtWidgets.QApplication.processEvents()

    result = {"ok": False, "written_files": [], "error": None, "total_elapsed": 0.0, "canceled": False}
    logs = []

    try:
        while True:
            if dlg and dlg.canceled:
                result["canceled"] = True
                proc.terminate()
                break

            line = proc.stdout.readline() if proc.stdout else ""
            if not line:
                if proc.poll() is not None:
                    break
                if dlg:
                    QtWidgets.QApplication.processEvents()
                time.sleep(0.02)
                continue

            line = line.rstrip("\r\n")
            if line.startswith("CYCLES_PROGRESS:"):
                try:
                    ev = json.loads(line[len("CYCLES_PROGRESS:"):])
                except Exception:
                    continue
                etype = ev.get("event")
                if etype == "status" and dlg:
                    dlg.detail_lbl.setText(ev.get("message", ""))
                elif etype == "frame_start" and dlg:
                    fi = ev.get("frame_index", 1)
                    tf = ev.get("total_frames", 1)
                    fr = ev.get("frame", 1)
                    dlg.header_lbl.setText(f"Rendering Frame {fr:g}  ({fi} / {tf})")
                    dlg.progress.setValue(int(((fi - 1) / max(1, tf)) * 100))
                    dlg.detail_lbl.setText(f"Output: {os.path.basename(ev.get('output_path', ''))}")
                elif etype == "frame_progress" and dlg:
                    fi = ev.get("frame_index", 1)
                    tf = ev.get("total_frames", 1)
                    pct = float(ev.get("percent", 0.0))
                    overall = ((fi - 1) + (pct / 100.0)) / max(1, tf) * 100.0
                    dlg.progress.setValue(max(0, min(100, int(round(overall)))))
                    annot = ev.get("annotation", "")
                    el = ev.get("elapsed", 0.0)
                    dlg.detail_lbl.setText(f"{annot}  •  {el:.1f}s")
                elif etype == "frame_done":
                    fi = ev.get("frame_index", 1)
                    tf = ev.get("total_frames", 1)
                    fr = ev.get("frame", 1)
                    el = ev.get("elapsed", 0.0)
                    print(f"[CyclesUSD] Frame {fr:g} ({fi}/{tf}) done in {el:.2f}s -> {ev.get('output_path')}")
                    if dlg:
                        dlg.progress.setValue(int((fi / max(1, tf)) * 100))
                        dlg.detail_lbl.setText(f"Saved frame {fr:g} in {el:.2f}s")
                elif etype == "done":
                    result["ok"] = True
                    result["written_files"] = ev.get("written_files", [])
                    result["total_elapsed"] = float(ev.get("total_elapsed", 0.0))
                elif etype == "error":
                    result["error"] = ev.get("message", "Unknown render error")
            else:
                logs.append(line)

            if dlg:
                QtWidgets.QApplication.processEvents()

        proc.wait(timeout=10)
    finally:
        if dlg:
            dlg.close()
            dlg.deleteLater()

    if not result["ok"] and not result["canceled"] and not result["error"]:
        tail = "\n".join(logs[-15:])
        result["error"] = f"Worker exited with code {proc.returncode}.\n{tail}"
    return result


# ---------------------------------------------------------------------------
# Public Entry Points: Render Current Frame (RenderView) & Render Sequence
# ---------------------------------------------------------------------------

def render_current_frame(camera=None, width=None, height=None, output_path=None, show_in_renderview=True):
    """Render the current frame offscreen at Render Settings resolution & camera, loading into Maya RenderView."""
    cam_shape = resolve_camera_shape(camera)
    res_w, res_h = get_render_resolution()
    if width:
        res_w = int(width)
    if height:
        res_h = int(height)

    cur_frame = float(cmds.currentTime(q=True))
    ext = get_output_format()
    out_dir = get_output_directory()
    prefix = get_file_prefix()
    _, _, _, pad = get_frame_range()

    if not output_path:
        output_path = build_frame_output_path(
            out_dir, prefix, cur_frame, pad, ext, camera_name=cam_shape, animated=False
        )

    job_dir = tempfile.mkdtemp(prefix="cycles_usd_frame_")
    preview_png = os.path.join(job_dir, "renderview_preview.png")
    try:
        scene_usda = export_scene_for_render(job_dir, frame_range=None)
        w2v, proj = get_maya_camera_matrices(cam_shape, res_w, res_h)
        device = os.environ.get("CYCLES_DEVICE", "OPTIX").strip().upper().replace(" ", "")
        enabled_aovs = get_enabled_aovs()
        aov_mode = get_aov_mode()

        job = {
            "job_dir": job_dir,
            "usd_stage_path": scene_usda,
            "hydra_dir": _find_hydra_dir(),
            "device": device,
            "width": res_w,
            "height": res_h,
            "settings": _collect_cycles_settings(),
            "enabled_aovs": enabled_aovs,
            "aov_mode": aov_mode,
            "frames": [
                {
                    "frame": cur_frame,
                    "world_to_view": w2v,
                    "projection": proj,
                    "output_path": output_path,
                    "preview_png": preview_png,
                }
            ],
        }

        res = _run_worker(job, title=f"Cycles USD Render ({res_w} × {res_h})")
        if res["canceled"]:
            cmds.inViewMessage(amg="Cycles USD Render: <hl>Canceled</hl>", pos="topCenter", fade=True)
            return None
        if not res["ok"]:
            cmds.warning(f"[CyclesUSD] Render failed: {res['error']}")
            return None

        display_file = preview_png if (os.path.isfile(preview_png) and ext in ("exr", "hdr")) else output_path
        if show_in_renderview and not cmds.about(batch=True) and os.path.isfile(display_file):
            _show_in_maya_renderview(
                display_file,
                caption=(
                    f"Cycles USD ({device})  |  {res_w}x{res_h}  |  "
                    f"Cam: {cam_shape.split('|')[-1]}  |  "
                    f"AOVs: {len(enabled_aovs)} ({aov_mode})  |  {res['total_elapsed']:.2f}s"
                ),
            )

        print(f"[CyclesUSD] Render complete in {res['total_elapsed']:.2f}s -> {output_path}")
        if not cmds.about(batch=True):
            cmds.inViewMessage(
                amg=f"Cycles USD Saved: <hl>{os.path.basename(output_path)}</hl> ({res['total_elapsed']:.1f}s)",
                pos="topCenter",
                fade=True,
            )
        return output_path
    finally:
        # Clean up temporary USD exports (keep preview long enough if loaded; Maya RenderView copies image into memory)
        try:
            shutil.rmtree(job_dir, ignore_errors=True)
        except Exception:
            pass


def _show_in_maya_renderview(image_path, caption=""):
    """Open Maya's native RenderView and display image_path."""
    try:
        mel.eval("RenderViewWindow;")
    except Exception:
        pass
    editors = cmds.getPanel(scriptType="renderWindowPanel") or ["renderView"]
    rv = editors[0]
    try:
        cmds.renderWindowEditor(rv, e=True, loadImage=image_path)
        if caption:
            cmds.renderWindowEditor(rv, e=True, pcaption=caption)
    except Exception as exc:
        cmds.warning(f"[CyclesUSD] Could not load image into Maya RenderView: {exc}")


def render_sequence(start_frame=None, end_frame=None, by_frame=None, camera=None,
                    width=None, height=None, output_dir=None, prefix=None, ext=None, padding=None):
    """Render an animation frame sequence to disk using Render Settings (camera, resolution, AOVs, numbering)."""
    cam_shape = resolve_camera_shape(camera)
    res_w, res_h = get_render_resolution()
    if width:
        res_w = int(width)
    if height:
        res_h = int(height)

    s_def, e_def, b_def, p_def = get_frame_range()
    s = float(s_def if start_frame is None else start_frame)
    e = float(e_def if end_frame is None else end_frame)
    step = max(0.01, float(b_def if by_frame is None else by_frame))
    pad = int(p_def if padding is None else padding)

    out_dir = output_dir or get_output_directory()
    file_prefix = prefix or get_file_prefix()
    fmt_ext = (ext or get_output_format()).lstrip(".").lower()

    # Build frame list
    frame_nums = []
    f = s
    while f <= e + 1e-5:
        frame_nums.append(round(f, 4))
        f += step
    if not frame_nums:
        frame_nums = [s]

    orig_time = cmds.currentTime(q=True)
    job_dir = tempfile.mkdtemp(prefix="cycles_usd_seq_")
    try:
        scene_usda = export_scene_for_render(job_dir, frame_range=(s, e))

        frames_payload = []
        for fnum in frame_nums:
            cmds.currentTime(fnum, edit=True)
            w2v, proj = get_maya_camera_matrices(cam_shape, res_w, res_h)
            out_path = build_frame_output_path(
                out_dir, file_prefix, fnum, pad, fmt_ext, camera_name=cam_shape, animated=True
            )
            frames_payload.append({
                "frame": fnum,
                "world_to_view": w2v,
                "projection": proj,
                "output_path": out_path,
            })

        cmds.currentTime(orig_time, edit=True)

        device = os.environ.get("CYCLES_DEVICE", "OPTIX").strip().upper().replace(" ", "")
        enabled_aovs = get_enabled_aovs()
        aov_mode = get_aov_mode()

        job = {
            "job_dir": job_dir,
            "usd_stage_path": scene_usda,
            "hydra_dir": _find_hydra_dir(),
            "device": device,
            "width": res_w,
            "height": res_h,
            "settings": _collect_cycles_settings(),
            "enabled_aovs": enabled_aovs,
            "aov_mode": aov_mode,
            "frames": frames_payload,
        }

        res = _run_worker(
            job,
            title=f"Cycles USD Sequence ({s:g}–{e:g}, {res_w} × {res_h})",
        )
        if res["canceled"]:
            cmds.inViewMessage(amg="Cycles USD Sequence: <hl>Canceled</hl>", pos="topCenter", fade=True)
            return res["written_files"]
        if not res["ok"]:
            cmds.warning(f"[CyclesUSD] Sequence render failed: {res['error']}")
            return []

        count = len(res["written_files"])
        print(f"[CyclesUSD] Rendered {count}/{len(frame_nums)} frames in {res['total_elapsed']:.2f}s -> {out_dir}")
        if not cmds.about(batch=True):
            cmds.inViewMessage(
                amg=f"Cycles USD Sequence Done: <hl>{count} frames</hl> ({res['total_elapsed']:.1f}s)",
                pos="topCenter",
                fade=True,
            )
        return res["written_files"]
    finally:
        try:
            cmds.currentTime(orig_time, edit=True)
        except Exception:
            pass
        try:
            shutil.rmtree(job_dir, ignore_errors=True)
        except Exception:
            pass
