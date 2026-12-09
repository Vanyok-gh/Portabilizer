"""Оформление: размер интерфейса, прозрачность окна, своя картинка фоном и цвета под неё."""
import colorsys
import os
import shutil
import subprocess
from pathlib import Path

SCALES = (80, 90, 100, 110, 125, 150)       # размер интерфейса, %
ALPHAS = (0, 10, 20, 30, 40, 50)            # прозрачность, %; больше нельзя, чтобы окно не пропало
FONTS = ("TkDefaultFont", "TkTextFont", "TkFixedFont", "TkMenuFont", "TkHeadingFont", "TkTooltipFont")

# Tk не читает JPG и не уменьшает картинки: это делает сама Windows (.NET), без прав администратора.
# Пути передаются через переменные окружения, а не вставляются в текст команды.
_CONVERT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$img = [System.Drawing.Image]::FromFile($env:PZ_SRC)
$k = [Math]::Min(1.0, [Math]::Max(1920 / $img.Width, 1200 / $img.Height))
$bmp = New-Object System.Drawing.Bitmap ([int]($img.Width * $k)), ([int]($img.Height * $k))
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.InterpolationMode = 'HighQualityBicubic'
$g.DrawImage($img, 0, 0, $bmp.Width, $bmp.Height)
$bmp.Save($env:PZ_DST, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose(); $img.Dispose()
"""


def setting(settings: dict, key: str, allowed, default):
    value = settings.get(key, default)
    return value if value in allowed else default


def save_png(src: Path, dst: Path) -> None:
    """Кладёт копию картинки в формате PNG. ValueError с причиной, если не вышло."""
    src, dst = Path(src), Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name("background_new.png")
    if os.name == "nt":
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _CONVERT],
                               env=dict(os.environ, PZ_SRC=str(src.resolve()), PZ_DST=str(tmp.resolve())),
                               capture_output=True, timeout=60, creationflags=0x08000000)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise ValueError(str(e)) from e
        if r.returncode or not tmp.is_file():
            raise ValueError(r.stderr.decode("oem", errors="replace").strip()[:300])
    elif src.suffix.lower() == ".png":
        shutil.copyfile(src, tmp)
    else:
        raise ValueError("нужна картинка PNG")
    os.replace(tmp, dst)


def sample(img, steps=48) -> list:
    """Цвета точек картинки tk.PhotoImage по сетке."""
    w, h = img.width(), img.height()
    out = []
    for i in range(steps):
        for j in range(steps):
            px = img.get(w * i // steps, h * j // steps)
            if isinstance(px, str):
                px = px.split()
            out.append(tuple(int(v) for v in px[:3]))
    return out


def palette(pixels) -> tuple:
    """(цвет фона, цвет кнопок): самый частый цвет и самый заметный из ярких."""
    buckets = {}
    for p in pixels:
        buckets.setdefault(tuple(v >> 5 for v in p), []).append(p)
    mean = {k: tuple(sum(c) // len(v) for c in zip(*v)) for k, v in buckets.items()}

    def vivid(k):
        _h, light, sat = colorsys.rgb_to_hls(*(v / 255 for v in mean[k]))
        return len(buckets[k]) ** 0.5 * sat if sat > 0.25 and 0.15 < light < 0.85 else 0
    main = max(buckets, key=lambda k: len(buckets[k]))
    accent = max(buckets, key=vivid)
    if not vivid(accent):
        accent = main
    return "#%02x%02x%02x" % mean[main], "#%02x%02x%02x" % mean[accent]


_COVER = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$img = [System.Drawing.Image]::FromFile($env:PZ_SRC)
$w = [int]$env:PZ_W; $h = [int]$env:PZ_H
$k = [Math]::Max($w / $img.Width, $h / $img.Height)
$bmp = New-Object System.Drawing.Bitmap $w, $h
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.InterpolationMode = 'HighQualityBicubic'
$g.DrawImage($img, [int](($w - $img.Width * $k) / 2), [int](($h - $img.Height * $k) / 2),
             [int]($img.Width * $k) + 1, [int]($img.Height * $k) + 1)
$bmp.Save($env:PZ_DST, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose(); $img.Dispose()
"""


def cover_png(src: Path, dst: Path, width: int, height: int) -> None:
    """PNG ровно width x height: картинка растянута так, чтобы закрыть всё, лишнее обрезано по краям."""
    width, height = max(1, int(width)), max(1, int(height))
    if os.name == "nt":
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _COVER],
                           env=dict(os.environ, PZ_SRC=str(Path(src).resolve()), PZ_DST=str(Path(dst).resolve()),
                                    PZ_W=str(width), PZ_H=str(height)),
                           capture_output=True, timeout=60, creationflags=0x08000000)
        if r.returncode or not Path(dst).is_file():
            raise ValueError(r.stderr.decode("oem", errors="replace").strip()[:300])
        return
    from PIL import Image                                   # вне Windows только для проверок
    im = Image.open(src).convert("RGB")
    k = max(width / im.width, height / im.height)
    im = im.resize((max(width, round(im.width * k)), max(height, round(im.height * k))))
    left, top = (im.width - width) // 2, (im.height - height) // 2
    im.crop((left, top, left + width, top + height)).save(dst, "PNG")
