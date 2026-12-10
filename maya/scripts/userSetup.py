"""Auto-loaded by Maya 2027 via hdCycles.mod PYTHONPATH to register Cycles USD renderer, menu, and shelf."""

import maya.cmds as cmds
import maya.utils as mutils


def _init_cycles_maya():
    try:
        import cycles_maya_renderer
        cycles_maya_renderer.register_cycles_usd_renderer()
    except Exception as exc:
        print(f"[hdCycles] Warning: failed to register Cycles USD renderer: {exc}")

    if cmds.about(batch=True):
        return

    try:
        import cycles_maya_ui
        cycles_maya_ui.install_ui(rebuild_shelf=False)
    except Exception as exc:
        print(f"[hdCycles] Warning: failed to initialize Cycles UI: {exc}")


mutils.executeDeferred(_init_cycles_maya)
