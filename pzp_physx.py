"""Ageia PhysX без установки в систему и без прав администратора.

Старые игры (PhysX SDK 2.x) грузят PhysXLoader.dll, а он ищет PhysXCore.dll по пути из реестра HKLM
(его пишет установщик PhysX) и пишет «install latest PhysX runtime», если не нашёл. Здесь:
  1) из установщика PhysX (внутри него цепочка cab, в каждом свой PhysXCore.dll) достаётся core той же
     ветки SDK, что у загрузчика игры (2.7.1.x - 2.7.1.x с самой большой сборкой);
  2) в копии physxloader.dll проверка «разрешён локальный core» (она сверяет значение реестра с MAC-адресом
     сетевой карты) заменяется на «всегда да», и загрузчик берёт PhysXCore.dll из папки игры.
Оригинал загрузчика сохраняется рядом как physxloader.dll.orig. Исправляются только 32-битные загрузчики
известного вида: остальные остаются как есть.
"""
import re
import struct
from pathlib import Path

import pzp_cab

# начало функции «локальный core разрешён?»: sub esp,18h / security cookie / вызов, разбирающий MAC
_CHECK = re.compile(rb"\x83\xEC\x18\xA1....\x33\xC4\x89\x44\x24\x14\x8D\x44\x24\x04\x50"
                    rb"\xC7\x44\x24\x04\x06\x00\x00\x00\xE8....", re.S)
_PATCH = b"\xB0\x01\xC3"          # mov al,1 / ret
_ENABLE = b"enableLocalPhysXCore\x00"


def file_version(data: bytes):
    """(major, minor, bugfix, build) из ресурса версии dll или None."""
    i = data.find(b"\xBD\x04\xEF\xFE")
    if i < 0 or i + 16 > len(data):
        return None
    ms, ls = struct.unpack_from("<II", data, i + 8)
    v = (ms >> 16, ms & 0xFFFF, ls >> 16, ls & 0xFFFF)
    return v if v[0] else None


def cores_in_installer(data: bytes):
    """[(версия, байты PhysXCore.dll)] из всех cab внутри установщика PhysX (самораспаковывающийся exe)."""
    res, pos = [], 0
    while True:
        i = data.find(b"MSCF", pos)
        if i < 0 or i + 36 > len(data):
            break
        size = struct.unpack_from("<I", data, i + 8)[0]
        if size < 64 or i + size > len(data):
            pos = i + 4
            continue
        try:
            for name, blob in pzp_cab.parse(data, i):
                if name.lower().startswith("physxcore.dll"):
                    v = file_version(blob)
                    if v:
                        res.append((v, blob))
        except (pzp_cab.CabError, struct.error, ValueError, IndexError):
            pass
        pos = i + size
    return res


def pick_core(cores, loader_ver):
    """Core той же ветки SDK (major.minor.bugfix), что у загрузчика, с наибольшей сборкой."""
    if not loader_ver:
        return None
    same = [c for c in cores if c[0][:3] == loader_ver[:3]]
    return max(same, key=lambda c: c[0]) if same else None


def patch_loader(data: bytes):
    """-> (новые байты, статус): 'patched', 'already' или 'unknown' (загрузчик не того вида)."""
    if _ENABLE not in data:
        return data, "unknown"
    hits = [m.start() for m in _CHECK.finditer(data)]
    if len(hits) == 1:
        out = bytearray(data)
        out[hits[0]:hits[0] + 3] = _PATCH
        return bytes(out), "patched"
    if not hits and any(data[m.start():m.start() + 3] == _PATCH
                        and re.match(rb"\xA1....\x33\xC4\x89\x44\x24\x14", data[m.start() + 3:m.start() + 15], re.S)
                        for m in re.finditer(re.escape(_PATCH), data)):
        return data, "already"
    return data, "unknown"


def find_installer(app: Path):
    """Установщик PhysX внутри App (physx*.exe, чаще всего в _redist) или None."""
    try:
        for p in sorted(app.rglob("*.exe"), key=lambda x: (len(x.relative_to(app).parts), str(x).lower())):
            if "physx" in p.name.lower() and p.is_file():
                return p
    except OSError:
        pass
    return None


def find_loaders(app: Path):
    try:
        return sorted(p for p in app.rglob("*") if p.name.lower() == "physxloader.dll" and p.is_file())
    except OSError:
        return []


def apply(app: Path, log) -> bool:
    """Делает PhysX работоспособным без установки. True, если что-то изменено."""
    loaders = find_loaders(app)
    if not loaders:
        log("PhysX без админа: physxloader.dll в App не найден, игре это не нужно.")
        return False
    installer = find_installer(app)
    changed = False
    cores = None
    for ld in loaders:
        try:
            raw = ld.read_bytes()
        except OSError as e:
            log(f"PhysX: {ld.name} не прочитан: {e}")
            continue
        ver = file_version(raw)
        core = ld.parent / "PhysXCore.dll"
        if not core.exists():
            if installer is None:
                log(f"PhysX: рядом с {ld.name} нет PhysXCore.dll, а установщика PhysX внутри App не нашлось.")
                continue
            if cores is None:
                try:
                    cores = cores_in_installer(installer.read_bytes())
                except OSError as e:
                    log(f"PhysX: установщик не прочитан: {e}")
                    cores = []
            pick = pick_core(cores, ver)
            if not pick:
                log("PhysX: в установщике нет PhysXCore.dll нужной ветки"
                    + (f" ({'.'.join(map(str, ver))})." if ver else " (версия загрузчика не определена)."))
                continue
            try:
                core.write_bytes(pick[1])
            except OSError as e:
                log(f"PhysX: PhysXCore.dll не записан: {e}")
                continue
            log(f"PhysX: PhysXCore.dll {'.'.join(map(str, pick[0]))} из установщика положен рядом с {ld.name}.")
            changed = True
        new, status = patch_loader(raw)
        if status == "patched":
            try:
                orig = ld.with_name(ld.name + ".orig")
                if not orig.exists():
                    orig.write_bytes(raw)
                ld.write_bytes(new)
            except OSError as e:
                log(f"PhysX: {ld.name} не изменён: {e}")
                continue
            log(f"PhysX: в {ld.name} отключена привязка локального core к реестру и сетевой карте "
                f"(оригинал: {ld.name}.orig). Игра берёт PhysXCore.dll из своей папки, права администратора не нужны.")
            changed = True
        elif status == "unknown":
            log(f"PhysX: {ld.name} другого вида, не меняю. Если игра просит PhysX, поставьте его в систему.")
    return changed
