"""Окно Qt целиком без PySide6: заглушки вместо Qt, проверяем, что оно собирается и настройки сохраняются.
Запуск: python tests/test_qt_window.py"""
import sys, types, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class Meta(type):
    def __getattr__(cls, name):
        if name.startswith("__"): raise AttributeError(name)
        return 1


class Dummy(metaclass=Meta):
    store = {}
    def __init__(self, *a, **k): pass
    def __getattr__(self, name):
        if name.startswith("__"): raise AttributeError(name)
        return Dummy()
    def __call__(self, *a, **k): return Dummy()
    def __int__(self): return 0
    def __index__(self): return 0
    def __float__(self): return 0.0
    def __rsub__(self, o): return o
    def __truediv__(self, o): return 0.5
    def __mul__(self, o): return 0.5
    __rmul__ = __mul__
    def __bool__(self): return False
    def __iter__(self): return iter(())
    def count(self): return 0


class Signal:
    def __init__(self, *a): pass
    def connect(self, *a, **k): pass
    def emit(self, *a): pass


class Obj(Dummy):
    def __init__(self, *a, **k): super().__init__()


for name in ("PySide6", "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets"):
    m = types.ModuleType(name)
    m.__getattr__ = lambda attr: Obj
    sys.modules[name] = m
sys.modules["PySide6.QtCore"].Signal = Signal
sys.modules["PySide6.QtCore"].QObject = Obj


class Timer(Obj):
    @staticmethod
    def singleShot(ms, fn): pass


sys.modules["PySide6.QtCore"].QTimer = Timer

import portabilizer_v8 as P
tmp = Path(tempfile.mkdtemp())
P.app_dir = lambda: tmp
import portabilizer_qt as Q

ok = [0]
def check(c, msg):
    ok[0] += 1
    if not c: print("FAIL:", msg); sys.exit(1)

w = Q.Window()
check(w.theme["id"] == "qt_blue", "по умолчанию тема образца")
w.remember("nofso", True); w.remember("run_policy", "noadmin")
s = P.load_settings()
check(s["nofso"] is True and s["run_policy"] == "noadmin", "настройки конвертера сохраняются")
w.use_color("#c0392b", "#c0392b")
check(P.load_settings()["appearance"] == "my_color" and w.theme["id"] == "my_color", "свой цвет применился")
w.theme_boxes[0][0].currentText = lambda: "Светлая"
w.theme_chosen("appearance", w.theme_boxes[0][0])
check(P.load_settings()["appearance"] == "light" and w.theme["id"] == "light", "выбор темы")
w.scale_box.currentText = lambda: "125 %"
w.size_alpha("ui_scale", w.scale_box)
check(P.load_settings()["ui_scale"] == 125, "размер интерфейса")
w.alpha_box.currentText = lambda: "30 %"
w.size_alpha("ui_alpha", w.alpha_box)
check(P.load_settings()["ui_alpha"] == 30, "прозрачность окна")
w.reload_themes()
check("my_color" in w.themes and "qt_blue" in w.themes, "список тем обновился")
import pzp_qt_tabs as T
check(T.iso_defaults("C:/Games/Disc One") == ("DISC_ONE", "C:/Games/Disc One.iso"), "метка и файл образа по имени папки")
check(len(T.iso_defaults("x" * 50)[0]) <= 32, "метка не длиннее 32")
# язык: выбор сохраняет настройку и закрывает окно с переходом в Qt
w.job = None
closed = []
w.close = lambda: closed.append(1)
lang = next(c for c, _n in P.LANGS if c != P.get_lang())
lt = T.LangTab(w)
lt.choose(lang)
check(P.load_settings()["language"] == lang and w.switch == "qt" and closed, "смена языка сохраняется, окно перезапускается")
w.job = object(); closed.clear()
lt.choose("ru" if lang != "ru" else "en")
check(not closed, "во время задачи язык не меняется")
w.job = None
# версии: R включается в этом же окне
vt = w.version_tab
vt.switch(True)
check(w.radical is True and w.switch != "classic_r", "версия R включается в окне Qt, без перехода в старое")
vt.switch(False)
check(w.radical is False, "обратно в обычную версию")
w.job = object(); vt.switch(True)
check(w.radical is False, "во время задачи версия не переключается")
w.job = None
check(P.r_hint() and "РЕЖИМ (R)" in P.r_hint(), "подсказка режима R общая для окон")
print(f"qt окно: {ok[0]} проверок пройдено")
