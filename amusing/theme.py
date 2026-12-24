"""Colors, typography and global stylesheet for amusing."""

from PySide6.QtGui import QColor, QFontDatabase

# -- palette -----------------------------------------------------------------
BASE = {
    "BG": "#050509",
    "SECONDARY": "#090A14",
    "PANEL": "#0D0D1A",
    "PANEL_ALT": "#111426",
    "BORDER": "#1D2038",
    "BORDER_SOFT": "#14162A",
    "TEXT": "#E8E8F0",
    "MUTED": "#85869D",
    "FAINT": "#5D6180",
    "ERROR": "#FF607C",
    "CHROME": "#222647",
    "CHROME_STRONG": "#2A2E4A",
    "LINE": "#1C2040",
}

BG = BASE["BG"]
SECONDARY = BASE["SECONDARY"]
PANEL = BASE["PANEL"]
PANEL_ALT = BASE["PANEL_ALT"]
BORDER = BASE["BORDER"]
BORDER_SOFT = BASE["BORDER_SOFT"]
TEXT = BASE["TEXT"]
MUTED = BASE["MUTED"]
FAINT = BASE["FAINT"]
ERROR = BASE["ERROR"]

BLUE = "#426BFF"
INDIGO = "#4936B8"
VIOLET = "#874BFF"

DEFAULT_ACCENT = BLUE
ACCENT = DEFAULT_ACCENT
ACCENT_DIM = "#1D2F72"
ACCENT_HOVER = "#6A8BFF"
ACCENT_PRESSED = "#3458DC"
ACCENT_TINT = "#080B1B"
ACCENT_SELECTION = "#101638"
ON_ACCENT = "#F5F7FF"

VIOLET_HOVER = "#A173FF"
VIOLET_DIM = "#35206E"
VIOLET_TINT = "#120B24"

# Theme-tinted chrome/surface colors (updated by set_accent).
CHROME = BASE["CHROME"]
CHROME_STRONG = BASE["CHROME_STRONG"]
LINE = BASE["LINE"]

# Extra surfaces (defaults match original blue theme; themed per preset).
SIDEBAR_BG = "#080914"
SURFACE = "#0A0C1B"
SURFACE_HOVER = "#11152C"
SURFACE_RAISED = "#10132A"
HEADER_BG = "#070914"
ROW_HOVER = "#0A0D1D"
ROW_ALT = "#070811"
SELECTION_BG = "#121739"
EMPTY_ICON = "#2B3060"
TEXT_DIM = "#AEB2CE"
TEXT_SUBTLE = "#C4C8E0"

# Named accent presets shown in Settings.
ACCENT_PRESETS = [
    ("BLUE", "#426BFF"),
    ("BLACK & WHITE", "#E6E6E6"),
    ("BLACK & PINK", "#FF4FA3"),
]

