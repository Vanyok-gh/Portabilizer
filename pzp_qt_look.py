"""Оформление нового окна на Qt: те же темы, свой цвет, размер и прозрачность, что и в старом окне."""
import json
from pathlib import Path

import pzp_look

SHADES = ("bg", "surface", "surface2", "fg", "muted", "accent", "ok", "warn", "danger")


def rgba(hexcolor: str, alpha: int) -> str:
    h = hexcolor.lstrip("#")
    return "rgba(%d, %d, %d, %d)" % (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), max(0, min(255, alpha)))


def style_sheet(t: dict, panel: int, tab: int, button: int, field: int, scale: int = 100) -> str:
    """Таблица стилей Qt из палитры темы. Числа panel/tab/button/field: непрозрачность 0..255."""
    px = max(8, round(14 * scale / 100))
    return f"""
QWidget {{ color: {t['fg']}; font-size: {px}px; }}
QDialog, QMessageBox {{ background: {t['bg']}; }}
QLabel {{ background: transparent; }}
QTabWidget::pane {{ background: {rgba(t['surface'], panel)}; border: 1px solid {rgba(t['border'], 170)}; border-radius: 8px; }}
QTabBar::tab {{ background: {rgba(t['surface2'], tab)}; padding: 8px 18px; margin-right: 3px;
                border-top-left-radius: 8px; border-top-right-radius: 8px; }}
QTabBar::tab:selected {{ background: {rgba(t['accent'], button)}; color: {t['accent_fg']}; }}
QPushButton {{ background: {rgba(t['accent'], button)}; color: {t['accent_fg']};
               border: 1px solid {rgba(t['border'], 200)}; border-radius: 8px; padding: 8px 16px; }}
QPushButton:hover {{ background: {t['hover']}; }}
QPushButton:disabled {{ color: {rgba(t['accent_fg'], 110)}; }}
QLineEdit, QPlainTextEdit, QComboBox, QProgressBar, QTableWidget, QListWidget {{ background: {rgba(t['surface'], field)};
               border: 1px solid {rgba(t['border'], 200)}; border-radius: 6px; padding: 5px; }}
QComboBox QAbstractItemView {{ background: {t['surface']}; color: {t['fg']};
               selection-background-color: {t['sel_bg']}; selection-color: {t['sel_fg']}; }}
QListWidget::item {{ padding: 6px; }}
QListWidget::item:selected {{ background: {t['sel_bg']}; color: {t['sel_fg']}; }}
QTableWidget {{ gridline-color: {rgba(t['border'], 120)}; selection-background-color: {t['sel_bg']};
               selection-color: {t['sel_fg']}; }}
QHeaderView::section {{ background: {rgba(t['surface2'], tab)}; color: {t['fg']}; border: none; padding: 5px; }}
QProgressBar::chunk {{ background: {rgba(t['ok'], button)}; border-radius: 4px; }}
QCheckBox {{ background: transparent; }}
QTabWidget QStackedWidget > QWidget {{ background: transparent; }}
"""


SAMPLE = {"id": "qt_blue", "name": "Синяя (образец Qt)", "kind": "dark", "r": False, "bg": "#0b1622",
          "surface": "#10202e", "surface2": "#1c3045", "fg": "#ffffff", "muted": "#9fb3c8", "border": "#4a6075",
          "accent": "#288cdc", "accent_fg": "#ffffff", "hover": "#46aafa", "sel_bg": "#288cdc", "sel_fg": "#ffffff",
          "ok": "#3cc882", "warn": "#ffc46b", "danger": "#ff8a8a", "dis": "#6f8396",
          "blobs": ("#1e90ff", "#9b4dff", "#00c896")}


def all_themes() -> dict:
    """Темы старого окна плюс синяя тема образца: она по умолчанию в новом окне."""
    import portabilizer_v8 as P
    themes = P.load_themes()
    themes["qt_blue"] = dict(SAMPLE)
    return themes


def blobs(t: dict):
    """Цвета движущихся пятен фона из темы."""
    return t.get("blobs") or (t["accent"], t["hover"], t["ok"])


def chosen_theme(settings: dict, themes: dict, dark_system: bool, radical: bool = False) -> dict:
    """Тема для Qt-окна. Пока в настройках ничего не выбрано, окно синее, как на образце.
    Классический вид (None) здесь заменяется светлой или тёмной темой по Windows."""
    import portabilizer_v8 as P
    s = dict(settings)
    s.setdefault("appearance", "qt_blue")
    t = P.pick_theme(s, bool(radical), themes, dark_system)
    return t or themes["dark" if dark_system else "light"]


def apply_color(settings: dict, accent: str, tint, base_kind: str, folder: Path = None) -> dict:
    """Своя тема из цвета: сохраняется в themes/my_color.json и выбирается. Возвращает тему."""
    import portabilizer_v8 as P
    t = P.make_theme_from_color(accent, base_kind, bg_tint=tint, name=P.tr("Мой цвет"))
    d = folder or P.app_dir() / "themes"
    d.mkdir(exist_ok=True)
    (d / "my_color.json").write_text(json.dumps(t, ensure_ascii=False, indent=2), encoding="utf-8")
    settings["appearance"] = "my_color"
    return t


def image_sample(img, step_to=64):
    """Цвета пикселей уменьшенной QImage в виде, который понимает pzp_look.sample."""
    class View:
        def __init__(self, im): self.im = im
        def width(self): return self.im.width()
        def height(self): return self.im.height()
        def get(self, x, y):
            c = self.im.pixelColor(x, y)
            return (c.red(), c.green(), c.blue())
    return pzp_look.sample(View(img))
