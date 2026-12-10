"""Standalone mayapy offscreen render worker for Cycles USD (hdCycles) in Maya 2027.

Runs in an isolated process so offscreen production renders (RenderView & Sequence)
never interfere with Maya's active OpenGL viewport context, can be canceled cleanly,
and reuse one UsdImagingGL.Engine across an entire animation sequence.
"""

import json
import os
import sys
import time


def _emit(payload):
    print("CYCLES_PROGRESS:" + json.dumps(payload), flush=True)


def _setup_usd_environment(job):
    """Ensure MayaUSD Python bindings, DLLs, and hdCycles plugInfo are on path."""
    usd_root = job.get("usd_root")
    if not usd_root or not os.path.isdir(usd_root):
        # Auto-discover newest MayaUSD installation for Maya 2027
        base = r"C:\Program Files\Autodesk\MayaUSD\Maya2027"
        if os.path.isdir(base):
            versions = sorted(os.listdir(base), reverse=True)
            for v in versions:
                cand = os.path.join(base, v, "mayausd", "USD")
                if os.path.isdir(cand):
                    usd_root = cand
                    break

    scripts_dir = os.path.dirname(os.path.abspath(__file__))
    sibling_hydra = os.path.normpath(os.path.join(scripts_dir, "..", "hydra"))
    hydra_dir = job.get("hydra_dir") or sibling_hydra

    if usd_root:
        for p in (os.path.join(usd_root, "lib", "python"), os.path.join(usd_root, "python")):
            if os.path.isdir(p) and p not in sys.path:
                sys.path.insert(0, p)

    dll_dirs = []
    if usd_root:
        dll_dirs.extend([os.path.join(usd_root, "lib"), os.path.join(usd_root, "bin")])
    for extra in (hydra_dir, sibling_hydra, r"C:\src\Cycles_Maya\install_maya2027\hydra"):
        if extra and extra not in dll_dirs:
            dll_dirs.append(extra)
    for extra in job.get("extra_dll_dirs", []):
        if extra and extra not in dll_dirs:
            dll_dirs.append(extra)

    for d in dll_dirs:
        if d and os.path.isdir(d):
            try:
                os.add_dll_directory(d)
            except Exception:
                pass
            if d not in os.environ.get("PATH", ""):
                os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")

    plug_paths = []
    if hydra_dir and os.path.isdir(hydra_dir):
        plug_paths.append(hydra_dir)
    if job.get("pxr_pluginpath"):
        plug_paths.append(job["pxr_pluginpath"])
    existing = os.environ.get("PXR_PLUGINPATH_NAME", "")
    if existing:
        plug_paths.append(existing)
    if plug_paths:
        os.environ["PXR_PLUGINPATH_NAME"] = os.pathsep.join(plug_paths)

    device = job.get("device")
    if device:
        os.environ["CYCLES_DEVICE"] = str(device).strip().upper().replace(" ", "")


def _mat4_from_list(vals):
    from pxr import Gf
    return Gf.Matrix4d(
        vals[0], vals[1], vals[2], vals[3],
        vals[4], vals[5], vals[6], vals[7],
        vals[8], vals[9], vals[10], vals[11],
        vals[12], vals[13], vals[14], vals[15],
    )


