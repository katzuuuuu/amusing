"""Colors, typography and global stylesheet for amusing."""

from PySide6.QtGui import QColor, QFontDatabase

# -- palette -----------------------------------------------------------------
BG = "#050509"
SECONDARY = "#090A14"
PANEL = "#0D0D1A"
PANEL_ALT = "#111426"
BORDER = "#1D2038"
BORDER_SOFT = "#14162A"
TEXT = "#E8E8F0"
MUTED = "#85869D"
FAINT = "#5D6180"
ERROR = "#FF607C"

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
    color: #2B3060;
}}

QLabel#emptyTitle {{
    font-size: 14px;
    font-weight: 600;
    letter-spacing: 2px;
    color: #AEB2CE;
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
    color: #6A6F94;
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
    color: #BFC3DC;
}}

QLabel#sectionTitle {{
    font-size: 9px;
    font-weight: 600;
    letter-spacing: 2px;
    color: #62668C;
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
    color: #686B86;
}}

QLabel#metaValue {{
    font-size: 11px;
    color: #C4C8E0;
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
    color: #C4C8E0;
    font-size: 10px;
    letter-spacing: 1px;
}}
QPushButton#ghost:hover {{
    background: #0D1022;
    border-color: {ACCENT_DIM};
    color: {TEXT};
}}
QPushButton#ghost:pressed {{
    background: #11152C;
}}
QPushButton#ghost:disabled {{
    color: {FAINT};
    border-color: #171A2E;
}}
QPushButton#ghost:hover:disabled {{
    background: transparent;
    border-color: #171A2E;
}}

QPushButton#ghostSmall {{
    background: transparent;
    border: 1px solid {BORDER};
    padding: 6px 13px;
    color: #ACB0CA;
    font-size: 10px;
    letter-spacing: 1px;
}}
QPushButton#ghostSmall:hover {{
    background: #0D1022;
    border-color: {ACCENT_DIM};
    color: {TEXT};
}}
QPushButton#ghostSmall:disabled {{
    color: {FAINT};
    border-color: #171A2E;
}}

QPushButton#ghostIcon {{
    background: transparent;
    border: 1px solid {BORDER};
    padding: 0;
    color: {MUTED};
    font-size: 14px;
}}
QPushButton#ghostIcon:hover {{
    background: #0D1022;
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
    background: #15172A;
    border-color: #24284A;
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
    color: #FFFFFF;
}}
QPushButton#playAll:pressed {{
    background: {ACCENT_DIM};
}}
QPushButton#playAll:disabled {{
    background: transparent;
    border-color: #1A1D32;
    color: {FAINT};
}}

QPushButton {{
    background: #0B0D1B;
    border: 1px solid #232747;
    padding: 6px 14px;
    color: {TEXT};
    font-size: 11px;
}}
QPushButton:hover {{
    background: #10142A;
    border-color: #303766;
}}
QPushButton:pressed {{
    background: #141A36;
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
    color: #A2A5BE;
    text-align: left;
    padding: 9px 12px;
    font-size: 10px;
    letter-spacing: 1px;
}}
QPushButton#nav:hover {{
    background: #0A0C1C;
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
    background: #10132A;
    color: {ACCENT};
}}
QToolButton#plus::menu-indicator {{
    image: none;
    width: 0;
}}

QToolButton#compactPlus {{
    background: #0A0C1B;
    border: 1px solid #232747;
    color: {MUTED};
    font-size: 20px;
}}
QToolButton#compactPlus:hover {{
    background: #11152C;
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
    background: #070915;
    border: 1px solid {BORDER};
    color: #B4B8D2;
    padding: 8px;
    selection-background-color: {ACCENT_SELECTION};
}}

QWidget#sidebar {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #06070F, stop:0.55 #05060C, stop:1 #080914);
    border-right: 1px solid #16182F;
}}

QFrame#sidebarDivider {{
    background: #1A1D38;
    border: none;
}}

QWidget#playerBar {{
    background: transparent;
    border-top: 1px solid #1C2040;
}}

QFrame#card {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0B0C1A, stop:1 #080913);
    border: 1px solid #181B33;
}}

QFrame#hairline {{
    background: #1A1D36;
    border: none;
}}

/* -- playing next queue --------------------------------------------------- */
QWidget#queuePanel {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #080A16, stop:1 #060711);
    border-left: 1px solid #1A1E37;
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
    border: 1px solid #14182D;
    outline: 0;
}}
QListWidget#queueList::item {{
    color: #C8CBE0;
    background: #090B17;
    border: 1px solid #14182D;
    padding: 8px 8px;
    margin: 0;
}}
QListWidget#queueList::item:selected {{
    background: #121739;
    border-color: {ACCENT_DIM};
    color: {TEXT};
}}
QListWidget#queueList::item:hover {{
    background: #0E1124;
    border-color: #252A4A;
}}
QPushButton#queueAction {{
    background: transparent;
    color: {MUTED};
    border: 1px solid #1A1E37;
    padding: 4px 8px;
    font-size: 9px;
    font-weight: 700;
    letter-spacing: 0.8px;
}}
QPushButton#queueAction:hover {{
    color: {TEXT};
    border-color: #323863;
    background: #10132A;
}}
QPushButton#queueAction:disabled {{
    color: #4A4F72;
    border-color: #121528;
}}
QPushButton#queueAction:checked {{
    color: {ACCENT};
    border-color: {ACCENT_DIM};
    background: #111736;
}}

