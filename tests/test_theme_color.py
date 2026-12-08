"""Тема из своего цвета: фон соответствует выбранному цвету и текст читается на любом.
Запуск: python tests/test_theme_color.py"""
import colorsys
import itertools
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import portabilizer_v8 as P
n = [0]


def check(c, m):
    if not c:
        print("ПРОВАЛ:", m); sys.exit(1)
    n[0] += 1


def hls(h):
    return colorsys.rgb_to_hls(*(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)))


worst = {}
for rgb in itertools.product((0, 64, 128, 192, 255), repeat=3):
    c = "#%02x%02x%02x" % rgb
    for tint, kind in ((c, "dark"), (None, "dark"), (None, "light")):
        t = P.make_theme_from_color(c, kind, bg_tint=tint)
        for fg, bg in (("fg", "bg"), ("fg", "surface"), ("fg", "surface2"), ("muted", "bg"), ("muted", "surface2"),
                       ("accent_fg", "accent"), ("sel_fg", "sel_bg"), ("ok", "bg"), ("danger", "surface")):
            check(P.contrast(t[fg], t[bg]) >= 4.4, f"{c} {kind} {tint}: {fg} на {bg}")
        if tint is None:
            check(len({t["bg"][1:3], t["bg"][3:5], t["bg"][5:7]}) == 1, f"{c}: нейтральный фон серый")
            check(t["kind"] == kind, "вид темы по прежней")
        elif hls(c)[2] > 0.2 and 0.1 < hls(t["bg"])[1] < 0.9:
            d = abs(hls(c)[0] - hls(t["bg"])[0])
            check(min(d, 1 - d) < 0.03, f"{c}: оттенок фона {t['bg']}")
bright = P.make_theme_from_color("#40fb53", "dark", bg_tint="#40fb53")
check(bright["bg"] == "#40fb53" and bright["kind"] == "light", "яркий цвет: фон именно он")
print(f"тема из цвета: {n[0]} проверок пройдено")