def run_job(job_path):
    with open(job_path, "r", encoding="utf-8") as f:
        job = json.load(f)

    _setup_usd_environment(job)

    from PySide6 import QtGui, QtWidgets
    from pxr import Usd, UsdImagingGL

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    fmt = QtGui.QSurfaceFormat()
    fmt.setVersion(4, 5)
    fmt.setProfile(QtGui.QSurfaceFormat.CompatibilityProfile)
    surf = QtGui.QOffscreenSurface()
    surf.setFormat(fmt)
    surf.create()
    ctx = QtGui.QOpenGLContext()
    ctx.setFormat(fmt)
    if not ctx.create() or not ctx.makeCurrent(surf):
        raise RuntimeError("Failed to create offscreen OpenGL context for Cycles USD render.")

    stage_path = job["usd_stage_path"]
    _emit({"event": "status", "message": f"Loading USD stage: {os.path.basename(stage_path)}"})
    stage = Usd.Stage.Open(stage_path)
    if not stage:
        raise RuntimeError(f"Could not open USD stage: {stage_path}")

    engine = UsdImagingGL.Engine()
    if not engine.SetRendererPlugin("HdCyclesPlugin"):
        raise RuntimeError(
            f"HdCyclesPlugin not available. Found: {engine.GetRendererPlugins()}"
        )

    width = int(job.get("width", 960))
    height = int(job.get("height", 540))
    engine.SetRenderViewport((0, 0, width, height))

    # Apply all Cycles render settings
    settings = job.get("settings", {})
    for key, val in settings.items():
        if val is None:
            continue
        try:
            engine.SetRendererSetting(key, val)
        except Exception as exc:
            print(f"[CyclesWorker] Warning setting {key}={val!r}: {exc}", flush=True)

    enabled_aovs = job.get("enabled_aovs") or ["combined"]
    if isinstance(enabled_aovs, list):
        enabled_csv = ",".join(enabled_aovs)
    else:
        enabled_csv = str(enabled_aovs)
    engine.SetRendererSetting("cycles:enabled_aovs", enabled_csv)
    engine.SetRendererSetting("cycles:display_pass", "combined")

    aov_mode = str(job.get("aov_mode", "multilayer")).lower()
    frames = job.get("frames", [])
    total_frames = len(frames)

    params = UsdImagingGL.RenderParams()
    params.enableLighting = True
    params.enableSceneMaterials = True
    params.enableSceneLights = True

    t_job_start = time.time()
    written_files = []

    for idx, fspec in enumerate(frames):
        frame_num = float(fspec["frame"])
        out_path = fspec["output_path"]
        preview_png = fspec.get("preview_png")

        params.frame = Usd.TimeCode(frame_num)
        view_m = _mat4_from_list(fspec["world_to_view"])
        proj_m = _mat4_from_list(fspec["projection"])
        engine.SetCameraState(view_m, proj_m)

        _emit({
            "event": "frame_start",
            "frame_index": idx + 1,
            "total_frames": total_frames,
            "frame": frame_num,
            "output_path": out_path,
        })

        t_frame_start = time.time()
        last_report = 0.0
        # Kick initial render & wait for convergence
        while True:
            engine.Render(stage.GetPseudoRoot(), params)
            now = time.time()
            if engine.IsConverged():
                break
            if now - last_report >= 0.35:
                stats = engine.GetRenderStats() or {}
                pct = float(stats.get("percentDone", 0.0))
                annot = str(stats.get("renderProgressAnnotation", ""))
                _emit({
                    "event": "frame_progress",
                    "frame_index": idx + 1,
                    "total_frames": total_frames,
                    "frame": frame_num,
                    "percent": pct,
                    "elapsed": round(now - t_frame_start, 2),
                    "annotation": annot,
                })
                last_report = now
            time.sleep(0.03)

        # Export AOVs (multilayer EXR or separate files)
        out_dir = os.path.dirname(out_path)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        engine.SetRendererSetting("cycles:export_aovs", f"{out_path}|{aov_mode}")

        if preview_png:
            pdir = os.path.dirname(preview_png)
            if pdir:
                os.makedirs(pdir, exist_ok=True)
            engine.SetRendererSetting("cycles:snapshot_path", preview_png)

        frame_elapsed = round(time.time() - t_frame_start, 2)
        if os.path.isfile(out_path):
            written_files.append(out_path)

        _emit({
            "event": "frame_done",
            "frame_index": idx + 1,
            "total_frames": total_frames,
            "frame": frame_num,
            "output_path": out_path,
            "preview_png": preview_png,
            "elapsed": frame_elapsed,
            "ok": os.path.isfile(out_path),
        })

    del engine
    ctx.doneCurrent()

    _emit({
        "event": "done",
        "total_frames": total_frames,
        "written_files": written_files,
        "total_elapsed": round(time.time() - t_job_start, 2),
    })


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: mayapy cycles_render_worker.py <job.json>", file=sys.stderr)
        sys.exit(2)
    try:
        run_job(sys.argv[1])
    except Exception as exc:
        import traceback
        traceback.print_exc()
        _emit({"event": "error", "message": str(exc)})
        sys.exit(1)
