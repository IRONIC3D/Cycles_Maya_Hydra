"""Native Maya Render Settings registration for 'Cycles USD' (renderer id: 'cyclesUSD').

Intentionally named 'cyclesUSD' / 'Cycles USD' so it coexists cleanly side-by-side
with any native Maya Hypershade 'Cycles' renderer plugin.
"""

import maya.cmds as cmds
import maya.mel as mel

RENDERER_ID = "cyclesUSD"
RENDERER_UI_NAME = "Cycles USD"

_MEL_PROCS = r"""
global proc cyclesUsdRenderProcedure(int $width, int $height, int $doShadows, int $doGlowPass, string $camera, string $option)
{
    python("import cycles_maya_render; cycles_maya_render.render_current_frame(camera=" + encodeString($camera) + " or None, width=" + $width + ", height=" + $height + ", show_in_renderview=True)");
}

global proc cyclesUsdBatchRenderProcedure(string $options)
{
    python("import cycles_maya_render; cycles_maya_render.render_sequence()");
}

global proc cyclesUsdCreateMainTab()
{
    string $parent = `setParent -q`;
    python("import cycles_maya_renderer; cycles_maya_renderer.populate_main_tab(" + encodeString($parent) + ")");
}

global proc cyclesUsdUpdateMainTab()
{
    python("import cycles_maya_renderer; cycles_maya_renderer.update_main_tab()");
}

global proc cyclesUsdCreateAovsTab()
{
    string $parent = `setParent -q`;
    python("import cycles_maya_renderer; cycles_maya_renderer.populate_aovs_tab(" + encodeString($parent) + ")");
}

global proc cyclesUsdUpdateAovsTab()
{
    python("import cycles_maya_renderer; cycles_maya_renderer.update_aovs_tab()");
}
"""

_EMBEDDED_REFS = {}


def _embed_qt_widget_into_maya_layout(maya_layout_name, widget):
    """Embed a PySide6/PySide2 QWidget inside a Maya Render Settings tab layout."""
    try:
        from PySide6 import QtWidgets
        import shiboken6 as shiboken
    except ImportError:
        from PySide2 import QtWidgets
        import shiboken2 as shiboken
    from maya import OpenMayaUI as omui

    ptr = omui.MQtUtil.findLayout(maya_layout_name)
    if ptr is None:
        ptr = omui.MQtUtil.findControl(maya_layout_name)
    if ptr is None:
        return False

    parent_w = shiboken.wrapInstance(int(ptr), QtWidgets.QWidget)
    layout = parent_w.layout()
    if layout is None:
        layout = QtWidgets.QVBoxLayout(parent_w)
        layout.setContentsMargins(0, 0, 0, 0)
    else:
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    layout.addWidget(widget)
    return True


def populate_main_tab(parent_layout):
    """Populate the 'Cycles USD' tab inside Maya's native Render Settings window."""
    import cycles_maya_ui
    cmds.setParent(parent_layout)
    col = cmds.columnLayout(adjustableColumn=True)
    widget = cycles_maya_ui.CyclesSettingsPanel(embedded=True)
    _EMBEDDED_REFS["main"] = widget
    _embed_qt_widget_into_maya_layout(col, widget)


def update_main_tab():
    w = _EMBEDDED_REFS.get("main")
    if w is not None:
        try:
            w.refresh_values()
        except Exception:
            pass


def populate_aovs_tab(parent_layout):
    """Populate the 'AOVs' tab inside Maya's native Render Settings window."""
    import cycles_maya_ui
    cmds.setParent(parent_layout)
    col = cmds.columnLayout(adjustableColumn=True)
    widget = cycles_maya_ui.CyclesAovManagerPanel(embedded=True)
    _EMBEDDED_REFS["aovs"] = widget
    _embed_qt_widget_into_maya_layout(col, widget)


def update_aovs_tab():
    w = _EMBEDDED_REFS.get("aovs")
    if w is not None:
        try:
            w.refresh_values()
        except Exception:
            pass


def register_cycles_usd_renderer():
    """Register 'Cycles USD' (cyclesUSD) in Maya's Render Settings, RenderView & Batch Render."""
    try:
        mel.eval(_MEL_PROCS)
    except Exception as exc:
        cmds.warning(f"[CyclesUSD] Failed defining MEL render procs: {exc}")
        return False

    if cmds.renderer(RENDERER_ID, exists=True):
        return True

    try:
        cmds.renderer(
            RENDERER_ID,
            rendererUIName=RENDERER_UI_NAME,
            renderProcedure="cyclesUsdRenderProcedure",
            batchRenderProcedure="cyclesUsdBatchRenderProcedure",
            renderRegionProcedure="cyclesUsdRenderProcedure",
            addGlobalsNode="defaultRenderGlobals",
        )
        # 1. Standard Maya Common tab (Filename, Format, Padding, Frame Range, Camera, Resolution)
        cmds.renderer(
            RENDERER_ID,
            edit=True,
            addGlobalsTab=(
                "Common",
                "createMayaSoftwareCommonGlobalsTab",
                "updateMayaSoftwareCommonGlobalsTab",
            ),
        )
        # 2. Cycles USD settings tab
        cmds.renderer(
            RENDERER_ID,
            edit=True,
            addGlobalsTab=(
                "Cycles USD",
                "cyclesUsdCreateMainTab",
                "cyclesUsdUpdateMainTab",
            ),
        )
        # 3. Cycles USD AOV Manager tab
        cmds.renderer(
            RENDERER_ID,
            edit=True,
            addGlobalsTab=(
                "AOVs",
                "cyclesUsdCreateAovsTab",
                "cyclesUsdUpdateAovsTab",
            ),
        )
        print(f"[hdCycles] Registered '{RENDERER_UI_NAME}' ({RENDERER_ID}) in Maya Render Settings.")
        return True
    except Exception as exc:
        cmds.warning(f"[CyclesUSD] Failed registering renderer '{RENDERER_ID}': {exc}")
        return False


def open_maya_render_settings_cycles_usd():
    """Select 'Cycles USD' as current renderer and open Maya's native Render Settings window."""
    register_cycles_usd_renderer()
    try:
        cmds.setAttr("defaultRenderGlobals.currentRenderer", RENDERER_ID, type="string")
    except Exception:
        pass
    try:
        mel.eval("unifiedRenderGlobalsWindow;")
    except Exception as exc:
        cmds.warning(f"[CyclesUSD] Could not open Maya Render Settings: {exc}")
