"""Проверка на вирусы через Microsoft Defender (MpCmdRun.exe). Своего антивируса нет.

Три исхода: "clean" (угроз не найдено, это не гарантия), "threats" и "failed" (проверить не удалось:
это НЕ «чисто»). Код 2 у MpCmdRun бывает и при угрозе, и при ошибке, поэтому разбирается вывод.
Подписи в выводе могут быть переведены Windows, поэтому разбор опирается на рамку списка угроз,
вид названия (Virus:DOS/Имя) и пути, а не на английские слова.
"""
import os
import re
import subprocess
from pathlib import Path

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
_BANNER = re.compile(r"^\s*<=+.*=+>\s*$", re.M)
_NAME = re.compile(r":\s+([A-Za-z][\w.\-]*:[\w.\-]+/\S+)\s*$")
_THREAT_LINE = re.compile(r"^\s*Threat\s*:\s+(\S.*?)\s*$")
_PATH = re.compile(r":\s+((?:\\\\\?\\)?(?:[A-Za-z]:\\|\\\\|/).*?)\s*$")
_ERROR = re.compile(r"failed with hr\b.*|\bhr\s*=\s*0x8[0-9a-f]{7}.*|0x8[0-9a-f]{7}.*", re.I)


class ScanStop(Exception):
    """Дальше идти нельзя: найдена угроза или проверка не удалась и пользователь не разрешил продолжать."""


class Result:
    def __init__(self, status, target, threats=(), files=(), reason=""):
        self.status, self.target = status, Path(target)
        self.threats, self.files, self.reason = list(threats), [Path(f) for f in files], reason


def find_mpcmdrun(env=None):
    """Самая новая копия из папки Platform, иначе обычная из Program Files. None - Defender не найден."""
    env = os.environ if env is None else env
    data, prog = env.get("ProgramData"), env.get("ProgramFiles")
    if data:
        found = list(Path(data, "Microsoft", "Windows Defender", "Platform").glob("*/MpCmdRun.exe"))
        if found:
            return max(found, key=lambda p: [int(n) for n in re.findall(r"\d+", p.parent.name)])
    if prog:
        exe = Path(prog, "Windows Defender", "MpCmdRun.exe")
        if exe.is_file():
            return exe
    return None


def parse(rc, output, target) -> Result:
    threats, paths = [], []
    banner = _BANNER.search(output)
    for line in output[banner.end():].splitlines() if banner else output.splitlines():
        name = _THREAT_LINE.match(line) or _NAME.search(line)
        if name:
            if name.group(1) not in threats:
                threats.append(name.group(1))
            continue
        path = _PATH.search(line) if banner else None
        if path:
            p = path.group(1).split("->")[0]          # угроза внутри архива: действуем с самим архивом
            p = p[4:] if p.startswith("\\\\?\\") else p
            if p not in paths:
                paths.append(p)
    if banner or threats:
        # если проверяли один файл, угроза в нём (имя в выводе может быть искажено кодировкой консоли)
        files = [target] if Path(target).is_file() else paths
        return Result("threats", target, threats or ["название не распознано"], files)
    err = _ERROR.search(output)
    if err:
        return Result("failed", target, reason=err.group(0).strip())
    if re.search(r"\bwas skipped\b", output, re.I):
        return Result("failed", target, reason="Defender пропустил файл, не проверив")
    if rc != 0 or not output.strip():
        tail = " ".join(output.split())[-300:]
        return Result("failed", target, reason=f"код возврата {rc}. {tail}".strip())
    return Result("clean", target)


def _run(cmd, job=None):
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
    if job:
        job.attach(proc)
    try:
        data = proc.communicate()[0]
    finally:
        if job:
            job.detach()
    return proc.returncode, data.decode("oem" if os.name == "nt" else "utf-8", errors="replace")


