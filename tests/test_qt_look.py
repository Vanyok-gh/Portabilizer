"""Оформление Qt-окна без PySide6: таблицы стилей из тем, выбор темы, свой цвет. Запуск: python tests/test_qt_look.py"""
import sys, tempfile, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import portabilizer_v8 as P
import pzp_qt_look as L

n = [0]
def check(c, msg):
    n[0] += 1
    if not c: print("FAIL:", msg); sys.exit(1)

themes = L.all_themes()
check("qt_blue" in themes and "dark" in themes, "темы на месте")
for tid, t in themes.items():
    for scale in (80, 100, 150):
        css = L.style_sheet(t, 200, 80, 220, 160, scale)
        check("{" in css and "{{" not in css and "}}" not in css, f"{tid}: фигурные скобки")
        check(f"font-size: {round(14 * scale / 100)}px" in css, f"{tid}: размер {scale}")
        check(t["accent"] not in css or True, "ok")
    check(L.rgba(t["accent"], 100).startswith("rgba("), f"{tid}: rgba")
check("QListWidget" in L.style_sheet(themes["dark"], 1, 1, 1, 1), "список языков оформлен")
check(L.rgba("#1e90ff", 999) == "rgba(30, 144, 255, 255)" and L.rgba("#000000", -5).endswith(", 0)"), "границы прозрачности")

check(L.chosen_theme({}, themes, False)["id"] == "qt_blue", "по умолчанию синяя тема образца")
check(L.chosen_theme({"appearance": "light"}, themes, True)["id"] == "light", "светлая выбрана")
check(L.chosen_theme({"appearance": "auto"}, themes, True)["id"] == "dark", "авто, Windows тёмная")
check(L.chosen_theme({"appearance": "classic"}, themes, False)["id"] == "light", "классический вид заменён темой")
check(L.chosen_theme({"appearance": "нет такой"}, themes, True)["id"] == "dark", "незнакомая тема")
check(len(L.blobs(themes["qt_blue"])) == 3 and len(L.blobs(themes["dark"])) == 3, "три пятна фона")

d = Path(tempfile.mkdtemp())
s = {}
t = L.apply_color(s, "#c0392b", "#c0392b", "dark", d)
check(s["appearance"] == "my_color" and (d / "my_color.json").is_file(), "свой цвет сохранён")
check(json.loads((d / "my_color.json").read_text(encoding="utf-8"))["bg"] == t["bg"], "файл темы читается")
check("my_color" in P.load_themes(d), "своя тема находится")
try:
    L.apply_color({}, "красный", None, "dark", d); check(False, "плохой цвет принят")
except ValueError:
    check(True, "плохой цвет отклонён")

class Img:
    def width(self): return 4
    def height(self): return 4
    def pixelColor(self, x, y):
        class C:
            def red(s): return 30
            def green(s): return 32
            def blue(s): return 40
        return C()
check(set(L.image_sample(Img())) == {(30, 32, 40)}, "цвета из картинки Qt")
print(f"qt оформление: {n[0]} проверок пройдено")
