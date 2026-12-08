"""Установщики GOG, у которых игра лежит в <имя>-1.bin, -2.bin... - это тома RAR с паролем.

Пароль - MD5 от ID игры из самого установщика (так же делает innoextract --gog). Сам innoextract для
многотомного архива создаёт символические ссылки, а на них в Windows нужны права администратора,
поэтому здесь жёсткие ссылки (права не нужны) и распаковка через 7-Zip.
"""
import hashlib
import os
import re
import shutil
import tempfile
from pathlib import Path


def rar_parts(setup: Path) -> list:
    """Тома по порядку, если <имя>-1.bin начинается с подписи RAR. Иначе пустой список."""
    setup = Path(setup)
    parts = []
    while (p := setup.with_name(f"{setup.stem}-{len(parts) + 1}.bin")).is_file():
        parts.append(p)
    try:
        with open(parts[0], "rb") as f:
            return parts if f.read(4) == b"Rar!" else []
    except (IndexError, OSError):
        return []


def password(game_id: str) -> str:
    return hashlib.md5(game_id.encode("utf-8")).hexdigest()


def _names(count):
    """У RAR две схемы имён томов, какая использована, заранее неизвестно."""
    width = len(str(count))
    yield [f"gog.part{i:0{width}d}.rar" for i in range(1, count + 1)]
    yield ["gog.rar"] + [f"gog.r{i:02d}" for i in range(count - 1)]


def _link(src, dst, log):
    try:
        os.link(src, dst)
    except OSError:
        log(f"Жёсткую ссылку создать нельзя, копирую {src.name} (займёт место на диске).")
        shutil.copy2(src, dst)


def extract(setup: Path, out: Path, log, run, innoextract, sevenzip) -> bool:
    """run(cmd, log) -> bool, как в основной программе; вывод последней команды в run.last."""
    parts = rar_parts(setup)
    if not run([innoextract, "--silent", "--gog-game-id", str(setup)], log):
        log("GOG: не удалось прочитать ID игры из установщика.")
        return False
    ids = [x.strip() for x in run.last.splitlines() if re.fullmatch(r"\s*\d+\s*", x)]
    if not ids:
        log("GOG: в установщике нет ID игры, пароль к архиву получить нельзя.")
        return False
    pw = "-p" + password(ids[-1])
    for names in _names(len(parts)):
        try:                                   # рядом с .bin, чтобы жёсткие ссылки были на том же диске
            work = Path(tempfile.mkdtemp(prefix="gog_parts_", dir=Path(setup).parent))
        except OSError:
            work = Path(tempfile.mkdtemp(prefix="gog_parts_", dir=out))
        try:
            for src, name in zip(parts, names):
                _link(src, work / name, log)
            first = str(work / names[0])
            if run([sevenzip, "l", pw, first], log):
                return run([sevenzip, "x", "-y", "-bsp1", pw, f"-o{out}", first], log)
        except OSError as e:
            log(f"GOG: не удалось подготовить тома: {e}")
            return False
        finally:
            shutil.rmtree(work, ignore_errors=True)    # удаляются только ссылки, .bin остаются
    log("GOG: 7-Zip не смог открыть архив из .bin.")
    return False
