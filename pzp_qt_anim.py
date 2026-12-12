"""Анимированный фон (GIF) для окна на Qt.

Кадры читаются в память один раз и уменьшаются (не больше MAX_SIDE по большей стороне, не больше MAX_FRAMES кадров).
«Бесконечность»: у большинства GIF конец не стыкуется с началом и виден скачок. Поэтому последние кадры
плавно переходят в первые (перекрёстное смешивание), и круг замыкается без шва, как у фоновых заставок консолей.
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QMovie, QPainter

MAX_FRAMES = 400
MAX_SIDE = 1280
MAX_BYTES = 256 * 1024 * 1024   # всё в памяти: длинный ролик обрезается, а не съедает гигабайты
MIN_DELAY = 20          # мс: слишком быстрые кадры (0-10 мс в некоторых GIF) браузеры тоже замедляют
BLEND_SECONDS = 1.2     # длина плавного стыка конца с началом


def _mix(top: QImage, bottom: QImage, weight_top: float) -> QImage:
    out = QImage(bottom)
    p = QPainter(out)
    p.setOpacity(max(0.0, min(1.0, weight_top)))
    p.drawImage(0, 0, top)
    p.end()
    return out


def seamless(frames: list, delays: list, seconds: float = BLEND_SECONDS):
    """Возвращает (кадры, задержки) с плавным стыком конца и начала. Короткие ролики не трогает."""
    n = len(frames)
    if n < 8:
        return frames, delays
    total = 0
    k = 0
    for d in reversed(delays):          # сколько последних кадров укладывается в seconds
        total += d
        k += 1
        if total >= seconds * 1000:
            break
    k = max(2, min(k, n // 3))
    out = []
    for t in range(n - k):
        if t < k:
            w = t / k                   # t=0: ещё хвост ролика, t->k: уже начало
            out.append(_mix(frames[t], frames[n - k + t], w))
        else:
            out.append(frames[t])
    return out, delays[:n - k]


def load(path: str, loop_blend: bool = True):
    """Читает GIF (и другие анимированные форматы Qt). Возвращает (кадры, задержки мс) или None, если не анимация."""
    movie = QMovie(path)
    if not movie.isValid() or movie.frameCount() == 1:
        return None
    frames, delays, used = [], [], 0
    movie.jumpToFrame(0)
    while len(frames) < MAX_FRAMES and used < MAX_BYTES:
        img = movie.currentImage()
        if img.isNull():
            break
        if max(img.width(), img.height()) > MAX_SIDE:
            img = img.scaled(MAX_SIDE, MAX_SIDE, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        img = img.convertToFormat(QImage.Format_ARGB32_Premultiplied)
        used += img.sizeInBytes()
        frames.append(img)
        delays.append(max(MIN_DELAY, movie.nextFrameDelay() or 100))
        if not movie.jumpToNextFrame() or movie.currentFrameNumber() == 0:
            break                       # после последнего кадра Qt возвращается к первому: это конец
    if len(frames) < 2:
        return None
    return seamless(frames, delays) if loop_blend else (frames, delays)


class Player:
    """Текущий кадр и время до следующего. Окно вызывает advance() по таймеру и рисует frame()."""

    def __init__(self, frames, delays):
        self.frames, self.delays, self.i = frames, delays, 0

    def frame(self) -> QImage:
        return self.frames[self.i]

    def delay(self) -> int:
        return self.delays[self.i]

    def advance(self):
        self.i = (self.i + 1) % len(self.frames)


# ------------------------------------------------------------ волны (фон как у заставок консолей)
def paint_waves(p: QPainter, w: int, h: int, phase: float, colors, light: bool = False):
    """Мягкие лёгкие волны. Рисуются по формуле от времени (суммы синусов), поэтому у них нет начала и конца:
    ролика, который перезапускается, нет вообще."""
    import math
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QLinearGradient, QPainterPath
    p.setRenderHint(QPainter.Antialiasing, True)
    n = 6
    step = max(6, w // 120)
    for i in range(n):
        base = h * (0.28 + 0.9 * i / (n * 1.5))
        amp = h * (0.05 + 0.012 * i)
        thick = h * (0.16 + 0.03 * i)
        sp = 0.55 + 0.17 * i
        top, bottom = [], []
        for x in range(0, w + step, step):
            u = x / max(1, w)
            y = (base + amp * math.sin(u * 5.2 + phase * sp + i * 1.7)
                 + amp * 0.55 * math.sin(u * 9.1 - phase * sp * 0.7 + i * 0.9)
                 + amp * 0.3 * math.sin(u * 2.3 + phase * 0.4 * sp))
            t = thick * (0.75 + 0.25 * math.sin(u * 3.0 + phase * 0.5 + i))
            top.append(QPointF(x, y))
            bottom.append(QPointF(x, y + t))
        path = QPainterPath(top[0])
        for pt in top[1:]:
            path.lineTo(pt)
        for pt in reversed(bottom):
            path.lineTo(pt)
        path.closeSubpath()
        c = QColor(colors[i % len(colors)])
        if light:
            c = c.darker(120)
        grad = QLinearGradient(0, base - amp, 0, base + thick + amp)
        for pos, a in ((0.0, 0), (0.35, 70 if not light else 55), (0.7, 35), (1.0, 0)):
            cc = QColor(c)
            cc.setAlpha(a)
            grad.setColorAt(pos, cc)
        p.fillPath(path, grad)
