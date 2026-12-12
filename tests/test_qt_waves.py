"""Фон-волны: рисуется, меняется со временем, не падает на крайних размерах. Нужен PySide6, иначе пропуск."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter
except ImportError:
    print("SKIP: нужен PySide6")
    sys.exit(0)
app = QGuiApplication([])
import pzp_qt_anim as QA  # noqa: E402

fails = []


def check(cond, msg):
    print(("OK   " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


def render(phase, w=320, h=200, light=False):
    img = QImage(w, h, QImage.Format_RGB32)
    img.fill(QColor("#101820"))
    p = QPainter(img)
    QA.paint_waves(p, w, h, phase, ("#3b82f6", "#22d3ee", "#a78bfa"), light)
    p.end()
    return img


a, b = render(0.0), render(1.0)
bg = QColor("#101820")
check(any(a.pixelColor(x, y) != bg for x in range(0, 320, 20) for y in range(0, 200, 10)), "волны видны на фоне")
check(a != b, "картинка меняется со временем")
# период по времени: фаза 2π*k у самой медленной волны не обязана совпадать, но кадры рядом почти не отличаются
c = render(0.015)
diff = sum(abs(a.pixelColor(x, 100).red() - c.pixelColor(x, 100).red()) for x in range(0, 320, 4)) / 80
check(diff < 6, f"соседние кадры плавные (разница {diff:.1f})")
for size in ((1, 1), (50, 20), (1920, 1080)):
    try:
        render(3.0, *size)
        ok = True
    except Exception as e:                      # noqa: BLE001
        ok = False
        print(e)
    check(ok, f"размер {size}")
check(render(2.0, light=True) != render(2.0), "светлая тема отличается")
print("\nпровалов:", len(fails))
sys.exit(1 if fails else 0)
