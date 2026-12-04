"""Quiet studio palette shared by Qt controls and the embedded 3D work surface."""

from string import Template

COLORS = {
    "canvas": "#F3F6FA",
    "surface": "#FFFFFF",
    "surface_soft": "#F7F9FC",
    "text": "#172033",
    "muted": "#667085",
    "border": "#DCE3EC",
    "control_border": "#AEBCCB",
    "action": "#285D8F",
    "action_hover": "#1F4C76",
    "step": "#E8F0F8",
    "disabled": "#7A8695",
    "danger": "#B42318",
    "warning": "#B54708",
    "success": "#087A55",
    "scene_top": "#F6F7F8",
    "scene_bottom": "#DDE3E8",
    "grid": "#B5BFC8",
    "axis_x": "#9C5553",
    "axis_y": "#4B7565",
    "axis_z": "#486B92",
    "body": "#416D96",
    "left_hand": "#9A6651",
    "right_hand": "#397A73",
    "selection": "#C47B16",
}

STYLE = Template("""
QWidget { color: ${text}; font-family: "Segoe UI", "Microsoft YaHei UI", sans-serif;
          font-size: 13px; }
QMainWindow { background: ${canvas}; }
QDialog { background: ${surface}; }
QWidget#appCanvas { background: ${canvas}; }
QLabel { background: transparent; }
QLabel#eyebrow { color: ${action}; font-size: 11px; font-weight: 700; }
QLabel#heading { font-size: 28px; font-weight: 700; }
QLabel#subtitle { color: ${muted}; font-size: 13px; }
QLabel#muted { color: ${muted}; font-size: 12px; }
QLabel#sectionTitle { font-size: 16px; font-weight: 700; }
QLabel#sectionDescription { color: ${muted}; font-size: 12px; }
QFrame#inputPanel, QFrame#displayPanel {
    background: ${surface}; border: 1px solid ${border}; border-radius: 16px;
}
QFrame#workflowBar {
    background: ${surface}; border: 1px solid ${border}; border-radius: 12px;
}
QLabel#workflowNumber {
    background: #EDF1F5; color: ${muted}; border: 1px solid ${border};
    border-radius: 14px; font-size: 12px; font-weight: 700;
}
QLabel#workflowNumber[stage="current"] {
    background: ${action}; color: white; border-color: ${action};
}
QLabel#workflowNumber[stage="complete"] {
    background: #E7F6F0; color: ${success}; border-color: #A9D8C7;
}
QLabel#workflowTitle { color: ${muted}; font-size: 12px; font-weight: 600; }
QLabel#workflowTitle[stage="current"] { color: ${text}; font-weight: 700; }
QLabel#workflowTitle[stage="complete"] { color: ${success}; }
QFrame#workflowConnector { background: ${border}; max-height: 2px; }
QFrame#workflowConnector[stage="complete"] { background: #71B69F; }
QLabel#sectionBadge {
    background: ${step}; color: ${action}; border: 1px solid #C9D9E8;
    border-radius: 8px; padding: 6px 9px; font-size: 12px; font-weight: 700;
}
QLabel#imagePreview { background: ${surface_soft}; border: 1px solid ${border};
    border-radius: 10px; color: ${muted}; }
QWidget#editorPanel { background: ${surface_soft}; }
QWidget#editControls { background: transparent; }
QScrollArea#editorScroll { border: 1px solid ${border}; border-radius: 10px;
    background: ${surface_soft}; }
QScrollArea#inputScroll { border: none; background: transparent; }
QLineEdit, QComboBox, QDoubleSpinBox {
    background: ${surface}; border: 1px solid ${control_border};
    border-radius: 7px; padding: 8px 9px; min-height: 20px;
    selection-background-color: ${action}; selection-color: white;
}
QComboBox { padding-right: 24px; }
QDoubleSpinBox { padding: 5px 8px; }
QComboBox QAbstractItemView { background: ${surface}; color: ${text};
    selection-background-color: ${step}; selection-color: ${text}; }
QPushButton { background: ${surface}; border: 1px solid ${control_border};
    border-radius: 8px; padding: 9px 13px; font-weight: 600; min-height: 20px; }
QPushButton:hover { background: ${surface_soft}; border-color: ${action}; }
QPushButton:pressed { background: ${step}; }
QPushButton#quietButton { color: ${muted}; border-color: ${border}; }
QPushButton#coordinateStep { padding: 0; min-height: 0; font-size: 16px;
    font-weight: 400; border-radius: 6px; }
QPushButton#primaryButton { background: ${action}; color: white;
    border-color: ${action}; padding: 11px 16px; min-height: 22px; }
QPushButton#primaryButton:hover { background: ${action_hover}; }
QPushButton#primaryButton:pressed { background: #293E51; }
QPushButton:disabled, QPushButton#primaryButton:disabled,
QLineEdit:disabled, QComboBox:disabled, QDoubleSpinBox:disabled {
    background: #ECEFF1; color: ${disabled}; border-color: ${border};
}
QFrame#modeSwitch { background: #E8ECEF; border: 1px solid ${border}; border-radius: 9px; }
QPushButton#modeButton { background: transparent; border: 1px solid transparent;
    border-radius: 6px; padding: 7px 5px; color: ${muted}; }
QPushButton#modeButton:hover { background: #DDE3E8; color: ${text}; }
QPushButton#modeButton:checked { background: ${surface}; color: ${action_hover};
    border-color: ${control_border}; }
QPushButton#modeButton:disabled { color: ${disabled}; }
QPushButton#modeButton:checked:disabled { background: #F7F8F9; border-color: #C5CCD2; }
QPushButton:focus, QPushButton#modeButton:focus, QPushButton#primaryButton:focus,
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus {
    border: 1px solid #416F9A;
}
QSlider::groove:horizontal { background: #CCD4DC; height: 4px; border-radius: 2px; }
QSlider::handle:horizontal { background: ${action}; border: 2px solid white;
    width: 14px; height: 14px; margin: -7px 0; border-radius: 9px; }
QSlider::handle:horizontal:hover, QSlider::handle:horizontal:focus { background: #294D70; }
QSlider::handle:horizontal:disabled { background: #8B969F; }
QLabel#errorLabel { color: ${danger}; font-size: 12px; }
QFrame#resultSummary, QFrame#finalActionPanel, QFrame#statusPanel {
    background: ${surface_soft}; border: 1px solid ${border}; border-radius: 10px;
}
QLabel#componentChip {
    background: #EEF2F6; color: ${muted}; border: 1px solid ${border};
    border-radius: 8px; padding: 7px 9px; font-size: 12px; font-weight: 600;
}
QLabel#componentChip[tone="success"] {
    background: #EAF7F2; color: ${success}; border-color: #B7DFCF;
}
QLabel#componentChip[tone="warning"] {
    background: #FFF4E5; color: ${warning}; border-color: #F2C98E;
}
QLabel#componentChip[tone="danger"] {
    background: #FFF0EE; color: ${danger}; border-color: #F2B8B2;
}
QFrame#statusPanel[tone="neutral"] { background: ${surface}; }
QFrame#statusPanel[tone="info"] { background: #EDF5FC; border-color: #BDD4E8; }
QFrame#statusPanel[tone="success"] { background: #ECF8F3; border-color: #B5DECF; }
QFrame#statusPanel[tone="warning"] { background: #FFF6E8; border-color: #EBCB98; }
QFrame#statusPanel[tone="danger"] { background: #FFF1F0; border-color: #EDB9B4; }
QLabel#statusIcon { font-size: 17px; font-weight: 700; min-width: 24px; }
QLabel#statusIcon[tone="info"] { color: ${action}; }
QLabel#statusIcon[tone="success"] { color: ${success}; }
QLabel#statusIcon[tone="warning"] { color: ${warning}; }
QLabel#statusIcon[tone="danger"] { color: ${danger}; }
QLabel#outputPath { color: ${muted}; font-size: 12px; }
QProgressBar { border: none; background: #E1E6EA; border-radius: 2px; }
QProgressBar::chunk { background: ${action}; }
QSplitter::handle { background: transparent; width: 14px; }
QScrollBar:vertical { background: #EFF2F4; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: #B7C0C8; border-radius: 5px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: #EFF2F4; }
QToolTip { background: ${surface}; color: ${text}; border: 1px solid ${border}; }
""").substitute(COLORS)