/* -- tables -------------------------------------------------------------- */
QTableWidget {{
    background: transparent;
    border: none;
    outline: 0;
}}
QTableWidget::item {{
    border: none;
}}
QHeaderView::section {{
    background: #070914;
    color: #6A6F94;
    border: none;
    border-bottom: 1px solid #181B33;
    padding: 0 8px;
    font-size: 9px;
    font-weight: 600;
    letter-spacing: 1.6px;
}}
QTableCornerButton::section {{
    background: #070914;
    border: none;
    border-bottom: 1px solid #181B33;
}}

/* -- inputs -------------------------------------------------------------- */
QLineEdit {{
    background: #070915;
    border: 1px solid #222647;
    padding: 7px 10px;
    color: {TEXT};
    selection-background-color: {ACCENT_SELECTION};
    font-size: 11px;
}}
QLineEdit:focus {{
    border-color: {ACCENT};
    background: #090C1C;
}}

QLineEdit#accentHex {{
    background: #070915;
    border: 1px solid #222647;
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
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #080A18, stop:1 #060812);
    border: 1px solid #1E2242;
    padding: 7px 12px;
    color: #D8DBEF;
    font-size: 10px;
    letter-spacing: 1px;
}}
QLineEdit#search:focus {{
    border-color: {ACCENT_DIM};
    background: #0A0D1E;
}}

QComboBox {{
    background: #080A16;
    border: 1px solid #222647;
    padding: 6px 10px;
    color: {TEXT};
    font-size: 11px;
}}
QComboBox:hover {{
    border-color: #303766;
}}
QComboBox:focus {{
    border-color: {ACCENT};
}}
QComboBox QAbstractItemView {{
    background: #0A0C1A;
    border: 1px solid #262A4C;
    selection-background-color: {ACCENT_SELECTION};
    color: {TEXT};
}}

QSpinBox, QDoubleSpinBox {{
    background: #070915;
    border: 1px solid #222647;
    padding: 3px 6px;
    color: {TEXT};
    font-size: 10px;
}}
QSpinBox:focus, QDoubleSpinBox:focus {{
    border-color: {ACCENT};
}}

QListWidget#picker {{
    background: #070914;
    border: 1px solid #1D2038;
    color: #C4C8E0;
    padding: 2px;
}}
QListWidget#picker::item {{
    padding: 5px 7px;
}}
QListWidget#picker::item:hover {{
    background: #0D1022;
}}
QListWidget#picker::item:selected {{
    background: {ACCENT_SELECTION};
    color: {TEXT};
}}
QListWidget#picker::indicator {{
    width: 12px;
    height: 12px;
    border: 1px solid #3A4068;
    background: #070915;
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
    background: #090B18;
    color: {TEXT};
    border: 1px solid #262A4C;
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
    background: #1E2240;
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
    background: #202440;
}}
QSlider::sub-page:horizontal {{
    background: {ACCENT};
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
    background: #0A0C1A;
    color: {TEXT};
    border: 1px solid #2B3058;
    padding: 5px 8px;
    font-size: 10px;
}}

#toastHost {{
    background: transparent;
}}

#toast {{
    background: #0E1224;
    border: 1px solid #2A2E4A;
}}

#toastTitle {{
    color: #E6E8F2;
    font-size: 12px;
    font-weight: 800;
    letter-spacing: 0.5px;
}}

#toastBody {{
    color: #9AA0B8;
    font-size: 11px;
}}

#toastClose {{
    background: transparent;
    border: 1px solid transparent;
    color: #7C829E;
    padding: 0;
    font-size: 11px;
}}

#toastClose:hover {{
    color: #E6E8F2;
    border-color: #2A2E4A;
    background: #141830;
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

    normalized = normalize_hex(value)
    if normalized is None:
        return None
    ACCENT = normalized
    ACCENT_DIM = _mix(ACCENT, BG, 0.55)
    ACCENT_HOVER = _mix(ACCENT, "#FFFFFF", 0.22)
    ACCENT_PRESSED = _mix(ACCENT, BG, 0.12)
    ACCENT_TINT = _mix(ACCENT, BG, 0.90)
    ACCENT_SELECTION = _mix(ACCENT, BG, 0.72)
    ON_ACCENT = "#080A12" if _luminance(ACCENT) > 0.60 else "#F5F7FF"
    STYLESHEET = _build_stylesheet()
    return ACCENT


set_accent(DEFAULT_ACCENT)
