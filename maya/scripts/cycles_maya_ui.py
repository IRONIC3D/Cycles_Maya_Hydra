"""Studio-grade PySide6 UI, Maya Menu, and Custom-Icon Shelf for Cycles (hdCycles) in Maya 2027."""

import os
import maya.cmds as cmds
import maya.mel as mel

import cycles_maya_tools as tools

try:
    from PySide6 import QtCore, QtGui, QtWidgets
    import shiboken6 as shiboken
except ImportError:
    from PySide2 import QtCore, QtGui, QtWidgets
    import shiboken2 as shiboken


MENU_NAME = "CyclesMainMenu"
SHELF_NAME = "Cycles"
SKY_WIN_NAME = "CyclesPhysicalSkyUI"
SETTINGS_WIN_NAME = "CyclesRenderSettingsUI"
MONITOR_WIN_NAME = "CyclesLiveMonitorUI"
AOV_WIN_NAME = "CyclesAovManagerUI"
SEQ_WIN_NAME = "CyclesRenderSequenceUI"
HDRI_WIN_NAME = "CyclesHdriDomeUI"

LABEL_WIDTH = 146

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

# Keep active dialog references alive so Python GC doesn't destroy open Qt windows
_OPEN_WINDOWS = {}


# ---------------------------------------------------------------------------
# Shared Maya Qt Helpers & Styling
# ---------------------------------------------------------------------------

_STUDIO_QSS = """
QDialog {
    background-color: #383838;
    color: #E2E5E9;
    font-family: "Segoe UI", sans-serif;
    font-size: 9pt;
}
QScrollArea {
    border: none;
    background: transparent;
}
QScrollArea > QWidget > QWidget {
    background: transparent;
}
QLabel {
    color: #D6DAE0;
    background: transparent;
}
QLabel[role="title"] {
    color: #F2F4F7;
    font-weight: 600;
    font-size: 9.5pt;
}
QLabel[role="muted"] {
    color: #9AA2AC;
    font-size: 8.5pt;
}
QLabel[role="formLabel"] {
    color: #CFD4DC;
    padding-right: 4px;
}
QFrame[role="card"] {
    background-color: #2F3136;
    border: 1px solid #454952;
    border-radius: 5px;
}
QPushButton[role="sectionHeader"] {
    background-color: #3E4148;
    color: #ECEFF4;
    font-weight: 600;
    text-align: left;
    padding: 6px 10px;
    border: 1px solid #4C505A;
    border-radius: 4px;
}
QPushButton[role="sectionHeader"]:hover {
    background-color: #464A52;
}
QPushButton {
    background-color: #4B4F57;
    color: #EAECEF;
    border: 1px solid #5B606A;
    border-radius: 4px;
    padding: 5px 10px;
    min-height: 22px;
}
QPushButton:hover {
    background-color: #575C66;
}
QPushButton:pressed {
    background-color: #3F434A;
}
QPushButton[active="true"] {
    background-color: #D97724;
    border-color: #F0933F;
    color: #FFFFFF;
    font-weight: 600;
}
QPushButton[active="true"]:hover {
    background-color: #E5832E;
}
QPushButton[accent="primary"] {
    background-color: #2F6B9A;
    border-color: #4385B8;
    color: #FFFFFF;
    font-weight: 600;
}
QPushButton[accent="primary"]:hover {
    background-color: #397BAE;
}
QPushButton[compact="true"] {
    padding: 3px 6px;
    min-height: 20px;
}
QComboBox {
    background-color: #26282C;
    color: #EAECEF;
    border: 1px solid #525761;
    border-radius: 4px;
    padding: 3px 8px;
    min-height: 22px;
}
QComboBox:hover {
    border-color: #6E7582;
}
QComboBox::drop-down {
    border: none;
    width: 20px;
}
QComboBox QAbstractItemView {
    background-color: #26282C;
    color: #EAECEF;
    selection-background-color: #D97724;
    selection-color: #FFFFFF;
    border: 1px solid #525761;
}
QSpinBox, QDoubleSpinBox {
    background-color: #26282C;
    color: #EAECEF;
    border: 1px solid #525761;
    border-radius: 4px;
    padding: 2px 6px;
    min-height: 20px;
}
QSpinBox:focus, QDoubleSpinBox:focus {
    border-color: #D97724;
}
QCheckBox {
    color: #E2E5E9;
    spacing: 6px;
}
QCheckBox::indicator {
    width: 15px;
    height: 15px;
    border-radius: 3px;
    border: 1px solid #626874;
    background-color: #26282C;
}
QCheckBox::indicator:checked {
    background-color: #D97724;
    border-color: #F0933F;
}
QSlider::groove:horizontal {
    height: 4px;
    background: #232529;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: #D97724;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: #E2E6EC;
    border: 1px solid #5B606A;
    width: 12px;
    height: 12px;
    margin: -4px 0;
    border-radius: 6px;
}
QSlider::handle:horizontal:hover {
    background: #FFFFFF;
    border-color: #F0933F;
}
QProgressBar {
    background-color: #232529;
    border: 1px solid #4D525C;
    border-radius: 4px;
    text-align: center;
    color: #FFFFFF;
    font-weight: 600;
    min-height: 20px;
}
QProgressBar::chunk {
    background-color: #D97724;
    border-radius: 3px;
}
"""


def _maya_main_window():
    try:
        from maya import OpenMayaUI as omui
        ptr = omui.MQtUtil.mainWindow()
        if ptr is not None:
            return shiboken.wrapInstance(int(ptr), QtWidgets.QWidget)
    except Exception:
        pass
    return None


def _close_existing(win_name):
    old = _OPEN_WINDOWS.pop(win_name, None)
    if old is not None:
        try:
            old.close()
            old.deleteLater()
        except Exception:
            pass
    if cmds.window(win_name, exists=True):
        try:
            cmds.deleteUI(win_name)
        except Exception:
            pass


def _make_label(text, width=LABEL_WIDTH):
    lbl = QtWidgets.QLabel(text)
    lbl.setProperty("role", "formLabel")
    lbl.setFixedWidth(width)
    lbl.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
    return lbl


class _CollapsibleSection(QtWidgets.QWidget):
    """Clean collapsible card with uniform right-aligned label column."""

    def __init__(self, title, collapsed=False, parent=None):
        super().__init__(parent)
        self._title = title
        self._collapsed = collapsed

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(4)

        self._header = QtWidgets.QPushButton()
        self._header.setProperty("role", "sectionHeader")
        self._header.setCursor(QtCore.Qt.PointingHandCursor)
        self._header.clicked.connect(self._toggle)
        outer.addWidget(self._header)

        self._body = QtWidgets.QFrame()
        self._body.setProperty("role", "card")
        self._body_layout = QtWidgets.QVBoxLayout(self._body)
        self._body_layout.setContentsMargins(10, 10, 10, 10)
        self._body_layout.setSpacing(7)
        outer.addWidget(self._body)

        self._sync_header()

    def _toggle(self):
        self._collapsed = not self._collapsed
        self._sync_header()

    def _sync_header(self):
        arrow = "▸" if self._collapsed else "▾"
        self._header.setText(f" {arrow}  {self._title}")
        self._body.setVisible(not self._collapsed)

    def add_widget(self, widget):
        self._body_layout.addWidget(widget)

    def add_layout(self, layout):
        self._body_layout.addLayout(layout)

    def add_row(self, label_text, field_widget):
        row = QtWidgets.QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addWidget(_make_label(label_text))
        row.addWidget(field_widget, 1)
        self._body_layout.addLayout(row)
        return row


class _DeviceSelectorBar(QtWidgets.QWidget):
    """5-way Compute Device segmented bar (OptiX, OptiX+CPU, CUDA, CUDA+CPU, CPU)."""

    def __init__(self, on_selected=None, parent=None):
        super().__init__(parent)
        self._on_selected = on_selected
        self._buttons = {}

        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)

        for label, key in tools.COMPUTE_DEVICES:
            btn = QtWidgets.QPushButton(label)
            btn.setProperty("compact", True)
            btn.setCursor(QtCore.Qt.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, k=key: self._handle_click(k))
            self._buttons[key] = btn
            layout.addWidget(btn, 1)

        self.refresh_highlight()

    def _handle_click(self, device_key):
        tools.set_device(device_key)
        self.refresh_highlight()
        if self._on_selected:
            self._on_selected(device_key)

    def refresh_highlight(self):
        cur = os.environ.get("CYCLES_DEVICE", "OPTIX").strip().upper().replace(" ", "")
        for key, btn in self._buttons.items():
            is_active = (key == cur)
            btn.setProperty("active", is_active)
            btn.style().unpolish(btn)
            btn.style().polish(btn)


