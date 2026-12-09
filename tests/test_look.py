"""Оформление: настройки размера и прозрачности, цвета из картинки. Запуск: python tests/test_look.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pzp_look as L
n = [0]


def check(c, m):
    if not c:
        print("ПРОВАЛ:", m); sys.exit(1)
    n[0] += 1


check(L.setting({}, "ui_scale", L.SCALES, 100) == 100, "по умолчанию")
check(L.setting({"ui_alpha": 100}, "ui_alpha", L.ALPHAS, 0) == 0, "невидимым окно не сделать")
check(L.setting({"ui_scale": "x"}, "ui_scale", L.SCALES, 100) == 100, "мусор в настройках")
blue, red, grey = (30, 32, 40), (220, 30, 30), (128, 128, 128)
check(L.palette([blue] * 90 + [red] * 10) == ("#1e2028", "#dc1e1e"), "фон частый, акцент яркий")
check(L.palette([grey] * 10) == ("#808080", "#808080"), "серая картинка")


class Img:
    def width(self): return 10
    def height(self): return 4
    def get(self, x, y): return "1 2 3" if x % 2 else (1, 2, 3)


check(set(L.sample(Img())) == {(1, 2, 3)}, "оба вида ответа Tk")

import tempfile
try:
    from PIL import Image
except ImportError:
    Image = None
if Image:
    d = Path(tempfile.mkdtemp())
    Image.new("RGB", (406, 390), (200, 50, 50)).save(d / "a.png")
    for w, h in ((880, 640), (300, 900), (1920, 1080)):
        L.cover_png(d / "a.png", d / "o.png", w, h)
        check(Image.open(d / "o.png").size == (w, h), f"картинка на всё окно {w}x{h}")

print(f"оформление: {n[0]} проверок пройдено")