# Secondary/surface colors per preset accent (keeps UI coherent for named themes).
ACCENT_FAMILIES = {
    "#426BFF": {
        "indigo": "#4936B8",
        "violet": "#874BFF",
        "bg": "#050509",
        "secondary": "#090A14",
        "panel": "#0D0D1A",
        "panel_alt": "#111426",
        "border": "#1D2038",
        "border_soft": "#14162A",
        "chrome": "#222647",
        "chrome_strong": "#262A4C",
        "muted": "#85869D",
        "faint": "#5D6180",
        "text": "#E8E8F0",
        "sidebar_bg": "#080914",
        "surface": "#0A0C1B",
        "surface_hover": "#11152C",
        "surface_raised": "#10132A",
        "header_bg": "#070914",
        "row_hover": "#0A0D1D",
        "row_alt": "#070811",
        "selection_bg": "#1C2030",
        "empty_icon": "#2B3060",
        "text_dim": "#AEB2CE",
        "text_subtle": "#C4C8E0",
    },
    "#E6E6E6": {
        "indigo": "#B8B8B8",
        "violet": "#8E8E8E",
        "bg": "#050505",
        "secondary": "#0A0A0A",
        "panel": "#101010",
        "panel_alt": "#161616",
        "border": "#2A2A2A",
        "border_soft": "#1C1C1C",
        "chrome": "#343434",
        "chrome_strong": "#3E3E3E",
        "muted": "#A0A0A0",
        "faint": "#707070",
        "text": "#F0F0F0",
        "sidebar_bg": "#080808",
        "surface": "#0E0E0E",
        "surface_hover": "#181818",
        "surface_raised": "#141414",
        "header_bg": "#080808",
        "row_hover": "#121212",
        "row_alt": "#0B0B0B",
        "selection_bg": "#242424",
        "empty_icon": "#3A3A3A",
        "text_dim": "#BEBEBE",
        "text_subtle": "#D0D0D0",
    },
    "#FF4FA3": {
        "indigo": "#D94B8C",
        "violet": "#FF87C2",
        "bg": "#090507",
        "secondary": "#120A0F",
        "panel": "#160D12",
        "panel_alt": "#1D1118",
        "border": "#3A1D2D",
        "border_soft": "#2A1521",
        "chrome": "#4A2438",
        "chrome_strong": "#5A2A44",
        "muted": "#C29AAA",
        "faint": "#8A6778",
        "text": "#F5EDF1",
        "sidebar_bg": "#10090D",
        "surface": "#160D12",
        "surface_hover": "#211018",
        "surface_raised": "#1B0F16",
        "header_bg": "#10090D",
        "row_hover": "#1A0F15",
        "row_alt": "#120B10",
        "selection_bg": "#2A1C24",
        "empty_icon": "#5A3248",
        "text_dim": "#E2BFD0",
        "text_subtle": "#EBC9D9",
    },
}

MONO_STACK = (
    "JetBrains Mono",
    "IBM Plex Mono",
    "Space Mono",
    "Noto Sans Mono",
    "DejaVu Sans Mono",
    "Liberation Mono",
)

FONT_FAMILY = "Noto Sans Mono"


def init_font() -> str:
    """Pick the best installed monospace family once a QApplication exists."""
    global FONT_FAMILY, STYLESHEET
    available = set(QFontDatabase.families())
    for family in MONO_STACK:
        if family in available:
            FONT_FAMILY = family
            break
    STYLESHEET = _build_stylesheet()
    return FONT_FAMILY