class _IntSliderControl(QtWidgets.QWidget):
    """Aligned horizontal slider + spinbox pair for integer render settings."""

    def __init__(self, vmin, vmax, fmax, val, on_change, parent=None):
        super().__init__(parent)
        self._on_change = on_change
        self._vmin = int(vmin)
        self._vmax = int(vmax)
        self._syncing = False

        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.spin = QtWidgets.QSpinBox()
        self.spin.setRange(int(vmin), int(fmax))
        self.spin.setFixedWidth(74)
        self.spin.setValue(int(val))

        self.slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.slider.setRange(int(vmin), int(vmax))
        self.slider.setValue(max(int(vmin), min(int(vmax), int(val))))

        layout.addWidget(self.spin)
        layout.addWidget(self.slider, 1)

        self.slider.valueChanged.connect(self._on_slider_move)
        self.slider.sliderReleased.connect(self._emit)
        self.spin.editingFinished.connect(self._on_spin_done)
        self.spin.valueChanged.connect(self._on_spin_changed)

    def _on_slider_move(self, v):
        if self._syncing:
            return
        self._syncing = True
        self.spin.setValue(v)
        self._syncing = False
        if not self.slider.isSliderDown():
            self._emit()

    def _on_spin_changed(self, v):
        if self._syncing:
            return
        self._syncing = True
        self.slider.setValue(max(self._vmin, min(self._vmax, int(v))))
        self._syncing = False

    def _on_spin_done(self):
        self._emit()

    def _emit(self):
        if self._on_change:
            self._on_change(int(self.spin.value()))

    def set_value(self, val, emit=False):
        self._syncing = True
        iv = int(val)
        self.spin.setValue(iv)
        self.slider.setValue(max(self._vmin, min(self._vmax, iv)))
        self._syncing = False
        if emit:
            self._emit()

    def value(self):
        return int(self.spin.value())


class _FloatSliderControl(QtWidgets.QWidget):
    """Aligned horizontal slider + double spinbox pair for float settings."""

    STEPS = 1000

    def __init__(self, vmin, vmax, fmin, fmax, val, decimals, on_change, live_drag=False, parent=None):
        super().__init__(parent)
        self._vmin = float(vmin)
        self._vmax = float(vmax)
        self._on_change = on_change
        self._live_drag = bool(live_drag)
        self._syncing = False

        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.spin = QtWidgets.QDoubleSpinBox()
        self.spin.setDecimals(int(decimals))
        self.spin.setRange(float(fmin), float(fmax))
        self.spin.setSingleStep(max(10 ** (-decimals), (self._vmax - self._vmin) / 100.0))
        self.spin.setFixedWidth(74)
        self.spin.setValue(float(val))

        self.slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.slider.setRange(0, self.STEPS)
        self.slider.setValue(self._to_slider(float(val)))

        layout.addWidget(self.spin)
        layout.addWidget(self.slider, 1)

        self.slider.valueChanged.connect(self._on_slider_move)
        self.slider.sliderReleased.connect(self._emit)
        self.spin.editingFinished.connect(self._emit)
        self.spin.valueChanged.connect(self._on_spin_changed)

    def _to_slider(self, fval):
        span = max(1e-6, self._vmax - self._vmin)
        t = max(0.0, min(1.0, (fval - self._vmin) / span))
        return int(round(t * self.STEPS))

    def _from_slider(self, sval):
        t = float(sval) / float(self.STEPS)
        return self._vmin + t * (self._vmax - self._vmin)

    def _on_slider_move(self, sval):
        if self._syncing:
            return
        self._syncing = True
        self.spin.setValue(self._from_slider(sval))
        self._syncing = False
        if self._live_drag or not self.slider.isSliderDown():
            self._emit()

    def _on_spin_changed(self, fval):
        if self._syncing:
            return
        self._syncing = True
        self.slider.setValue(self._to_slider(fval))
        self._syncing = False
        if self._live_drag:
            self._emit()

    def _emit(self):
        if self._on_change:
            self._on_change(float(self.spin.value()))

    def set_value(self, val, emit=False):
        self._syncing = True
        fv = float(val)
        self.spin.setValue(fv)
        self.slider.setValue(self._to_slider(fv))
        self._syncing = False
        if emit:
            self._emit()

    def value(self):
        return float(self.spin.value())


# ---------------------------------------------------------------------------
# Physical Sky & Sun Control Panel (Preserves Existing Sky Settings!)
# ---------------------------------------------------------------------------

class CyclesSkyDialog(QtWidgets.QDialog):
    """Interactive PySide6 panel for Cycles Physical Sky & Compute Device."""

    def __init__(self, prim_path=None, parent=None):
        super().__init__(parent)
        self.setObjectName(SKY_WIN_NAME)
        self.setWindowTitle("Cycles Physical Sky & Controls")
        self.setMinimumWidth(440)
        self.setStyleSheet(_STUDIO_QSS)
        self._loading = True

        # Ensure a sky exists ONLY if none is found anywhere; never overwrite existing sky!
        stage_proxy, stage, resolved_path = tools.ensure_physical_sky(
            prim_path=prim_path or "/CyclesPhysicalSky"
        )
        self._stage_proxy = stage_proxy
        self._prim_path = resolved_path

        _, _, _, cur, cur_intensity, cur_exposure = tools.read_physical_sky_state(
            stage_proxy=self._stage_proxy, prim_path=self._prim_path
        )

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        # Compute Device card
        dev_sec = _CollapsibleSection("Compute Device", collapsed=False)
        self._dev_bar = _DeviceSelectorBar()
        dev_sec.add_widget(self._dev_bar)
        root.addWidget(dev_sec)

        # Physical Sky card
        short_proxy = self._stage_proxy.split("|")[-1] if self._stage_proxy else "USD Stage"
        sky_sec = _CollapsibleSection(f"Physical Sky  ({self._prim_path})", collapsed=False)

        stage_lbl = QtWidgets.QLabel(f"Stage: {short_proxy}   •   Prim: {self._prim_path}")
        stage_lbl.setProperty("role", "muted")
        sky_sec.add_widget(stage_lbl)

        self._ctrls = {}

        # Sky model combo
        model_cb = QtWidgets.QComboBox()
        for label, val in tools.SKY_MODELS:
            model_cb.addItem(label, val)
        for i, (_, val) in enumerate(tools.SKY_MODELS):
            if val == cur["type"]:
                model_cb.setCurrentIndex(i)
                break
        model_cb.currentIndexChanged.connect(self._apply)
        self._ctrls["type"] = model_cb
        sky_sec.add_row("Sky Model", model_cb)

        # Sun disc checkbox
        sun_disc = QtWidgets.QCheckBox("Enable Visible Sun Disc")
        sun_disc.setChecked(bool(cur["sun_disc"]))
        sun_disc.toggled.connect(self._apply)
        self._ctrls["sun_disc"] = sun_disc
        sky_sec.add_row("Sun Disc", sun_disc)

        def _add_float(key, label, vmin, vmax, fmin, fmax, val, dec=2):
            ctrl = _FloatSliderControl(
                vmin, vmax, fmin, fmax, val, dec,
                on_change=lambda *_: self._apply(),
                live_drag=True,
            )
            self._ctrls[key] = ctrl
            sky_sec.add_row(label, ctrl)

        _add_float("elevation", "Sun Elevation (deg)", -10.0, 90.0, -90.0, 90.0, cur["elevation"], 1)
        _add_float("rotation", "Sun Rotation (deg)", 0.0, 360.0, -360.0, 720.0, cur["rotation"], 1)
        _add_float("sun_size", "Sun Size (deg)", 0.1, 10.0, 0.05, 90.0, cur["sun_size"], 3)
        _add_float("sun_intensity", "Sun Intensity", 0.0, 10.0, 0.0, 1000.0, cur["sun_intensity"], 2)
        _add_float("exposure", "Exposure (EV)", -8.0, 4.0, -20.0, 20.0, cur_exposure, 2)
        _add_float("intensity", "Intensity", 0.0, 5.0, 0.0, 1000.0, cur_intensity, 2)
        _add_float("altitude", "Altitude (m)", 0.0, 10000.0, 0.0, 60000.0, cur["altitude"], 1)
        _add_float("air", "Air Density", 0.0, 10.0, 0.0, 100.0, cur["air"], 2)
        _add_float("aerosol", "Aerosol (Dust)", 0.0, 10.0, 0.0, 100.0, cur["aerosol"], 2)
        _add_float("ozone", "Ozone Density", 0.0, 10.0, 0.0, 100.0, cur["ozone"], 2)

        root.addWidget(sky_sec)

        # Footer
        footer = QtWidgets.QHBoxLayout()
        footer.setSpacing(8)
        reload_btn = QtWidgets.QPushButton("Reload from Stage")
        reload_btn.clicked.connect(self._reload_from_stage)
        reset_btn = QtWidgets.QPushButton("Reset Defaults")
        reset_btn.clicked.connect(self._reset_defaults)
        footer.addWidget(reload_btn)
        footer.addWidget(reset_btn)
        root.addLayout(footer)

        self._loading = False

    def _apply(self, *_):
        if self._loading:
            return
        sky_type = self._ctrls["type"].currentData() or "multiple_scattering"
        tools.create_physical_sky(
            stage_proxy=self._stage_proxy,
            prim_path=self._prim_path,
            sky_type=sky_type,
            sun_disc=self._ctrls["sun_disc"].isChecked(),
            sun_elevation=self._ctrls["elevation"].value(),
            sun_rotation=self._ctrls["rotation"].value(),
            sun_size=self._ctrls["sun_size"].value(),
            sun_intensity=self._ctrls["sun_intensity"].value(),
            exposure=self._ctrls["exposure"].value(),
            intensity=self._ctrls["intensity"].value(),
            altitude=self._ctrls["altitude"].value(),
            air_density=self._ctrls["air"].value(),
            aerosol_density=self._ctrls["aerosol"].value(),
            ozone_density=self._ctrls["ozone"].value(),
        )

    def _reload_from_stage(self):
        self._loading = True
        try:
            _, _, _, cur, cur_intensity, cur_exposure = tools.read_physical_sky_state(
                stage_proxy=self._stage_proxy, prim_path=self._prim_path
            )
            for i in range(self._ctrls["type"].count()):
                if self._ctrls["type"].itemData(i) == cur["type"]:
                    self._ctrls["type"].setCurrentIndex(i)
                    break
            self._ctrls["sun_disc"].setChecked(bool(cur["sun_disc"]))
            self._ctrls["elevation"].set_value(cur["elevation"])
            self._ctrls["rotation"].set_value(cur["rotation"])
            self._ctrls["sun_size"].set_value(cur["sun_size"])
            self._ctrls["sun_intensity"].set_value(cur["sun_intensity"])
            self._ctrls["exposure"].set_value(cur_exposure)
            self._ctrls["intensity"].set_value(cur_intensity)
            self._ctrls["altitude"].set_value(cur["altitude"])
            self._ctrls["air"].set_value(cur["air"])
            self._ctrls["aerosol"].set_value(cur["aerosol"])
            self._ctrls["ozone"].set_value(cur["ozone"])
        finally:
            self._loading = False

    def _reset_defaults(self):
        self._loading = True
        try:
            self._ctrls["type"].setCurrentIndex(0)
            self._ctrls["sun_disc"].setChecked(True)
            self._ctrls["elevation"].set_value(25.0)
            self._ctrls["rotation"].set_value(45.0)
            self._ctrls["sun_size"].set_value(0.545)
            self._ctrls["sun_intensity"].set_value(1.0)
            self._ctrls["exposure"].set_value(-2.0)
            self._ctrls["intensity"].set_value(0.25)
            self._ctrls["altitude"].set_value(100.0)
            self._ctrls["air"].set_value(1.0)
            self._ctrls["aerosol"].set_value(1.0)
            self._ctrls["ozone"].set_value(1.0)
        finally:
            self._loading = False
        self._apply()


