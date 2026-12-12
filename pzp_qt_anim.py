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