def _build_stylesheet() -> str:
    return f"""
QWidget {{
    background: transparent;
    color: {TEXT};
    font-family: "{FONT_FAMILY}";
    font-size: 12px;
}}

QMainWindow, QDialog {{
    background: {BG};
}}

QLabel {{
    background: transparent;
}}

QWidget#cardRow {{
    background: transparent;
}}

QScrollArea#sidebarScroll, QWidget#sidebarViewport, QWidget#sidebarBody {{
    background: transparent;
}}

QWidget#playerSection {{
    background: transparent;
}}

/* -- typography ---------------------------------------------------------- */
QLabel#wordmark {{
    font-size: 17px;
    font-weight: 700;
    letter-spacing: 5px;
    color: {TEXT};
}}

QLabel#brandSub {{
    font-size: 9px;
    letter-spacing: 2px;
    color: {FAINT};
}}

QLabel#eyebrow {{
    font-size: 9px;
    font-weight: 600;
    letter-spacing: 2px;
    color: {ACCENT};
}}

QLabel#headerMeta {{
    font-size: 9px;
    letter-spacing: 1px;
    color: {MUTED};
}}

QLabel#title {{
    font-size: 31px;
    font-weight: 600;
    letter-spacing: 1px;
    color: {TEXT};
}}

QLabel#artist {{
    font-size: 13px;
    color: {MUTED};
}}

QLabel#album {{
    font-size: 11px;
    color: {FAINT};
}}

QLabel#dialogTitle {{
    font-size: 15px;
    font-weight: 600;
    letter-spacing: 2px;
    color: {TEXT};
}}

QLabel#pageTitle {{
    font-size: 32px;
    font-weight: 600;
    letter-spacing: 2px;
    color: {TEXT};
}}

QLabel#pageSubtitle {{
    font-size: 10px;
    letter-spacing: 1px;
    color: {MUTED};
}}

QLabel#pageNote {{
    font-size: 10px;
    letter-spacing: 1px;
    color: {ACCENT};
}}
QLabel#pageNote[error="true"] {{
    color: {ERROR};
}}

QLabel#emptyIcon {{
    font-size: 32px;
    color: {FAINT};
}}

QLabel#emptyTitle {{
    font-size: 14px;
    font-weight: 600;
    letter-spacing: 2px;
    color: {TEXT_DIM};
}}

QLabel#emptyBody {{
    font-size: 11px;
    color: {MUTED};
}}

QLabel#playerTitle {{
    font-size: 14px;
    font-weight: 600;
    color: {TEXT};
}}

QLabel#playerArtist {{
    font-size: 10px;
    letter-spacing: 1px;
    color: {MUTED};
}}

QLabel#playerEyebrow {{
    font-size: 9px;
    font-weight: 600;
    letter-spacing: 2px;
    color: {ACCENT};
}}

QLabel#volumeLabel {{
    font-size: 9px;
    letter-spacing: 2px;
    color: {FAINT};
}}

QLabel#cardTitle {{
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 2px;
    color: {TEXT};
}}

QLabel#cardBody {{
    font-size: 11px;
    color: {MUTED};
}}

QLabel#sourcePath {{
    font-size: 11px;
    color: {TEXT_SUBTLE};
}}

QLabel#sectionTitle {{
    font-size: 9px;
    font-weight: 600;
    letter-spacing: 2px;
    color: {FAINT};
}}

QLabel#sidebarEmpty {{
    font-size: 9px;
    letter-spacing: 1px;
    color: {FAINT};
    padding-left: 10px;
}}

QLabel#metaKey {{
    font-size: 10px;
    letter-spacing: 1px;
    color: {FAINT};
}}

QLabel#metaValue {{
    font-size: 11px;
    color: {TEXT_SUBTLE};
}}

QLabel#time {{
    font-size: 10px;
    letter-spacing: 0.5px;
    color: {MUTED};
}}

QLabel#small {{
    font-size: 9px;
    letter-spacing: 2px;
    color: {FAINT};
}}

QLabel#status {{
    font-size: 10px;
    color: {ERROR};
}}

/* -- buttons ------------------------------------------------------------- */
QPushButton#ghost {{
    background: transparent;
    border: 1px solid {BORDER};
    padding: 7px 16px;
    color: {TEXT_SUBTLE};
    font-size: 10px;
    letter-spacing: 1px;
}}
QPushButton#ghost:hover {{
    background: {SURFACE};
    border-color: {ACCENT_DIM};
    color: {TEXT};
}}
QPushButton#ghost:pressed {{
    background: {SURFACE_HOVER};
}}
QPushButton#ghost:disabled {{
    color: {FAINT};
    border-color: {BORDER};
}}
QPushButton#ghost:hover:disabled {{
    background: transparent;
    border-color: {BORDER};
}}

QPushButton#ghostSmall {{
    background: transparent;
    border: 1px solid {BORDER};
    padding: 6px 13px;
    color: {TEXT_DIM};
    font-size: 10px;
    letter-spacing: 1px;
}}
QPushButton#ghostSmall:hover {{
    background: {SURFACE};
    border-color: {ACCENT_DIM};
    color: {TEXT};
}}
QPushButton#ghostSmall:disabled {{
    color: {FAINT};
    border-color: {BORDER};
}}

QPushButton#ghostIcon {{
    background: transparent;
    border: 1px solid {BORDER};
    padding: 0;
    color: {MUTED};
    font-size: 14px;
}}
QPushButton#ghostIcon:hover {{
    background: {SURFACE};
    border-color: {BORDER};
    color: {ERROR};
}}

QPushButton#primary {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {ACCENT}, stop:1 {INDIGO});
    border: 1px solid {ACCENT_HOVER};
    padding: 8px 20px;
    color: {ON_ACCENT};
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1px;
}}
QPushButton#primary:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {ACCENT_HOVER}, stop:1 {VIOLET});
}}
QPushButton#primary:pressed {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {ACCENT_PRESSED}, stop:1 {VIOLET_DIM});
}}
QPushButton#primary:disabled {{
    background: {SURFACE_HOVER};
    border-color: {CHROME_STRONG};
    color: {FAINT};
}}

QPushButton#playAll {{
    background: {ACCENT_TINT};
    border: 1px solid {ACCENT_DIM};
    padding: 7px 15px;
    color: {TEXT};
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 1.2px;
}}
QPushButton#playAll:hover {{
    background: {ACCENT_SELECTION};
    border-color: {ACCENT};
    color: {ON_ACCENT};
}}
QPushButton#playAll:pressed {{
    background: {ACCENT_DIM};
}}
QPushButton#playAll:disabled {{
    background: transparent;
    border-color: {BORDER};
    color: {FAINT};
}}

QPushButton {{
    background: {SURFACE};
    border: 1px solid {CHROME};
    padding: 6px 14px;
    color: {TEXT};
    font-size: 11px;
}}
QPushButton:hover {{
    background: {SURFACE_RAISED};
    border-color: {CHROME_STRONG};
}}
QPushButton:pressed {{
    background: {SURFACE_RAISED};
}}
QPushButton:disabled {{
    color: {FAINT};
}}
QPushButton:focus {{
    border-color: {ACCENT};
}}
QPushButton#ghost:focus, QPushButton#ghostSmall:focus, QPushButton#ghostIcon:focus,
QPushButton#primary:focus, QPushButton#playAll:focus {{
    border-color: {ACCENT};
}}

QPushButton#nav {{
    background: transparent;
    border: none;
    border-left: 2px solid transparent;
    color: {TEXT_DIM};
    text-align: left;
    padding: 9px 12px;
    font-size: 10px;
    letter-spacing: 1px;
}}
QPushButton#nav:hover {{
    background: {SURFACE};
    color: {TEXT};
}}
QPushButton#nav:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ACCENT_TINT}, stop:1 transparent);
    border-left: 2px solid {ACCENT};
    color: {TEXT};
    font-weight: 600;
}}

QToolButton#plus {{
    background: transparent;
    border: none;
    color: {MUTED};
    font-size: 14px;
}}
QToolButton#plus:hover {{
    background: {SURFACE_RAISED};
    color: {ACCENT};
}}
QToolButton#plus::menu-indicator {{
    image: none;
    width: 0;
}}

QToolButton#compactPlus {{
    background: {SURFACE};
    border: 1px solid {CHROME};
    color: {MUTED};
    font-size: 20px;
}}
QToolButton#compactPlus:hover {{
    background: {SURFACE_HOVER};
    border-color: {ACCENT_DIM};
    color: {ACCENT};
}}
QToolButton#compactPlus::menu-indicator {{
    image: none;
    width: 0;
}}

QToolButton#link {{
    background: transparent;
    border: none;
    color: {MUTED};
    font-size: 10px;
    padding: 2px 0;
}}
QToolButton#link:hover {{
    color: {ACCENT};
}}
QToolButton#link:checked {{
    color: {ACCENT};
}}

/* -- surfaces ------------------------------------------------------------ */
QTextEdit#tags {{
    background: {HEADER_BG};
    border: 1px solid {BORDER};
    color: {TEXT_SUBTLE};
    padding: 8px;
    selection-background-color: {SELECTION_BG};
    selection-color: {TEXT};
}}

QWidget#sidebar {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {BG}, stop:0.55 {BG}, stop:1 {SECONDARY});
    border-right: 1px solid {BORDER};
}}

QFrame#sidebarDivider {{
    background: {CHROME};
    border: none;
}}

QWidget#playerBar {{
    background: transparent;
    border-top: 1px solid {LINE};
}}

QFrame#card {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {PANEL}, stop:1 {SECONDARY});
    border: 1px solid {BORDER};
}}

QFrame#hairline {{
    background: {CHROME};
    border: none;
}}

/* -- playing next queue --------------------------------------------------- */
QWidget#queuePanel {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {SECONDARY}, stop:1 {BG});
    border-left: 1px solid {BORDER};
}}
QLabel#queueTitle {{
    color: {TEXT};
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1.4px;
}}
QLabel#queueCount {{
    color: {ACCENT};
    font-size: 10px;
    font-weight: 700;
}}
QLabel#queueNowPlaying {{
    color: {TEXT};
    font-size: 10px;
    font-weight: 700;
    padding: 2px 0 2px 0;
}}
QLabel#queueHint {{
    color: {MUTED};
    font-size: 10px;
}}
QListWidget#queueList {{
    background: transparent;
    border: 1px solid {BORDER_SOFT};
    outline: 0;
}}
QListWidget#queueList::item {{
    color: {TEXT_SUBTLE};
    background: {SURFACE};
    border: 1px solid {BORDER_SOFT};
    padding: 8px 8px;
    margin: 0;
}}
QListWidget#queueList::item:selected {{
    background: {SELECTION_BG};
    border-color: {ACCENT_DIM};
    color: {TEXT};
}}
QListWidget#queueList::item:hover {{
    background: {SURFACE_RAISED};
    border-color: {CHROME_STRONG};
}}
QPushButton#queueAction {{
    background: transparent;
    color: {MUTED};
    border: 1px solid {BORDER};
    padding: 4px 8px;
    font-size: 9px;
    font-weight: 700;
    letter-spacing: 0.8px;
}}
QPushButton#queueAction:hover {{
    color: {TEXT};
    border-color: {CHROME_STRONG};
    background: {SURFACE_RAISED};
}}
QPushButton#queueAction:disabled {{
    color: {FAINT};
    border-color: {BORDER_SOFT};
}}
QPushButton#queueAction:checked {{
    color: {ACCENT};
    border-color: {ACCENT_DIM};
    background: {SELECTION_BG};
}}

/* -- tables -------------------------------------------------------------- */
QTableWidget {{
    background: transparent;
    border: none;
    outline: 0;
    selection-background-color: transparent;
    selection-color: {TEXT};
}}
QTableWidget::item {{
    border: none;
    background: transparent;
}}
QTableWidget::item:selected {{
    background: transparent;
    color: {TEXT};
}}
QHeaderView::section {{
    background: {HEADER_BG};
    color: {FAINT};
    border: none;
    border-bottom: 1px solid {BORDER};
    padding: 0 8px;
    font-size: 9px;
    font-weight: 600;
    letter-spacing: 1.6px;
}}
QTableCornerButton::section {{
    background: {HEADER_BG};
    border: none;
    border-bottom: 1px solid {BORDER};
}}

/* -- inputs -------------------------------------------------------------- */
QLineEdit {{
    background: {HEADER_BG};
    border: 1px solid {CHROME};
    padding: 7px 10px;
    color: {TEXT};
    selection-background-color: {SELECTION_BG};
    selection-color: {TEXT};
    font-size: 11px;
}}
QLineEdit:focus {{
    border-color: {ACCENT};
    background: {SURFACE};
}}

QLineEdit#accentHex {{
    background: {HEADER_BG};
    border: 1px solid {CHROME};
    padding: 6px 10px;
    color: {TEXT};
    font-size: 11px;
    letter-spacing: 1px;
}}
QLineEdit#accentHex:focus {{
    border-color: {ACCENT};
}}
QLineEdit#accentHex[invalid="true"] {{
    border-color: {ERROR};
}}

QLineEdit#search {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {SECONDARY}, stop:1 {BG});
    border: 1px solid {CHROME};
    padding: 7px 12px;
    color: {TEXT};
    font-size: 10px;
    letter-spacing: 1px;
}}
QLineEdit#search:focus {{
    border-color: {ACCENT_DIM};
    background: {SURFACE};
}}

QComboBox {{
    background: {SECONDARY};
    border: 1px solid {CHROME};
    padding: 6px 10px;
    color: {TEXT};
    font-size: 11px;
}}
QComboBox:hover {{
    border-color: {CHROME_STRONG};
}}
QComboBox:focus {{
    border-color: {ACCENT};
}}
QComboBox QAbstractItemView {{
    background: {SURFACE};
    border: 1px solid {CHROME_STRONG};
    selection-background-color: {SELECTION_BG};
    selection-color: {TEXT};
    color: {TEXT};
}}

QSpinBox, QDoubleSpinBox {{
    background: {HEADER_BG};
    border: 1px solid {CHROME};
    padding: 3px 6px;
    color: {TEXT};
    font-size: 10px;
}}
QSpinBox:focus, QDoubleSpinBox:focus {{
    border-color: {ACCENT};
}}

QListWidget#picker {{
    background: {HEADER_BG};
    border: 1px solid {BORDER};
    color: {TEXT_SUBTLE};
    padding: 2px;
}}
QListWidget#picker::item {{
    padding: 5px 7px;
}}
QListWidget#picker::item:hover {{
    background: {SURFACE};
}}
QListWidget#picker::item:selected {{
    background: {ACCENT_SELECTION};
    color: {TEXT};
}}
QListWidget#picker::indicator {{
    width: 12px;
    height: 12px;
    border: 1px solid {CHROME_STRONG};
    background: {HEADER_BG};
}}
QListWidget#picker::indicator:hover {{
    border-color: {ACCENT_DIM};
}}
QListWidget#picker::indicator:checked {{
    background: {ACCENT};
    border-color: {ACCENT};
}}

/* -- menus --------------------------------------------------------------- */
QMenu {{
    background: {PANEL};
    color: {TEXT};
    border: 1px solid {CHROME_STRONG};
    padding: 4px;
}}
QMenu::item {{
    padding: 7px 26px 7px 12px;
    border-left: 2px solid transparent;
}}
QMenu::item:selected {{
    background: {ACCENT_SELECTION};
    border-left: 2px solid {ACCENT};
}}
QMenu::item:disabled {{
    color: {FAINT};
}}
QMenu::separator {{
    height: 1px;
    background: {BORDER};
    margin: 4px 6px;
}}

QColorDialog QLabel {{
    font-size: 9px;
    letter-spacing: 1px;
    color: {MUTED};
}}

/* -- sliders ------------------------------------------------------------- */
QSlider::groove:horizontal {{
    height: 2px;
    background: {BORDER};
}}
QSlider::sub-page:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ACCENT_DIM}, stop:1 {VIOLET});
}}
QSlider::handle:horizontal {{
    background: {ACCENT};
    width: 4px;
    height: 14px;
    margin: -6px 0;
}}
QSlider::handle:horizontal:hover {{
    background: {ACCENT_HOVER};
}}

/* -- scrollbars ---------------------------------------------------------- */
QScrollBar:vertical {{
    background: transparent;
    width: 7px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {ACCENT_DIM}, stop:1 {VIOLET_DIM});
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {ACCENT}, stop:1 {VIOLET});
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}

QToolTip {{
    background: {PANEL};
    color: {TEXT};
    border: 1px solid {CHROME_STRONG};
    padding: 5px 8px;
    font-size: 10px;
}}

#toastHost {{
    background: transparent;
}}

#toast {{
    background: {PANEL_ALT};
    border: 1px solid {CHROME_STRONG};
}}

#toastTitle {{
    color: {TEXT};
    font-size: 12px;
    font-weight: 800;
    letter-spacing: 0.5px;
}}

#toastBody {{
    color: {MUTED};
    font-size: 11px;
}}

#toastClose {{
    background: transparent;
    border: 1px solid transparent;
    color: {FAINT};
    padding: 0;
    font-size: 11px;
}}

#toastClose:hover {{
    color: {TEXT};
    border-color: {CHROME_STRONG};
    background: {PANEL};
}}
"""