def show_sky_ui(prim_path=None):
    """Open the PySide6 Cycles Physical Sky & Controls dialog without resetting existing settings."""
    _close_existing(SKY_WIN_NAME)
    dlg = CyclesSkyDialog(prim_path=prim_path, parent=_maya_main_window())
    _OPEN_WINDOWS[SKY_WIN_NAME] = dlg
    dlg.show()
    dlg.raise_()
    return dlg


# ---------------------------------------------------------------------------
# Live Render Monitor & AOV Bar
# ---------------------------------------------------------------------------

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


class CyclesMonitorDialog(QtWidgets.QDialog):
    """Compact floating Live Render Monitor, Progress HUD & AOV Switcher."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName(MONITOR_WIN_NAME)
        self.setWindowTitle("Cycles Live Monitor & AOV")
        self.setMinimumWidth(440)
        self.setStyleSheet(_STUDIO_QSS)
        self._updating = False

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        # Stats card
        card = QtWidgets.QFrame()
        card.setProperty("role", "card")
        cl = QtWidgets.QVBoxLayout(card)
        cl.setContentsMargins(10, 10, 10, 10)
        cl.setSpacing(6)

        header_row = QtWidgets.QHBoxLayout()
        self._dev_lbl = QtWidgets.QLabel("Idle — activate Hydra Cycles viewport")
        self._dev_lbl.setProperty("role", "title")
        self._res_lbl = QtWidgets.QLabel("--")
        self._res_lbl.setProperty("role", "muted")
        self._res_lbl.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        header_row.addWidget(self._dev_lbl, 1)
        header_row.addWidget(self._res_lbl)
        cl.addLayout(header_row)

        self._progress = QtWidgets.QProgressBar()
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        self._progress.setFormat("%p%")
        cl.addWidget(self._progress)

        metrics = QtWidgets.QGridLayout()
        metrics.setHorizontalSpacing(14)
        metrics.setVerticalSpacing(3)
        self._sample_lbl = QtWidgets.QLabel("Status: Waiting...")
        self._time_lbl = QtWidgets.QLabel("Time: --")
        self._time_lbl.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        self._mem_lbl = QtWidgets.QLabel("Memory: --")
        self._mem_lbl.setProperty("role", "muted")
        self._denoise_lbl = QtWidgets.QLabel("Denoise: --")
        self._denoise_lbl.setProperty("role", "muted")
        self._denoise_lbl.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        metrics.addWidget(self._sample_lbl, 0, 0)
        metrics.addWidget(self._time_lbl, 0, 1)
        metrics.addWidget(self._mem_lbl, 1, 0)
        metrics.addWidget(self._denoise_lbl, 1, 1)
        cl.addLayout(metrics)

        root.addWidget(card)

        # AOV selector row
        aov_row = QtWidgets.QHBoxLayout()
        aov_row.setSpacing(8)
        aov_lbl = _make_label("Display AOV", width=92)
        self._aov_cb = QtWidgets.QComboBox()
        for label, key in tools.DISPLAY_PASSES:
            self._aov_cb.addItem(label, key)
        cur_pass = tools.get_display_pass()
        for i in range(self._aov_cb.count()):
            if self._aov_cb.itemData(i) == cur_pass:
                self._aov_cb.setCurrentIndex(i)
                break
        self._aov_cb.currentIndexChanged.connect(self._on_aov_change)
        aov_row.addWidget(aov_lbl)
        aov_row.addWidget(self._aov_cb, 1)
        root.addLayout(aov_row)

        # Action toolbar
        btn_row = QtWidgets.QHBoxLayout()
        btn_row.setSpacing(6)
        self._pause_btn = QtWidgets.QPushButton("Pause")
        self._pause_btn.clicked.connect(lambda: (tools.toggle_pause(), self._poll_stats()))
        self._denoise_btn = QtWidgets.QPushButton("Denoise")
        self._denoise_btn.clicked.connect(lambda: (tools.toggle_denoiser(), self._poll_stats()))
        self._snap_btn = QtWidgets.QPushButton("Save EXR / PNG...")
        self._snap_btn.setProperty("accent", "primary")
        self._snap_btn.clicked.connect(lambda: tools.save_snapshot())
        settings_btn = QtWidgets.QPushButton("Settings")
        settings_btn.clicked.connect(lambda: show_render_settings_ui())
        sky_btn = QtWidgets.QPushButton("Sky")
        sky_btn.clicked.connect(lambda: show_sky_ui())

        btn_row.addWidget(self._pause_btn)
        btn_row.addWidget(self._denoise_btn)
        btn_row.addWidget(self._snap_btn, 1)
        btn_row.addWidget(settings_btn)
        btn_row.addWidget(sky_btn)
        root.addLayout(btn_row)

        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(400)
        self._timer.timeout.connect(self._poll_stats)
        self._poll_stats()
        self._timer.start()

    def closeEvent(self, event):
        if self._timer.isActive():
            self._timer.stop()
        _OPEN_WINDOWS.pop(MONITOR_WIN_NAME, None)
        super().closeEvent(event)

    def _on_aov_change(self, *_):
        if self._updating:
            return
        key = self._aov_cb.currentData()
        if key:
            tools.set_display_pass(key)

    def _poll_stats(self):
        stats = tools.read_render_stats()
        if not stats:
            self._dev_lbl.setText("Idle — activate Hydra Cycles viewport")
            self._res_lbl.setText("--")
            self._progress.setValue(0)
            self._sample_lbl.setText("Status: Waiting for Cycles session...")
            self._time_lbl.setText("Time: --")
            self._mem_lbl.setText("Memory: --")
            self._denoise_lbl.setText("Denoise: --")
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

        dev_short = dev_name if dev_name else dev_type
        if len(dev_short) > 38:
            dev_short = dev_short[:35] + "..."
        self._dev_lbl.setText(f"{dev_type}  •  {dev_short}")
        self._res_lbl.setText(f"{width} × {height}" if (width > 0 and height > 0) else "--")

        if not active:
            self._progress.setValue(0)
            self._sample_lbl.setText("Status: Idle (Viewport 2.0)")
            self._time_lbl.setText("Time: --")
        else:
            self._progress.setValue(int(round(pct)))
            if paused:
                state = "Paused"
            elif converged or pct >= 99.9:
                state = "Done"
            else:
                state = "Rendering"
            self._sample_lbl.setText(f"{state}:  Sample {samples} / {max_samples}")
            eta_part = f"  •  ETA {_fmt_duration(eta)}" if (state == "Rendering" and eta > 0.1) else ""
            self._time_lbl.setText(f"{_fmt_duration(rtime)}{eta_part}")

        self._mem_lbl.setText(f"Memory: {mem_used:.1f} MB  (Peak {mem_peak:.1f} MB)")
        self._denoise_lbl.setText(f"Denoise: {'ON' if denoise_on else 'OFF'}")
        self._pause_btn.setText("Resume" if paused else "Pause")
        self._denoise_btn.setProperty("active", denoise_on)
        self._denoise_btn.style().unpolish(self._denoise_btn)
        self._denoise_btn.style().polish(self._denoise_btn)

        self._updating = True
        try:
            for i in range(self._aov_cb.count()):
                if self._aov_cb.itemData(i) == dpass:
                    if self._aov_cb.currentIndex() != i:
                        self._aov_cb.setCurrentIndex(i)
                    break
        finally:
            self._updating = False


def show_monitor_ui():
    """Open the compact floating PySide6 Cycles Live Monitor & AOV Bar."""
    tools.ensure_render_globals()
    _close_existing(MONITOR_WIN_NAME)
    dlg = CyclesMonitorDialog(parent=_maya_main_window())
    _OPEN_WINDOWS[MONITOR_WIN_NAME] = dlg
    dlg.show()
    dlg.raise_()
    return dlg


# ---------------------------------------------------------------------------
# Cycles Render Settings Panel (Reusable in Maya Render Settings & Standalone)
# ---------------------------------------------------------------------------

class CyclesSettingsPanel(QtWidgets.QWidget):
    """Reusable aligned PySide6 Cycles USD settings widget."""

    def __init__(self, embedded=False, parent=None):
        super().__init__(parent)
        self._embedded = embedded
        self.setStyleSheet(_STUDIO_QSS)
        tools.ensure_render_globals()

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(6 if embedded else 0, 6 if embedded else 0, 6 if embedded else 0, 6 if embedded else 0)
        outer.setSpacing(8)

        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        container = QtWidgets.QWidget()
        body = QtWidgets.QVBoxLayout(container)
        body.setContentsMargins(2, 2, 6, 2)
        body.setSpacing(10)
        scroll.setWidget(container)
        outer.addWidget(scroll, 1)

        def _get(key, default):
            val = tools.get_render_setting(key, default)
            return default if val is None else val

        def _add_int(sec, label, key, vmin, vmax, fmax, default):
            ctrl = _IntSliderControl(
                vmin, vmax, fmax, int(_get(key, default)),
                on_change=lambda v, k=key: tools.set_render_setting(k, int(v)),
            )
            sec.add_row(label, ctrl)
            return ctrl

        def _add_float(sec, label, key, vmin, vmax, fmax, default, dec=3):
            raw_val = float(_get(key, default))
            if raw_val > fmax or raw_val < 0.0:
                raw_val = float(default)
            ctrl = _FloatSliderControl(
                vmin, vmax, 0.0, fmax, raw_val, dec,
                on_change=lambda v, k=key: tools.set_render_setting(k, float(v)),
                live_drag=False,
            )
            sec.add_row(label, ctrl)
            return ctrl

        def _add_bool(sec, label, text, key, default):
            cb = QtWidgets.QCheckBox(text)
            cb.setChecked(bool(_get(key, default)))
            cb.toggled.connect(lambda v, k=key: tools.set_render_setting(k, bool(v)))
            sec.add_row(label, cb)
            return cb

        def _add_combo(sec, label, key, items, default):
            cur_val = _get(key, default)
            combo = QtWidgets.QComboBox()
            for lbl, val in items:
                combo.addItem(lbl, val)
            for i, (_, val) in enumerate(items):
                if val == cur_val or str(val).lower() == str(cur_val).lower():
                    combo.setCurrentIndex(i)
                    break
            combo.currentIndexChanged.connect(
                lambda idx, c=combo, k=key: tools.set_render_setting(k, c.itemData(idx))
            )
            sec.add_row(label, combo)
            return combo

        # --- 1. Device, Viewport & Production Output ---
        dev_sec = _CollapsibleSection("Compute Device, Viewport && Output", collapsed=False)
        self._dev_bar = _DeviceSelectorBar()
        dev_sec.add_row("Compute Device", self._dev_bar)

        import cycles_maya_render as render_mod
        cur_fmt = render_mod.get_output_format()
        fmt_cb = QtWidgets.QComboBox()
        for lbl, ext in render_mod.OUTPUT_FORMATS:
            fmt_cb.addItem(lbl, ext)
        for i, (_, ext) in enumerate(render_mod.OUTPUT_FORMATS):
            if ext == cur_fmt:
                fmt_cb.setCurrentIndex(i)
                break
        fmt_cb.currentIndexChanged.connect(lambda idx: render_mod.set_output_format(fmt_cb.itemData(idx)))
        dev_sec.add_row("Output Format", fmt_cb)

        vp_row = QtWidgets.QHBoxLayout()
        vp_row.setContentsMargins(0, 0, 0, 0)
        vp_row.setSpacing(6)
        act_btn = QtWidgets.QPushButton("Activate Cycles Viewport")
        act_btn.clicked.connect(lambda: tools.activate_cycles_viewport())
        vp2_btn = QtWidgets.QPushButton("Switch to Viewport 2.0")
        vp2_btn.clicked.connect(lambda: tools.activate_viewport2())
        vp_row.addWidget(act_btn, 1)
        vp_row.addWidget(vp2_btn, 1)
        vp_wrap = QtWidgets.QWidget()
        vp_wrap.setLayout(vp_row)
        dev_sec.add_row("Viewport", vp_wrap)

        cur_aov = str(_get("cycles:display_pass", "combined")).lower()
        aov_cb = QtWidgets.QComboBox()
        for lbl, key in tools.DISPLAY_PASSES:
            aov_cb.addItem(lbl, key)
        for i, (_, key) in enumerate(tools.DISPLAY_PASSES):
            if key == cur_aov:
                aov_cb.setCurrentIndex(i)
                break
        aov_cb.currentIndexChanged.connect(lambda idx: tools.set_display_pass(aov_cb.itemData(idx)))
        dev_sec.add_row("Viewport AOV", aov_cb)

        out_row = QtWidgets.QHBoxLayout()
        out_row.setContentsMargins(0, 0, 0, 0)
        out_row.setSpacing(6)
        rv_btn = QtWidgets.QPushButton("Render Frame")
        rv_btn.setProperty("accent", "primary")
        rv_btn.clicked.connect(lambda: render_mod.render_current_frame())
        seq_btn = QtWidgets.QPushButton("Render Sequence...")
        seq_btn.clicked.connect(lambda: show_render_sequence_ui())
        mon_btn = QtWidgets.QPushButton("Live Monitor")
        mon_btn.clicked.connect(lambda: show_monitor_ui())
        out_row.addWidget(rv_btn, 1)
        out_row.addWidget(seq_btn, 1)
        out_row.addWidget(mon_btn)
        out_wrap = QtWidgets.QWidget()
        out_wrap.setLayout(out_row)
        dev_sec.add_row("Production", out_wrap)
        body.addWidget(dev_sec)

        # --- 2. Sampling ---
        samp_sec = _CollapsibleSection("Sampling", collapsed=False)
        samples_ctrl = _add_int(samp_sec, "Max Samples", "cycles:samples", 1, 2048, 65536, 1024)

        preset_row = QtWidgets.QHBoxLayout()
        preset_row.setContentsMargins(0, 0, 0, 0)
        preset_row.setSpacing(5)
        for n in (32, 128, 512, 1024):
            b = QtWidgets.QPushButton(str(n))
            b.setProperty("compact", True)
            b.clicked.connect(lambda checked=False, v=n: samples_ctrl.set_value(v, emit=True))
            preset_row.addWidget(b, 1)
        preset_wrap = QtWidgets.QWidget()
        preset_wrap.setLayout(preset_row)
        samp_sec.add_row("Sample Presets", preset_wrap)

        _add_float(samp_sec, "Time Limit (sec)", "cycles:time_limit", 0.0, 120.0, 86400.0, 0.0, dec=1)
        _add_bool(samp_sec, "Adaptive Sampling", "Enable adaptive noise threshold", "cycles:integrator:use_adaptive_sampling", True)
        _add_float(samp_sec, "Noise Threshold", "cycles:integrator:adaptive_threshold", 0.001, 0.2, 1.0, 0.01, dec=4)
        _add_int(samp_sec, "Adaptive Min Samples", "cycles:integrator:adaptive_min_samples", 0, 256, 4096, 0)
        _add_bool(samp_sec, "Light Tree", "Optimize many-light sampling", "cycles:integrator:use_light_tree", True)
        _add_int(samp_sec, "Seed", "cycles:integrator:seed", 0, 1000, 1000000, 0)
        body.addWidget(samp_sec)

        # --- 3. Denoising ---
        den_sec = _CollapsibleSection("Denoising", collapsed=False)
        _add_bool(den_sec, "Use Denoiser", "Enable viewport && final denoising", "cycles:integrator:use_denoise", False)
        _add_combo(den_sec, "Denoiser Type", "cycles:integrator:denoiser_type", DENOISER_TYPES, 4)
        _add_bool(den_sec, "GPU Acceleration", "Run denoiser on GPU when available", "cycles:integrator:denoise_use_gpu", True)
        _add_int(den_sec, "Start Sample", "cycles:integrator:denoise_start_sample", 0, 64, 1024, 0)
        _add_combo(den_sec, "Prefilter", "cycles:integrator:denoiser_prefilter", DENOISER_PREFILTERS, 3)
        _add_combo(den_sec, "Quality", "cycles:integrator:denoiser_quality", DENOISER_QUALITIES, 1)
        body.addWidget(den_sec)

        # --- 4. Light Paths (Max Bounces) ---
        lp_sec = _CollapsibleSection("Light Paths (Max Bounces)", collapsed=False)
        _add_int(lp_sec, "Total Bounces", "cycles:integrator:max_bounce", 0, 32, 128, 7)
        _add_int(lp_sec, "Diffuse", "cycles:integrator:max_diffuse_bounce", 0, 32, 128, 7)
        _add_int(lp_sec, "Glossy", "cycles:integrator:max_glossy_bounce", 0, 32, 128, 7)
        _add_int(lp_sec, "Transmission", "cycles:integrator:max_transmission_bounce", 0, 32, 128, 7)
        _add_int(lp_sec, "Volume", "cycles:integrator:max_volume_bounce", 0, 32, 128, 7)
        _add_int(lp_sec, "Transparent", "cycles:integrator:transparent_max_bounce", 0, 32, 128, 7)
        body.addWidget(lp_sec)

        # --- 5. Clamping & Caustics ---
        cl_sec = _CollapsibleSection("Clamping && Caustics", collapsed=True)
        _add_float(cl_sec, "Direct Light Clamp", "cycles:integrator:sample_clamp_direct", 0.0, 50.0, 1000.0, 0.0, dec=2)
        _add_float(cl_sec, "Indirect Light Clamp", "cycles:integrator:sample_clamp_indirect", 0.0, 50.0, 1000.0, 10.0, dec=2)
        _add_float(cl_sec, "Filter Glossy", "cycles:integrator:filter_glossy", 0.0, 10.0, 100.0, 1.0, dec=2)
        _add_bool(cl_sec, "Reflective Caustics", "Enable reflective caustic paths", "cycles:integrator:caustics_reflective", True)
        _add_bool(cl_sec, "Refractive Caustics", "Enable refractive caustic paths", "cycles:integrator:caustics_refractive", True)
        body.addWidget(cl_sec)

        # --- 6. Volumes ---
        vol_sec = _CollapsibleSection("Volumes", collapsed=True)
        _add_float(vol_sec, "Step Rate", "cycles:integrator:volume_step_rate", 0.1, 10.0, 100.0, 1.0, dec=2)
        _add_int(vol_sec, "Max Steps", "cycles:integrator:volume_max_steps", 1, 2048, 65536, 1024)
        _add_bool(vol_sec, "Biased Ray Marching", "Use biased volume ray marching", "cycles:integrator:volume_ray_marching", False)
        body.addWidget(vol_sec)

        # --- 7. Path Guiding ---
        pg_sec = _CollapsibleSection("Path Guiding (CPU)", collapsed=True)
        _add_bool(pg_sec, "Use Path Guiding", "Enable OpenPGL path guiding", "cycles:integrator:use_guiding", False)
        _add_bool(pg_sec, "Surface Guiding", "Guide glossy && diffuse surface paths", "cycles:integrator:use_surface_guiding", True)
        _add_bool(pg_sec, "Volume Guiding", "Guide volumetric scattering paths", "cycles:integrator:use_volume_guiding", True)
        _add_int(pg_sec, "Training Samples", "cycles:integrator:guiding_training_samples", 1, 512, 4096, 128)
        body.addWidget(pg_sec)

        # --- 8. Fast GI / Ambient Occlusion ---
        gi_sec = _CollapsibleSection("Fast GI / Ambient Occlusion", collapsed=True)
        _add_int(gi_sec, "AO Bounces", "cycles:integrator:ao_bounces", 0, 16, 64, 0)
        _add_float(gi_sec, "AO Factor", "cycles:integrator:ao_factor", 0.0, 1.0, 10.0, 0.0, dec=2)
        _add_float(gi_sec, "AO Distance", "cycles:integrator:ao_distance", 0.0, 100.0, 100000.0, 10.0, dec=2)
        body.addWidget(gi_sec)

        body.addStretch(1)

    def refresh_values(self):
        self._dev_bar.refresh_highlight()


class CyclesRenderSettingsDialog(QtWidgets.QDialog):
    """Standalone PySide6 Render Settings window for Cycles USD."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName(SETTINGS_WIN_NAME)
        self.setWindowTitle("Cycles USD Render Settings")
        self.resize(500, 760)
        self.setMinimumWidth(465)
        self.setStyleSheet(_STUDIO_QSS)

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(8)

        self._panel = CyclesSettingsPanel(embedded=False, parent=self)
        outer.addWidget(self._panel, 1)

        footer = QtWidgets.QHBoxLayout()
        footer.setSpacing(8)
        aov_btn = QtWidgets.QPushButton("AOV Manager...")
        aov_btn.clicked.connect(lambda: show_aov_manager_ui())
        rs_btn = QtWidgets.QPushButton("Maya Render Settings...")
        rs_btn.clicked.connect(lambda: _open_maya_rs())
        ref_btn = QtWidgets.QPushButton("Refresh")
        ref_btn.clicked.connect(lambda: show_render_settings_ui())
        footer.addWidget(aov_btn, 1)
        footer.addWidget(rs_btn, 1)
        footer.addWidget(ref_btn)
        outer.addLayout(footer)

    def closeEvent(self, event):
        _OPEN_WINDOWS.pop(SETTINGS_WIN_NAME, None)
        super().closeEvent(event)


