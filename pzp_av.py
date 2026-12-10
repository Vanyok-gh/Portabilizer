"""Подключение внешнего антивируса (например, MalwareTrace) по протоколу PROTOCOL.md.

Антивирус - отдельная программа. Портабилизер знает о ней только это:
  <av> --protocol                  -> JSON {"protocol": N, "name": "...", "version": "..."}
  <av> --check <путь> --json       -> JSON {"protocol": N, "status": "clean|suspicious|threat|failed",
                                            "reason": "...", "threats": [...], "files": [...]}
Коды выхода --check, если JSON не получен: 0 чисто, 1 подозрительно, 2 угроза, 3 не удалось.
Принимаются версии протокола PROTOCOL_MIN..PROTOCOL_MAX. Неизвестные поля JSON игнорируются,
поэтому новый антивирус с добавленными полями не ломает старый Портабилизер.
Нет антивируса, он не отвечает или версия не подходит - возвращается None, работает Defender.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pzp_defender
from pzp_defender import Result

PROTOCOL_MIN, PROTOCOL_MAX = 1, 10
HANDSHAKE_TIMEOUT = 20
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
EXIT_STATUS = {0: "clean", 1: "suspicious", 2: "threats", 3: "failed"}
WORDS = {"clean": "clean", "ok": "clean", "suspicious": "suspicious", "unknown": "suspicious",
         "threat": "threats", "threats": "threats", "infected": "threats", "malware": "threats",
         "failed": "failed", "error": "failed"}


class Antivirus:
    def __init__(self, path, name, version, protocol):
        self.path, self.name, self.version, self.protocol = Path(path), name, version, protocol

    def label(self):
        return f"{self.name} {self.version}".strip()


def command(path) -> list:
    path = str(path)
    if path.lower().endswith((".py", ".pyw")):
        return [sys.executable if not getattr(sys, "frozen", False) else "python", path]
    return [path]


def _run(cmd, job=None, timeout=None):
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            stdin=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
    if job:
        job.attach(proc)
    try:
        data = proc.communicate(timeout=timeout)[0]
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        raise
    finally:
        if job:
            job.detach()
    return proc.returncode, _decode(data)


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp1251"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            pass
    return data.decode("utf-8", errors="replace")


def _json(text):
    """Первый JSON-объект в выводе (перед ним антивирус мог напечатать лишнее)."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def candidates(settings=None, app_dir=None) -> list:
    out = []
    env = os.environ.get("PZ_ANTIVIRUS", "").strip()
    if env:
        out.append(Path(env))
    custom = (settings or {}).get("antivirus_path", "")
    if custom:
        out.append(Path(custom))
    folders = [Path(app_dir)] if app_dir else []
    local = os.environ.get("LOCALAPPDATA")
    if local:
        folders.append(Path(local) / "Programs" / "MalwareTrace")
    for folder in folders:
        for name in ("MalwareTrace.exe", "MalwareTrace/MalwareTrace.exe", "MalwareTrace.py"):
            out.append(folder / name)
    found = shutil.which("MalwareTrace")
    if found:
        out.append(Path(found))
    return [p for p in out if p.is_file()]


def handshake(path, runner=_run):
    """Antivirus или строка с причиной, почему не подошёл."""
    try:
        rc, out = runner(command(path) + ["--protocol"], None, HANDSHAKE_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"не ответил на --protocol ({e.__class__.__name__})"
    data = _json(out)
    if not data or "protocol" not in data:
        return "не отвечает по протоколу Портабилизера (нет поля protocol)"
    try:
        proto = int(data["protocol"])
    except (TypeError, ValueError):
        return "в ответе неверная версия протокола"
    if not PROTOCOL_MIN <= proto <= PROTOCOL_MAX:
        return f"версия протокола {proto} не поддерживается (нужна {PROTOCOL_MIN}-{PROTOCOL_MAX})"
    return Antivirus(path, str(data.get("name") or Path(path).stem), str(data.get("version") or ""), proto)


def find(log=None, settings=None, app_dir=None, runner=_run):
    """Первый подходящий антивирус или None. Причины отказа пишет в log."""
    if (settings or {}).get("antivirus_off"):
        return None
    for path in candidates(settings, app_dir):
        found = handshake(path, runner)
        if isinstance(found, Antivirus):
            return found
        if log:
            log(f"Антивирус {path} пропущен: {found}")
    return None


def _names(items) -> list:
    out = []
    for item in items or []:
        if isinstance(item, dict):
            item = item.get("name") or item.get("threat") or item.get("path") or ""
        if str(item).strip():
            out.append(str(item).strip())
    return out


def _paths(items) -> list:
    out = []
    for item in items or []:
        if isinstance(item, dict):
            item = item.get("path") or item.get("file") or ""
        if str(item).strip():
            out.append(str(item).strip())
    return out


def parse(rc, out, path) -> Result:
    data = _json(out)
    if data is None:
        status = EXIT_STATUS.get(rc)
        if status is None:
            return Result("failed", path, reason=f"антивирус не вернул результат (код {rc})")
        return Result(status, path, threats=[] if status == "clean" else ["см. антивирус"],
                      reason="" if status == "clean" else f"антивирус ответил кодом {rc}")
    try:
        proto = int(data.get("protocol", PROTOCOL_MIN))
    except (TypeError, ValueError):
        proto = -1
    if not PROTOCOL_MIN <= proto <= PROTOCOL_MAX:
        return Result("failed", path, reason=f"версия протокола {proto} не поддерживается")
    status = WORDS.get(str(data.get("status", "")).strip().lower())
    if status is None:
        status = EXIT_STATUS.get(rc, "failed")
        if status == "clean":                            # неизвестное слово не считаем «чисто»
            status = "failed"
    reason = str(data.get("reason") or "")
    if status == "failed" and not reason:
        reason = "антивирус не смог проверить"
    threats = _names(data.get("threats"))
    if status in ("suspicious", "threats") and not threats:
        threats = [reason or "без названия"]
    return Result(status, path, threats=threats, files=_paths(data.get("files")), reason=reason)


def scanner(av: Antivirus, runner=_run):
    """Функция для pzp_defender.check(scanner=...)."""
    def scan(path, job=None) -> Result:
        path = Path(path)
        if not path.exists():
            return Result("failed", path, reason="файла нет на месте")
        try:
            rc, out = runner(command(av.path) + ["--check", str(path.resolve()), "--json"], job, None)
        except OSError as e:
            return Result("failed", path, reason=f"антивирус не запустился: {e}")
        return parse(rc, out, path)
    scan.name = av.label()
    return scan


def open_gui(av: Antivirus) -> bool:
    """Открывает окно антивируса, чтобы пользователь разобрался с файлом там."""
    try:
        subprocess.Popen(command(av.path), stdin=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
        return True
    except OSError:
        return False
