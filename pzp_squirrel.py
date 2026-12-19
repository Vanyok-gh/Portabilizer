"""Установщики Squirrel.Windows (Setup.exe с вшитым пакетом) без запуска и без прав администратора.

Setup.exe Squirrel хранит zip (в нём RELEASES и <имя>-<версия>-full.nupkg) как ресурс внутри exe. Сам nupkg тоже zip,
а приложение лежит в нём в папке lib\\net45 (или lib\\<другая платформа>). Установщик кладёт эти файлы в
%LocalAppData%\\<имя>\\app-<версия>. Здесь то же самое делаем сами: вырезаем zip из exe, берём -full.nupkg и
раскладываем файлы из lib в нужную папку."""
import io
import posixpath
import re
import zipfile
from pathlib import Path
from urllib.parse import unquote

_PK = b"PK\x03\x04"
_EOCD = b"PK\x05\x06"
_NAME_RE = re.compile(rb"^(?:RELEASES|[^/\\\x00]+-full\.nupkg)$", re.I)
MAX_SIZE = 1500 * 1024 * 1024


def looks_like_squirrel(head: bytes) -> bool:
    """По началу файла: есть локальный заголовок zip с именем RELEASES или *-full.nupkg."""
    for m in re.finditer(re.escape(_PK), head):
        i = m.start()
        if i + 30 > len(head):
            break
        nlen = int.from_bytes(head[i + 26:i + 28], "little")
        name = head[i + 30:i + 30 + nlen]
        if nlen and _NAME_RE.match(name):
            return True
    return False


def _carve_zip(data: bytes):
    """Вырезает вшитый zip: от первого локального заголовка RELEASES/-full.nupkg до подходящего конца архива."""
    start = -1
    for m in re.finditer(re.escape(_PK), data):
        i = m.start()
        nlen = int.from_bytes(data[i + 26:i + 28], "little")
        if nlen and _NAME_RE.match(data[i + 30:i + 30 + nlen]):
            start = i
            break
    if start < 0:
        return None
    pos, tries = len(data), 0
    while tries < 60:
        pos = data.rfind(_EOCD, start, pos)
        if pos < 0:
            return None
        tries += 1
        end = pos + 22 + int.from_bytes(data[pos + 20:pos + 22], "little")
        try:
            z = zipfile.ZipFile(io.BytesIO(data[start:end]))
            if z.namelist():
                return z
        except (zipfile.BadZipFile, ValueError):
            pass
    return None


def _safe(rel: str):
    """Имя файла из пакета (NuGet кодирует пробелы как %20) -> безопасный относительный путь или None."""
    rel = unquote(rel).replace("\\", "/")
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    if not parts or ".." in parts or re.match(r"^[A-Za-z]:", parts[0]):
        return None
    return "/".join(parts)


def _best_lib(names):
    """Какая папка lib\\<платформа> содержит приложение: net45 (так кладёт Squirrel), иначе самая большая."""
    counts = {}
    for n in names:
        p = unquote(n).replace("\\", "/").split("/")
        if len(p) >= 3 and p[0].lower() == "lib":
            counts[p[1]] = counts.get(p[1], 0) + 1
    if not counts:
        return None
    for pref in ("net45",):
        for k in counts:
            if k.lower() == pref:
                return k
    return max(counts, key=lambda k: counts[k])


def extract(exe, out, log) -> bool:
    exe, out = Path(exe), Path(out)
    try:
        if exe.stat().st_size > MAX_SIZE:
            log("Squirrel: файл слишком большой для разбора в памяти.")
            return False
        data = exe.read_bytes()
    except OSError as e:
        log(f"Squirrel: файл не прочитан: {e}")
        return False
    outer = _carve_zip(data)
    if outer is None:
        log("Squirrel: внутри Setup.exe не нашёлся вшитый пакет.")
        return False
    fulls = [n for n in outer.namelist() if n.lower().endswith("-full.nupkg")]
    if not fulls:
        log("Squirrel: в установщике нет полного пакета (-full.nupkg), только обновления. Нужен полный Setup.exe.")
        return False
    pkg = max(fulls)                                     # при нескольких версиях берём последнюю по имени
    try:
        inner = zipfile.ZipFile(io.BytesIO(outer.read(pkg)))
    except (zipfile.BadZipFile, KeyError, OSError) as e:
        log(f"Squirrel: пакет {pkg} не открылся: {e}")
        return False
    lib = _best_lib(inner.namelist())
    if not lib:
        log(f"Squirrel: в пакете {pkg} нет папки lib.")
        return False
    out.mkdir(parents=True, exist_ok=True)
    count = 0
    for info in inner.infolist():
        if info.is_dir():
            continue
        rel = _safe(info.filename)
        if not rel:
            continue
        parts = rel.split("/")
        if len(parts) < 3 or parts[0].lower() != "lib" or parts[1] != lib:
            continue
        dest = out.joinpath(*parts[2:])
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            with inner.open(info) as src, open(dest, "wb") as f:
                while True:
                    chunk = src.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
            count += 1
        except OSError as e:
            log(f"Squirrel: {rel}: {e}")
            return False
    if not count:
        log(f"Squirrel: в lib\\{lib} пакета {pkg} нет файлов.")
        return False
    log(f"Squirrel: из {pkg} (lib\\{lib}) извлечено файлов: {count}. Установщик не запускался.")
    return True