def _open_maya_rs():
    import cycles_maya_renderer
    cycles_maya_renderer.open_maya_render_settings_cycles_usd()


def show_render_settings_ui():
    """Open the aligned PySide6 Cycles USD Render Settings window."""
    _close_existing(SETTINGS_WIN_NAME)
    dlg = CyclesRenderSettingsDialog(parent=_maya_main_window())
    _OPEN_WINDOWS[SETTINGS_WIN_NAME] = dlg
    dlg.show()
    dlg.raise_()
    return dlg


# ---------------------------------------------------------------------------
# AOV Manager Panel (Reusable in Maya Render Settings AOVs Tab & Standalone)
# ---------------------------------------------------------------------------

class CyclesAovManagerPanel(QtWidgets.QWidget):
    """Select which Cycles AOVs to enable and export (Multi-Layer EXR or Separate Files)."""

    def __init__(self, embedded=False, parent=None):
        super().__init__(parent)
        self.setStyleSheet(_STUDIO_QSS)
        self._loading = True

        import cycles_maya_render as render_mod
        self._render_mod = render_mod

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(8 if embedded else 0, 8 if embedded else 0, 8 if embedded else 0, 8 if embedded else 0)
        outer.setSpacing(10)

        # Output mode & presets card
        top_sec = _CollapsibleSection("AOV Output Configuration", collapsed=False)

        self._mode_cb = QtWidgets.QComboBox()
        for lbl, key in render_mod.AOV_MODES:
            self._mode_cb.addItem(lbl, key)
        cur_mode = render_mod.get_aov_mode()
        for i, (_, key) in enumerate(render_mod.AOV_MODES):
            if key == cur_mode:
                self._mode_cb.setCurrentIndex(i)
                break
        self._mode_cb.currentIndexChanged.connect(self._on_mode_change)
        top_sec.add_row("EXR Output Mode", self._mode_cb)

        preset_row = QtWidgets.QHBoxLayout()
        preset_row.setContentsMargins(0, 0, 0, 0)
        preset_row.setSpacing(6)
        for name, aovs in render_mod.AOV_PRESETS.items():
            btn = QtWidgets.QPushButton(name)
            btn.setProperty("compact", True)
            btn.clicked.connect(lambda checked=False, lst=aovs: self._apply_preset(lst))
            preset_row.addWidget(btn, 1)
        preset_wrap = QtWidgets.QWidget()
        preset_wrap.setLayout(preset_row)
        top_sec.add_row("Quick Presets", preset_wrap)

        self._summary_lbl = QtWidgets.QLabel("")
        self._summary_lbl.setProperty("role", "muted")
        top_sec.add_row("Active Passes", self._summary_lbl)
        outer.addWidget(top_sec)

        # Pass checkboxes card (2-column clean grid)
        pass_sec = _CollapsibleSection("Enabled AOV Passes (Saved with Maya Scene)", collapsed=False)
        grid = QtWidgets.QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(6)

        self._checks = {}
        enabled = set(render_mod.get_enabled_aovs())
        for idx, (label, key) in enumerate(tools.DISPLAY_PASSES):
            cb = QtWidgets.QCheckBox(label)
            cb.setChecked(key in enabled)
            if key == "combined":
                cb.setChecked(True)
                cb.setEnabled(False)
            else:
                cb.toggled.connect(self._on_aovs_changed)
            self._checks[key] = cb
            grid.addWidget(cb, idx // 2, idx % 2)

        grid_wrap = QtWidgets.QWidget()
        grid_wrap.setLayout(grid)
        pass_sec.add_widget(grid_wrap)
        outer.addWidget(pass_sec)

        # Direct viewport export button
        exp_row = QtWidgets.QHBoxLayout()
        exp_row.setSpacing(8)
        exp_btn = QtWidgets.QPushButton("Export Enabled AOVs from Viewport...")
        exp_btn.setProperty("accent", "primary")
        exp_btn.clicked.connect(lambda: tools.export_viewport_aovs())
        render_btn = QtWidgets.QPushButton("Render Frame (RenderView)")
        render_btn.clicked.connect(lambda: render_mod.render_current_frame())
        exp_row.addWidget(exp_btn, 1)
        exp_row.addWidget(render_btn)
        outer.addLayout(exp_row)
        outer.addStretch(1)

        self._loading = False
        self._update_summary()

    def _on_mode_change(self, *_):
        if self._loading:
            return
        self._render_mod.set_aov_mode(self._mode_cb.currentData())
        self._update_summary()

    def _on_aovs_changed(self, *_):
        if self._loading:
            return
        selected = [k for k, cb in self._checks.items() if cb.isChecked()]
        self._render_mod.set_enabled_aovs(selected)
        self._update_summary()

    def _apply_preset(self, aov_list):
        self._loading = True
        try:
            target = set(aov_list)
            for k, cb in self._checks.items():
                cb.setChecked(k == "combined" or k in target)
        finally:
            self._loading = False
        self._on_aovs_changed()

    def _update_summary(self):
        selected = [k for k, cb in self._checks.items() if cb.isChecked()]
        mode = self._mode_cb.currentData() or "multilayer"
        self._summary_lbl.setText(f"{len(selected)} pass(es) enabled  •  Mode: {mode}")

    def refresh_values(self):
        self._loading = True
        try:
            enabled = set(self._render_mod.get_enabled_aovs())
            for k, cb in self._checks.items():
                cb.setChecked(k == "combined" or k in enabled)
            cur_mode = self._render_mod.get_aov_mode()
            for i in range(self._mode_cb.count()):
                if self._mode_cb.itemData(i) == cur_mode:
                    self._mode_cb.setCurrentIndex(i)
                    break
        finally:
            self._loading = False
        self._update_summary()


class CyclesAovManagerDialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName(AOV_WIN_NAME)
        self.setWindowTitle("Cycles USD AOV Manager")
        self.resize(510, 560)
        self.setStyleSheet(_STUDIO_QSS)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        self._panel = CyclesAovManagerPanel(embedded=False, parent=self)
        layout.addWidget(self._panel)

    def closeEvent(self, event):
        _OPEN_WINDOWS.pop(AOV_WIN_NAME, None)
        super().closeEvent(event)


def show_aov_manager_ui():
    """Open the PySide6 Cycles USD AOV Manager dialog."""
    _close_existing(AOV_WIN_NAME)
    dlg = CyclesAovManagerDialog(parent=_maya_main_window())
    _OPEN_WINDOWS[AOV_WIN_NAME] = dlg
    dlg.show()
    dlg.raise_()
    return dlg


# ---------------------------------------------------------------------------
# Render Sequence & Production Output Dialog
# ---------------------------------------------------------------------------

class CyclesRenderSequenceDialog(QtWidgets.QDialog):
    """Studio UI for Final Resolution, Camera, Filename/Padding, Frame Range, and Sequence Rendering."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName(SEQ_WIN_NAME)
        self.setWindowTitle("Cycles USD Production Render & Sequence")
        self.setMinimumWidth(520)
        self.setStyleSheet(_STUDIO_QSS)

        import cycles_maya_render as render_mod
        self._render_mod = render_mod
        self._loading = True

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        # --- Output File & Format ---
        out_sec = _CollapsibleSection("Output File && AOVs", collapsed=False)

        dir_row = QtWidgets.QHBoxLayout()
        dir_row.setContentsMargins(0, 0, 0, 0)
        dir_row.setSpacing(6)
        self._dir_edit = QtWidgets.QLineEdit(render_mod.get_output_directory())
        self._dir_edit.setStyleSheet("QLineEdit { background: #26282C; color: #EAECEF; border: 1px solid #525761; border-radius: 4px; padding: 4px 6px; }")
        self._dir_edit.textChanged.connect(self._update_preview)
        browse_btn = QtWidgets.QPushButton("Browse...")
        browse_btn.clicked.connect(self._browse_dir)
        dir_row.addWidget(self._dir_edit, 1)
        dir_row.addWidget(browse_btn)
        dir_wrap = QtWidgets.QWidget()
        dir_wrap.setLayout(dir_row)
        out_sec.add_row("Output Directory", dir_wrap)

        self._prefix_edit = QtWidgets.QLineEdit(render_mod.get_file_prefix())
        self._prefix_edit.setPlaceholderText("e.g. <Scene>_<Camera> or shot01")
        self._prefix_edit.setStyleSheet("QLineEdit { background: #26282C; color: #EAECEF; border: 1px solid #525761; border-radius: 4px; padding: 4px 6px; }")
        self._prefix_edit.textChanged.connect(self._on_prefix_changed)
        out_sec.add_row("File Name Prefix", self._prefix_edit)

        self._fmt_cb = QtWidgets.QComboBox()
        for lbl, ext in render_mod.OUTPUT_FORMATS:
            self._fmt_cb.addItem(lbl, ext)
        cur_fmt = render_mod.get_output_format()
        for i, (_, ext) in enumerate(render_mod.OUTPUT_FORMATS):
            if ext == cur_fmt:
                self._fmt_cb.setCurrentIndex(i)
                break
        self._fmt_cb.currentIndexChanged.connect(self._on_fmt_changed)
        out_sec.add_row("Image Format", self._fmt_cb)

        aov_row = QtWidgets.QHBoxLayout()
        aov_row.setContentsMargins(0, 0, 0, 0)
        aov_row.setSpacing(6)
        self._aov_info = QtWidgets.QLabel("")
        self._aov_info.setProperty("role", "muted")
        edit_aov_btn = QtWidgets.QPushButton("Edit AOVs...")
        edit_aov_btn.clicked.connect(self._open_aovs)
        aov_row.addWidget(self._aov_info, 1)
        aov_row.addWidget(edit_aov_btn)
        aov_wrap = QtWidgets.QWidget()
        aov_wrap.setLayout(aov_row)
        out_sec.add_row("Enabled AOVs", aov_wrap)

        self._preview_lbl = QtWidgets.QLabel("")
        self._preview_lbl.setProperty("role", "muted")
        out_sec.add_row("Path Preview", self._preview_lbl)
        root.addWidget(out_sec)

        # --- Camera & Resolution ---
        cam_sec = _CollapsibleSection("Camera && Final Resolution", collapsed=False)

        self._cam_cb = QtWidgets.QComboBox()
        all_cams = cmds.ls(type="camera", long=True) or []
        rend_cams = render_mod.get_renderable_cameras()
        active_cam = rend_cams[0] if rend_cams else (all_cams[0] if all_cams else "")
        for c in all_cams:
            parent_xform = (cmds.listRelatives(c, parent=True, fullPath=False) or [c])[0]
            self._cam_cb.addItem(f"{parent_xform}  ({c.split('|')[-1]})", c)
            if c == active_cam:
                self._cam_cb.setCurrentIndex(self._cam_cb.count() - 1)
        self._cam_cb.currentIndexChanged.connect(self._on_cam_changed)
        cam_sec.add_row("Renderable Camera", self._cam_cb)

        w, h = render_mod.get_render_resolution()
        res_row = QtWidgets.QHBoxLayout()
        res_row.setContentsMargins(0, 0, 0, 0)
        res_row.setSpacing(6)
        self._w_spin = QtWidgets.QSpinBox()
        self._w_spin.setRange(16, 16384)
        self._w_spin.setValue(w)
        self._w_spin.valueChanged.connect(self._on_res_changed)
        x_lbl = QtWidgets.QLabel("×")
        self._h_spin = QtWidgets.QSpinBox()
        self._h_spin.setRange(16, 16384)
        self._h_spin.setValue(h)
        self._h_spin.valueChanged.connect(self._on_res_changed)
        res_row.addWidget(self._w_spin, 1)
        res_row.addWidget(x_lbl)
        res_row.addWidget(self._h_spin, 1)
        res_wrap = QtWidgets.QWidget()
        res_wrap.setLayout(res_row)
        cam_sec.add_row("Resolution (W × H)", res_wrap)

        res_pre_row = QtWidgets.QHBoxLayout()
        res_pre_row.setContentsMargins(0, 0, 0, 0)
        res_pre_row.setSpacing(5)
        for lbl, pw, ph in [("HD 720", 1280, 720), ("HD 1080", 1920, 1080), ("2K", 2048, 1152), ("4K UHD", 3840, 2160)]:
            b = QtWidgets.QPushButton(lbl)
            b.setProperty("compact", True)
            b.clicked.connect(lambda checked=False, ww=pw, hh=ph: self._set_res(ww, hh))
            res_pre_row.addWidget(b, 1)
        res_pre_wrap = QtWidgets.QWidget()
        res_pre_wrap.setLayout(res_pre_row)
        cam_sec.add_row("Presets", res_pre_wrap)
        root.addWidget(cam_sec)

        # --- Frame Range & Numbering ---
        fr_sec = _CollapsibleSection("Frame Range && Numbering", collapsed=False)
        s, e, b, pad = render_mod.get_frame_range()

        fr_row = QtWidgets.QHBoxLayout()
        fr_row.setContentsMargins(0, 0, 0, 0)
        fr_row.setSpacing(6)
        self._start_spin = QtWidgets.QSpinBox()
        self._start_spin.setRange(-100000, 100000)
        self._start_spin.setValue(int(round(s)))
        self._start_spin.valueChanged.connect(self._on_frames_changed)
        self._end_spin = QtWidgets.QSpinBox()
        self._end_spin.setRange(-100000, 100000)
        self._end_spin.setValue(int(round(e)))
        self._end_spin.valueChanged.connect(self._on_frames_changed)
        self._step_spin = QtWidgets.QSpinBox()
        self._step_spin.setRange(1, 1000)
        self._step_spin.setValue(max(1, int(round(b))))
        self._step_spin.valueChanged.connect(self._on_frames_changed)
        fr_row.addWidget(QtWidgets.QLabel("Start:"))
        fr_row.addWidget(self._start_spin, 1)
        fr_row.addWidget(QtWidgets.QLabel("End:"))
        fr_row.addWidget(self._end_spin, 1)
        fr_row.addWidget(QtWidgets.QLabel("By:"))
        fr_row.addWidget(self._step_spin, 1)
        fr_wrap = QtWidgets.QWidget()
        fr_wrap.setLayout(fr_row)
        fr_sec.add_row("Frames", fr_wrap)

        self._pad_spin = QtWidgets.QSpinBox()
        self._pad_spin.setRange(1, 8)
        self._pad_spin.setValue(pad)
        self._pad_spin.setFixedWidth(74)
        self._pad_spin.valueChanged.connect(self._on_frames_changed)
        fr_sec.add_row("Frame Padding", self._pad_spin)

        dev_bar = _DeviceSelectorBar()
        fr_sec.add_row("Compute Device", dev_bar)
        root.addWidget(fr_sec)

        # Action buttons
        act_row = QtWidgets.QHBoxLayout()
        act_row.setSpacing(8)
        cur_btn = QtWidgets.QPushButton("Render Current Frame (RenderView)")
        cur_btn.clicked.connect(self._render_current)
        seq_btn = QtWidgets.QPushButton("Render Sequence to Disk")
        seq_btn.setProperty("accent", "primary")
        seq_btn.clicked.connect(self._render_seq)
        act_row.addWidget(cur_btn, 1)
        act_row.addWidget(seq_btn, 1)
        root.addLayout(act_row)

        self._loading = False
        self._refresh_aov_label()
        self._update_preview()

    def _browse_dir(self):
        picked = cmds.fileDialog2(fileMode=3, caption="Select Output Render Directory", startingDirectory=self._dir_edit.text())
        if picked:
            self._dir_edit.setText(os.path.normpath(picked[0]))

    def _open_aovs(self):
        dlg = show_aov_manager_ui()
        dlg.finished.connect(self._refresh_aov_label)

    def _refresh_aov_label(self):
        aovs = self._render_mod.get_enabled_aovs()
        mode = self._render_mod.get_aov_mode()
        self._aov_info.setText(f"{len(aovs)} pass(es): {', '.join(aovs[:4])}{'...' if len(aovs) > 4 else ''}  ({mode})")

    def _on_prefix_changed(self, text):
        if not self._loading and cmds.objExists("defaultRenderGlobals"):
            try:
                cmds.setAttr("defaultRenderGlobals.imageFilePrefix", text, type="string")
            except Exception:
                pass
        self._update_preview()

    def _on_fmt_changed(self, *_):
        if not self._loading:
            self._render_mod.set_output_format(self._fmt_cb.currentData())
        self._update_preview()

    def _on_cam_changed(self, *_):
        if not self._loading:
            sel_cam = self._cam_cb.currentData()
            for c in cmds.ls(type="camera", long=True) or []:
                try:
                    cmds.setAttr(f"{c}.renderable", c == sel_cam)
                except Exception:
                    pass
        self._update_preview()

    def _set_res(self, w, h):
        self._w_spin.setValue(w)
        self._h_spin.setValue(h)

    def _on_res_changed(self, *_):
        if not self._loading and cmds.objExists("defaultResolution"):
            try:
                w = self._w_spin.value()
                h = self._h_spin.value()
                cmds.setAttr("defaultResolution.width", w)
                cmds.setAttr("defaultResolution.height", h)
                cmds.setAttr("defaultResolution.deviceAspectRatio", float(w) / float(max(1, h)))
            except Exception:
                pass

    def _on_frames_changed(self, *_):
        if not self._loading and cmds.objExists("defaultRenderGlobals"):
            try:
                cmds.setAttr("defaultRenderGlobals.startFrame", self._start_spin.value())
                cmds.setAttr("defaultRenderGlobals.endFrame", self._end_spin.value())
                cmds.setAttr("defaultRenderGlobals.byFrameStep", self._step_spin.value())
                cmds.setAttr("defaultRenderGlobals.extensionPadding", self._pad_spin.value())
            except Exception:
                pass
        self._update_preview()

    def _update_preview(self):
        out_dir = self._dir_edit.text().strip() or self._render_mod.get_output_directory()
        prefix = self._prefix_edit.text().strip() or "cycles_usd_render"
        ext = self._fmt_cb.currentData() or "exr"
        cam = self._cam_cb.currentData()
        s = self._start_spin.value()
        pad = self._pad_spin.value()
        sample_path = self._render_mod.build_frame_output_path(
            out_dir, prefix, s, pad, ext, camera_name=cam, animated=True
        )
        self._preview_lbl.setText(sample_path)

    def _render_current(self):
        self._refresh_aov_label()
        self._render_mod.render_current_frame(
            camera=self._cam_cb.currentData(),
            width=self._w_spin.value(),
            height=self._h_spin.value(),
            show_in_renderview=True,
        )

    def _render_seq(self):
        self._refresh_aov_label()
        self._render_mod.render_sequence(
            start_frame=self._start_spin.value(),
            end_frame=self._end_spin.value(),
            by_frame=self._step_spin.value(),
            camera=self._cam_cb.currentData(),
            width=self._w_spin.value(),
            height=self._h_spin.value(),
            output_dir=self._dir_edit.text().strip() or None,
            prefix=self._prefix_edit.text().strip() or None,
            ext=self._fmt_cb.currentData(),
            padding=self._pad_spin.value(),
        )

    def closeEvent(self, event):
        _OPEN_WINDOWS.pop(SEQ_WIN_NAME, None)
        super().closeEvent(event)


def show_render_sequence_ui():
    """Open the Cycles USD Production Render & Animation Sequence dialog."""
    _close_existing(SEQ_WIN_NAME)
    dlg = CyclesRenderSequenceDialog(parent=_maya_main_window())
    _OPEN_WINDOWS[SEQ_WIN_NAME] = dlg
    dlg.show()
    dlg.raise_()
    return dlg


# ---------------------------------------------------------------------------
# HDRI Dome Light Controls Dialog
# ---------------------------------------------------------------------------

class CyclesHdriDialog(QtWidgets.QDialog):
    """Interactive PySide6 controls for UsdLuxDomeLight HDRI & World Light switching."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName(HDRI_WIN_NAME)
        self.setWindowTitle("Cycles HDRI Dome Light Controls")
        self.setMinimumWidth(460)
        self.setStyleSheet(_STUDIO_QSS)
        self._loading = True

        state = tools.read_hdri_dome_state()

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        # World light toggle card
        world_sec = _CollapsibleSection("Active World Light", collapsed=False)
        w_row = QtWidgets.QHBoxLayout()
        w_row.setContentsMargins(0, 0, 0, 0)
        w_row.setSpacing(6)
        use_hdri_btn = QtWidgets.QPushButton("Use HDRI Dome Light")
        use_hdri_btn.clicked.connect(lambda: tools.switch_world_light("hdri"))
        use_sky_btn = QtWidgets.QPushButton("Use Physical Sky")
        use_sky_btn.clicked.connect(lambda: tools.switch_world_light("sky"))
        w_row.addWidget(use_hdri_btn, 1)
        w_row.addWidget(use_sky_btn, 1)
        w_wrap = QtWidgets.QWidget()
        w_wrap.setLayout(w_row)
        world_sec.add_row("World Source", w_wrap)
        root.addWidget(world_sec)

        # HDRI parameters card
        hdri_sec = _CollapsibleSection("HDRI Dome Parameters", collapsed=False)

        file_row = QtWidgets.QHBoxLayout()
        file_row.setContentsMargins(0, 0, 0, 0)
        file_row.setSpacing(6)
        self._file_edit = QtWidgets.QLineEdit(state["file_path"])
        self._file_edit.setPlaceholderText("Select an .exr or .hdr environment map...")
        self._file_edit.setStyleSheet("QLineEdit { background: #26282C; color: #EAECEF; border: 1px solid #525761; border-radius: 4px; padding: 4px 6px; }")
        self._file_edit.editingFinished.connect(self._apply)
        browse_btn = QtWidgets.QPushButton("Browse...")
        browse_btn.clicked.connect(self._browse_hdri)
        file_row.addWidget(self._file_edit, 1)
        file_row.addWidget(browse_btn)
        file_wrap = QtWidgets.QWidget()
        file_wrap.setLayout(file_row)
        hdri_sec.add_row("HDRI Map", file_wrap)

        self._rot_ctrl = _FloatSliderControl(0.0, 360.0, -360.0, 720.0, state["rotation_y"], 1, lambda *_: self._apply(), live_drag=True)
        hdri_sec.add_row("Rotation Y (deg)", self._rot_ctrl)

        self._exp_ctrl = _FloatSliderControl(-8.0, 8.0, -20.0, 20.0, state["exposure"], 2, lambda *_: self._apply(), live_drag=True)
        hdri_sec.add_row("Exposure (EV)", self._exp_ctrl)

        self._int_ctrl = _FloatSliderControl(0.0, 5.0, 0.0, 1000.0, state["intensity"], 2, lambda *_: self._apply(), live_drag=True)
        hdri_sec.add_row("Intensity", self._int_ctrl)

        self._vis_cb = QtWidgets.QCheckBox("Dome Light Visible / Enabled")
        self._vis_cb.setChecked(bool(state["visible"]))
        self._vis_cb.toggled.connect(self._apply)
        hdri_sec.add_row("Enabled", self._vis_cb)

        root.addWidget(hdri_sec)
        self._loading = False

    def _browse_hdri(self):
        picked = cmds.fileDialog2(
            fileMode=1,
            caption="Select HDRI / EXR Environment Map",
            fileFilter="HDR Images (*.exr *.hdr *.tx *.png *.jpg);;All Files (*.*)",
        )
        if picked:
            self._file_edit.setText(picked[0])
            self._apply()
            tools.switch_world_light("hdri")

    def _apply(self, *_):
        if self._loading:
            return
        tools.update_hdri_dome(
            file_path=self._file_edit.text().strip(),
            intensity=self._int_ctrl.value(),
            exposure=self._exp_ctrl.value(),
            rotation_y=self._rot_ctrl.value(),
            visible=self._vis_cb.isChecked(),
        )

    def closeEvent(self, event):
        _OPEN_WINDOWS.pop(HDRI_WIN_NAME, None)
        super().closeEvent(event)


def show_hdri_ui():
    """Open the Cycles HDRI Dome Light Controls dialog."""
    _close_existing(HDRI_WIN_NAME)
    dlg = CyclesHdriDialog(parent=_maya_main_window())
    _OPEN_WINDOWS[HDRI_WIN_NAME] = dlg
    dlg.show()
    dlg.raise_()
    return dlg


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

    cmds.menuItem(divider=True, dividerLabel="Production Render (Cycles USD)")
    cmds.menuItem(
        label="Render Current Frame (RenderView)",
        annotation="Render current frame offscreen at Render Settings resolution and camera into Maya RenderView",
        command=lambda *_: __import__("cycles_maya_render").render_current_frame(),
    )
    cmds.menuItem(
        label="Render Sequence / Animation...",
        annotation="Configure output filename, frame range, camera, resolution, and render sequence to disk",
        command=lambda *_: show_render_sequence_ui(),
    )
    cmds.menuItem(
        label="AOV Manager (Multi-Layer EXR)...",
        annotation="Enable/disable Cycles AOV passes and choose Multi-Layer OpenEXR or Separate Files",
        command=lambda *_: show_aov_manager_ui(),
    )
    cmds.menuItem(
        label="Maya Render Settings (Cycles USD)...",
        annotation="Select Cycles USD as current renderer and open Maya's native Render Settings window",
        command=lambda *_: _open_maya_rs(),
    )

    cmds.menuItem(divider=True, dividerLabel="Viewport && Live Controls")
    cmds.menuItem(
        label="Live Render Monitor && AOV Bar...",
        annotation="Open floating Cycles progress bar, stats HUD, AOV switcher, and snapshot controls",
        command=lambda *_: show_monitor_ui(),
    )
    cmds.menuItem(
        label="Cycles USD Render Settings...",
        annotation="Open Cycles Sampling, Denoising, Light Paths, and Clamping controls",
        command=lambda *_: show_render_settings_ui(),
    )
    cmds.menuItem(
        label="Save Viewport Snapshot (EXR / PNG)...",
        annotation="Save current Cycles viewport buffer directly to 32-bit EXR or 8-bit PNG/JPG",
        command=lambda *_: tools.save_snapshot(),
    )
    cmds.menuItem(
        label="Export Enabled AOVs from Viewport...",
        annotation="Export all enabled AOVs from the active viewport as Multi-Layer EXR or Separate Files",
        command=lambda *_: tools.export_viewport_aovs(),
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

    cmds.menuItem(divider=True, dividerLabel="Lights")
    cmds.menuItem(
        label="Physical Sky && Sun Controls...",
        annotation="Find or create CyclesPhysicalSky UsdLuxDomeLight and open controls",
        command=lambda *_: show_sky_ui(),
    )
    cmds.menuItem(
        label="HDRI Dome Light Controls...",
        annotation="Manage HDRI map, Y rotation, exposure, intensity, and switch between HDRI and Physical Sky",
        command=lambda *_: show_hdri_ui(),
    )
    cmds.menuItem(
        label="Create HDRI Dome Light...",
        annotation="Browse for an EXR/HDR image and create a UsdLuxDomeLight",
        command=lambda *_: (tools.create_hdri_dome_light(), show_hdri_ui()),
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
    cmds.menuItem(label="OptiX + CPU (Hybrid)", parent=dev_sub, command=lambda *_: tools.set_device("OPTIX+CPU"))
    cmds.menuItem(label="CUDA (GPU)", parent=dev_sub, command=lambda *_: tools.set_device("CUDA"))
    cmds.menuItem(label="CUDA + CPU (Hybrid)", parent=dev_sub, command=lambda *_: tools.set_device("CUDA+CPU"))
    cmds.menuItem(label="CPU", parent=dev_sub, command=lambda *_: tools.set_device("CPU"))
    cmds.setParent(menu, menu=True)

    cmds.menuItem(divider=True)
    cmds.menuItem(
        label="Rebuild Cycles Shelf",
        annotation="Recreate the Cycles shelf tab with custom icons and buttons",
        command=lambda *_: install_shelf(rebuild=True),
    )

    return menu


# ---------------------------------------------------------------------------
# Maya Shelf (Custom Icons from maya/icons/)
# ---------------------------------------------------------------------------

SHELF_BUTTONS = [
    (
        "Cycles",
        "Toggle active viewport between Hydra Cycles and Viewport 2.0",
        "cycles_toggle.png",
        "import cycles_maya_tools; cycles_maya_tools.toggle_cycles_viewport()",
    ),
    (
        "Render",
        "Render Current Frame offscreen with Cycles USD into Maya RenderView",
        "cycles_renderview.png",
        "import cycles_maya_render; cycles_maya_render.render_current_frame()",
    ),
    (
        "Sequence",
        "Open Cycles USD Production Render & Animation Sequence dialog",
        "cycles_sequence.png",
        "import cycles_maya_ui; cycles_maya_ui.show_render_sequence_ui()",
    ),
    (
        "AOVs",
        "Open Cycles USD AOV Manager (Multi-Layer EXR / Separate Files)",
        "cycles_aovs.png",
        "import cycles_maya_ui; cycles_maya_ui.show_aov_manager_ui()",
    ),
    (
        "Monitor",
        "Open Cycles Live Render Monitor, Progress HUD & AOV Bar",
        "cycles_monitor.png",
        "import cycles_maya_ui; cycles_maya_ui.show_monitor_ui()",
    ),
    (
        "Snap",
        "Save Cycles Render Snapshot (32-bit EXR or 8-bit PNG/JPG)",
        "cycles_snap.png",
        "import cycles_maya_tools; cycles_maya_tools.save_snapshot()",
    ),
    (
        "Pause",
        "Pause / Resume active Cycles viewport render",
        "cycles_pause.png",
        "import cycles_maya_tools; cycles_maya_tools.toggle_pause()",
    ),
    (
        "Settings",
        "Open Cycles Render Settings (AOVs, Samples, Denoiser, Bounces, Clamping)",
        "cycles_settings.png",
        "import cycles_maya_ui; cycles_maya_ui.show_render_settings_ui()",
    ),
    (
        "Sky UI",
        "Open Cycles Physical Sky & Sun Controls (preserves existing sky)",
        "cycles_sky_ui.png",
        "import cycles_maya_ui; cycles_maya_ui.show_sky_ui()",
    ),
    (
        "+Sky",
        "Create or open Cycles Physical Sky (Nishita DomeLight)",
        "cycles_add_sky.png",
        "import cycles_maya_ui; cycles_maya_ui.show_sky_ui()",
    ),
    (
        "+HDRI",
        "Create USD DomeLight with an HDRI / EXR map",
        "cycles_add_hdri.png",
        "import cycles_maya_tools; cycles_maya_tools.create_hdri_dome_light()",
    ),
    (
        "+Area",
        "Create USD RectLight (Area Light)",
        "cycles_add_area.png",
        "import cycles_maya_tools; cycles_maya_tools.create_rect_light()",
    ),
    (
        "+Sphere",
        "Create USD SphereLight",
        "cycles_add_sphere.png",
        "import cycles_maya_tools; cycles_maya_tools.create_sphere_light()",
    ),
    (
        "Denoise",
        "Toggle Cycles Denoiser On/Off",
        "cycles_denoise.png",
        "import cycles_maya_tools; cycles_maya_tools.toggle_denoiser()",
    ),
    (
        "OptiX",
        "Switch Cycles Compute Device to OptiX (GPU)",
        "cycles_optix.png",
        "import cycles_maya_tools; cycles_maya_tools.set_device('OPTIX')",
    ),
    (
        "CPU",
        "Switch Cycles Compute Device to CPU",
        "cycles_cpu.png",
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
        children = cmds.shelfLayout(SHELF_NAME, q=True, childArray=True) or []
        for child in children:
            cmds.deleteUI(child)
        shelf = SHELF_NAME
    else:
        shelf = cmds.shelfLayout(SHELF_NAME, parent=shelf_top)

    for label, ann, icon_file, cmd in SHELF_BUTTONS:
        cmds.shelfButton(
            parent=shelf,
            label=label,
            imageOverlayLabel="",
            annotation=ann,
            image1=tools.get_icon_path(icon_file),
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