def _mix(first: str, second: str, ratio: float) -> str:
    """Blend two colors; ratio 0 is first, 1 is second."""
    a = QColor(first)
    b = QColor(second)
    ratio = max(0.0, min(1.0, ratio))
    return QColor(
        round(a.red() * (1 - ratio) + b.red() * ratio),
        round(a.green() * (1 - ratio) + b.green() * ratio),
        round(a.blue() * (1 - ratio) + b.blue() * ratio),
    ).name().upper()


def _luminance(color: str) -> float:
    value = QColor(color)
    return (
        0.2126 * value.redF()
        + 0.7152 * value.greenF()
        + 0.0722 * value.blueF()
    )


def current_family() -> dict:
    family = dict(ACCENT_FAMILIES.get(ACCENT.upper(), {}))
    # Provide derived fallbacks for custom accents.
    if not family:
        family = {
            "indigo": INDIGO,
            "violet": VIOLET,
            "border": BORDER,
            "border_soft": BORDER_SOFT,
            "chrome": _mix(ACCENT, BG, 0.78),
            "chrome_strong": _mix(ACCENT, BG, 0.72),
            "muted": _mix(ACCENT, TEXT, 0.55),
            "faint": _mix(ACCENT, TEXT, 0.72),
            "sidebar_bg": SIDEBAR_BG,
            "surface": SURFACE,
            "surface_hover": SURFACE_HOVER,
            "surface_raised": SURFACE_RAISED,
            "header_bg": HEADER_BG,
            "row_hover": ROW_HOVER,
            "row_alt": ROW_ALT,
            "selection_bg": SELECTION_BG,
            "empty_icon": EMPTY_ICON,
            "text_dim": TEXT_DIM,
            "text_subtle": TEXT_SUBTLE,
        }
    else:
        family.setdefault("chrome", CHROME)
        family.setdefault("chrome_strong", CHROME_STRONG)
        family.setdefault("muted", MUTED)
        family.setdefault("faint", FAINT)
        family.setdefault("sidebar_bg", SIDEBAR_BG)
        family.setdefault("surface", SURFACE)
        family.setdefault("surface_hover", SURFACE_HOVER)
        family.setdefault("surface_raised", SURFACE_RAISED)
        family.setdefault("header_bg", HEADER_BG)
        family.setdefault("row_hover", ROW_HOVER)
        family.setdefault("row_alt", ROW_ALT)
        family.setdefault("selection_bg", SELECTION_BG)
        family.setdefault("empty_icon", EMPTY_ICON)
        family.setdefault("text_dim", TEXT_DIM)
        family.setdefault("text_subtle", TEXT_SUBTLE)
    family["accent"] = ACCENT
    family["bg"] = BG
    family["text"] = TEXT
    family["panel_alt"] = PANEL_ALT
    family["panel"] = PANEL
    family["secondary"] = SECONDARY
    family["border"] = BORDER
    family["border_soft"] = BORDER_SOFT
    return family