def scan(path, job=None, tool=None, runner=_run) -> Result:
    """Только проверка: Defender ничего не удаляет (-DisableRemediation)."""
    path = Path(path)
    tool = tool or find_mpcmdrun()
    if not tool:
        return Result("failed", path, reason="Microsoft Defender не найден")
    if not path.exists():
        return Result("failed", path, reason="файла нет на месте (возможно, его уже убрал антивирус)")
    try:
        rc, out = runner([str(tool), "-Scan", "-ScanType", "3", "-File", str(path.resolve()),
                          "-DisableRemediation"], job)
    except OSError as e:
        return Result("failed", path, reason=f"MpCmdRun не запустился: {e}")
    return parse(rc, out, path)


def _inside(f: Path, root: Path) -> bool:
    f, root = (os.path.normcase(os.path.realpath(x)) for x in (f, root))
    return f == root or f.startswith(root.rstrip(os.sep) + os.sep)


def threat_files(res: Result) -> list:
    """Файлы с угрозами, которые есть на диске и лежат внутри проверенного. Другие не трогаем."""
    return [f for f in res.files if f.is_file() and _inside(f, res.target)]


def delete(res: Result, log) -> None:
    files = threat_files(res)
    if not files:
        log("Не удалось определить, какие файлы удалять: ничего не удалено. Уберите их вручную.")
    for f in files:
        try:
            f.unlink()
            log(f"Удалён: {f}")
        except OSError as e:
            log(f"Не удалось удалить {f}: {e}")


def quarantine(res: Result, log, job=None, tool=None, runner=_run) -> None:
    """Повторная проверка уже с действиями Defender. Что делать с угрозой, решает сам Defender
    (обычно карантин), поэтому проверяем, исчез ли файл."""
    tool = tool or find_mpcmdrun()
    files = threat_files(res)
    if not tool or not files:
        log("Поместить в карантин не удалось: откройте «Безопасность Windows» и разберитесь вручную.")
        return
    for f in files:
        try:
            runner([str(tool), "-Scan", "-ScanType", "3", "-File", str(f.resolve())], job)
        except OSError as e:
            log(f"MpCmdRun не запустился: {e}")
        if f.exists():
            log(f"Defender не убрал файл, он на месте: {f}")
        else:
            log(f"Defender убрал файл: {f}. Проверьте «Безопасность Windows» > «Журнал защиты».")


def check(paths, log, prompt, job=None, scanner=scan, name="Microsoft Defender") -> None:
    """Проверяет пути по очереди. prompt("threats", Result) -> "delete" | "quarantine" | "continue" | "stop";
    prompt("failed", Result) -> True, если продолжать без проверки;
    prompt("suspicious", Result) -> True, если продолжать на свой риск. Нельзя продолжать - ScanStop."""
    for path in paths:
        log(f"Проверка {name}: {path}")
        res = scanner(path, job)
        if job and job.cancelled:
            return                                      # отмену обрабатывает вызывающий код
        if res.status == "clean":
            log("Угроз не найдено (это не гарантия безопасности).")
            continue
        if res.status == "failed":
            log(f"Проверить не удалось: {res.reason}")
            if prompt("failed", res) is True:
                log("Продолжаю БЕЗ проверки по вашему решению.")
                continue
            raise ScanStop("файл не проверен")
        if res.status == "suspicious":
            log("ПОДОЗРИТЕЛЬНЫЙ ФАЙЛ: " + ", ".join(res.threats))
            if prompt("suspicious", res) is True:
                log("Продолжаю с подозрительным файлом по вашему решению.")
                continue
            raise ScanStop("файл подозрительный")
        log("НАЙДЕНЫ УГРОЗЫ: " + ", ".join(res.threats))
        for f in res.files:
            log(f"  файл: {f}")
        choice = prompt("threats", res)
        if choice == "continue":
            log("Продолжаю несмотря на угрозы по вашему решению.")
            continue
        if choice == "delete":
            delete(res, log)
        elif choice == "quarantine":
            quarantine(res, log, job)
        raise ScanStop("найдены угрозы")
