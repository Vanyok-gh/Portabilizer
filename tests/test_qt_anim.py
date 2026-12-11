"""Анимированный фон: чтение GIF, плавный стык конца и начала. Нужен PySide6 и Pillow, без них тест пропускается.
Запуск: python tests/test_qt_anim.py"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PIL import Image
    from PySide6.QtGui import QGuiApplication
except ImportError:
    print("SKIP: нужны PySide6 и Pillow")
    sys.exit(0)

app = QGuiApplication([])
import pzp_qt_anim as QA  # noqa: E402

fails = []


def check(cond, msg):
    print(("OK   " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


tmp = Path(tempfile.mkdtemp())
# 20 кадров: яркость растёт 0 -> 190, то есть конец резко отличается от начала
frames = [Image.new("RGB", (64, 48), (i * 10, i * 10, i * 10)) for i in range(20)]
gif = tmp / "ramp.gif"
frames[0].save(gif, save_all=True, append_images=frames[1:], duration=100, loop=0)

frames_raw, delays_raw = QA.load(str(gif), loop_blend=False)
check(len(frames_raw) == 20 and set(delays_raw) == {100}, "читаются все кадры и задержки")

def lum(img):
    return img.pixelColor(10, 10).red()

jump_raw = abs(lum(frames_raw[-1]) - lum(frames_raw[0]))
fr, dl = QA.load(str(gif), loop_blend=True)
check(len(fr) < len(frames_raw) and len(fr) == len(dl), "стык: кадров меньше, задержки совпадают")
jump = abs(lum(fr[-1]) - lum(fr[0]))
steps = max(abs(lum(fr[i + 1]) - lum(fr[i])) for i in range(len(fr) - 1))
check(jump_raw > 150 and jump <= max(steps, 20), f"скачок конец-начало {jump_raw} -> {jump} (шаг {steps})")

still = tmp / "still.gif"
frames[0].save(still)
check(QA.load(str(still)) is None, "неподвижная картинка - не анимация")
check(QA.load(str(tmp / "net.gif")) is None, "нет файла: None")

pl = QA.Player(fr, dl)
for _ in range(len(fr)):
    pl.advance()
check(pl.i == 0 and pl.delay() >= QA.MIN_DELAY, "проигрыватель идёт по кругу")

big = tmp / "big.gif"
wide = [Image.new("RGB", (3000, 100), (i * 40, 0, 0)) for i in range(3)]
wide[0].save(big, save_all=True, append_images=wide[1:], duration=50)
fb, _ = QA.load(str(big), loop_blend=False)
check(max(fb[0].width(), fb[0].height()) <= QA.MAX_SIDE, "большие кадры уменьшаются")

QA.MAX_BYTES = 64 * 48 * 4 * 5          # места на 5 кадров
fr5, _ = QA.load(str(gif), loop_blend=False)
check(len(fr5) == 5, f"лимит памяти обрезает ролик ({len(fr5)} кадров)")

print("\nпровалов:", len(fails))
sys.exit(1 if fails else 0)