def normalize_hex(value: str) -> str | None:
    """Accept #rgb, #rrggbb or a Qt color name and return #RRGGBB."""
    text = str(value).strip()
    if not text:
        return None
    color = QColor(text)
    if not color.isValid():
        return None
    if len(text) in (3, 4) and text.startswith("#"):
        color = QColor(
            f"#{text[1]}{text[1]}{text[2]}{text[2]}{text[3]}{text[3]}"
        )
    return color.name().upper()


def set_accent(value: str) -> str | None:
    """Apply an accent color and rebuild the stylesheet. Returns #RRGGBB."""
    global ACCENT, ACCENT_DIM, ACCENT_HOVER, ACCENT_PRESSED
    global ACCENT_TINT, ACCENT_SELECTION, ON_ACCENT, STYLESHEET
    global INDIGO, VIOLET, VIOLET_HOVER, VIOLET_DIM, VIOLET_TINT
    global BORDER, BORDER_SOFT, MUTED, FAINT, CHROME, CHROME_STRONG, LINE
    global BG, SECONDARY, PANEL, PANEL_ALT, TEXT
    global SIDEBAR_BG, SURFACE, SURFACE_HOVER, SURFACE_RAISED, HEADER_BG
    global ROW_HOVER, ROW_ALT, SELECTION_BG, EMPTY_ICON, TEXT_DIM, TEXT_SUBTLE

    normalized = normalize_hex(value)
    if normalized is None:
        return None
    ACCENT = normalized

    family = ACCENT_FAMILIES.get(ACCENT)
    if family:
        INDIGO = family["indigo"]
        VIOLET = family["violet"]
        BG = family.get("bg", BASE["BG"])
        SECONDARY = family.get("secondary", BASE["SECONDARY"])
        PANEL = family.get("panel", BASE["PANEL"])
        PANEL_ALT = family.get("panel_alt", BASE["PANEL_ALT"])
        TEXT = family.get("text", BASE["TEXT"])
        BORDER = family.get("border", BASE["BORDER"])
        BORDER_SOFT = family.get("border_soft", BASE["BORDER_SOFT"])
        MUTED = family.get("muted", BASE["MUTED"])
        FAINT = family.get("faint", BASE["FAINT"])
        CHROME = family.get("chrome", BASE["CHROME"])
        CHROME_STRONG = family.get("chrome_strong", BASE["CHROME_STRONG"])
        SIDEBAR_BG = family.get("sidebar_bg", SECONDARY)
        SURFACE = family.get("surface", PANEL)
        SURFACE_HOVER = family.get("surface_hover", PANEL_ALT)
        SURFACE_RAISED = family.get("surface_raised", PANEL_ALT)
        HEADER_BG = family.get("header_bg", SECONDARY)
        ROW_HOVER = family.get("row_hover", SECONDARY)
        ROW_ALT = family.get("row_alt", BG)
        SELECTION_BG = family.get("selection_bg", PANEL_ALT)
        EMPTY_ICON = family.get("empty_icon", FAINT)
        TEXT_DIM = family.get("text_dim", MUTED)
        TEXT_SUBTLE = family.get("text_subtle", TEXT)
    else:
        # Generic fallback: keep base neutrals, tint borders/chrome toward accent.
        BG = BASE["BG"]
        SECONDARY = BASE["SECONDARY"]
        PANEL = BASE["PANEL"]
        PANEL_ALT = BASE["PANEL_ALT"]
        TEXT = BASE["TEXT"]
        INDIGO = _mix(ACCENT, "#4936B8", 0.45)
        VIOLET = _mix(ACCENT, "#FFFFFF", 0.18)
        BORDER = _mix(ACCENT, BG, 0.84)
        BORDER_SOFT = _mix(ACCENT, BG, 0.90)
        MUTED = _mix(ACCENT, BASE["MUTED"], 0.72)
        FAINT = _mix(ACCENT, BASE["FAINT"], 0.72)
        CHROME = _mix(ACCENT, BG, 0.78)
        CHROME_STRONG = _mix(ACCENT, BG, 0.70)
        SIDEBAR_BG = _mix(ACCENT, BG, 0.93)
        SURFACE = _mix(ACCENT, BG, 0.92)
        SURFACE_HOVER = _mix(ACCENT, BG, 0.86)
        SURFACE_RAISED = _mix(ACCENT, BG, 0.88)
        HEADER_BG = _mix(ACCENT, BG, 0.94)
        ROW_HOVER = _mix(ACCENT, BG, 0.92)
        ROW_ALT = _mix(ACCENT, BG, 0.96)
        SELECTION_BG = _mix(TEXT, BG, 0.88)
        EMPTY_ICON = _mix(ACCENT, TEXT, 0.78)
        TEXT_DIM = _mix(ACCENT, TEXT, 0.35)
        TEXT_SUBTLE = _mix(ACCENT, TEXT, 0.20)
    LINE = _mix(ACCENT, BG, 0.82)

    VIOLET_HOVER = _mix(VIOLET, "#FFFFFF", 0.18)
    VIOLET_DIM = _mix(VIOLET, BG, 0.55)
    VIOLET_TINT = _mix(VIOLET, BG, 0.90)

    ACCENT_DIM = _mix(ACCENT, BG, 0.55)
    ACCENT_HOVER = _mix(ACCENT, "#FFFFFF", 0.22)
    ACCENT_PRESSED = _mix(ACCENT, BG, 0.12)
    ACCENT_TINT = _mix(ACCENT, BG, 0.90)
    ACCENT_SELECTION = _mix(ACCENT, BG, 0.72)
    ON_ACCENT = "#080A12" if _luminance(ACCENT) > 0.60 else "#F5F7FF"
    STYLESHEET = _build_stylesheet()
    return ACCENT


set_accent(DEFAULT_ACCENT)
