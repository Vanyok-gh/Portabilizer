"""Java для переносимых программ без прав администратора.

Программа на Java (exe-обёртка Launch4j / exe4j / JSmooth или рядом лежат .jar) не запустится, если на
компьютере нет подходящей Java. Здесь:
  - needs_java: по признакам в exe и версии class-файлов в .jar решаем, какая Java нужна (8, 11, 17, 21);
  - java_present: уже есть подходящая Java (папка java рядом, JAVA_HOME или java в PATH);
  - write_install_script: Install_java.ps1/.bat качают открытую сборку Temurin (JRE, zip) с сайта Adoptium в
    папку java внутри портативной копии. Установщик и права администратора не нужны, Launch.bat сам подхватит java.
"""
import os
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

LTS = (8, 11, 17, 21)
DEFAULT_NEED = 17
LAUNCHER_TAGS = (b"Launch4j", b"launch4j", b"exe4j", b"JSmooth", b"javaw.exe")
ADOPTIUM = "https://api.adoptium.net/v3/binary/latest/{ver}/ga/windows/{arch}/jre/hotspot/normal/eclipse"


def is_java_launcher(data: bytes) -> bool:
    """exe-обёртка над Java (по строкам в файле)."""
    return any(k in data for k in LAUNCHER_TAGS)


def class_major(blob: bytes):
    """Версия формата class-файла (52 = Java 8, 55 = 11, 61 = 17, 65 = 21) или None."""
    if len(blob) >= 8 and blob[:4] == b"\xCA\xFE\xBA\xBE":
        return int.from_bytes(blob[6:8], "big")
    return None


def jar_java_version(path, limit=60) -> int:
    """Какая Java нужна jar-файлу: максимум по первым class-файлам (0, если не прочитался)."""
    best = 0
    try:
        with zipfile.ZipFile(path) as z:
            seen = 0
            for info in z.infolist():
                if not info.filename.endswith(".class") or info.filename.startswith("META-INF/versions/"):
                    continue
                with z.open(info) as f:
                    m = class_major(f.read(8))
                if m:
                    best = max(best, m - 44)
                seen += 1
                if seen >= limit:
                    break
    except (OSError, zipfile.BadZipFile, ValueError):
        return 0
    return best


def find_jars(app: Path, limit=40):
    try:
        out = []
        for p in app.rglob("*.jar"):
            out.append(p)
            if len(out) >= limit:
                break
        return out
    except OSError:
        return []


def lts_for(version: int) -> int:
    """Ближайшая долгосрочная Java не ниже нужной (но не выше 21)."""
    return next((v for v in LTS if v >= version), LTS[-1])


def needs_java(main_data: bytes, app: Path):
    """Нужная версия Java (одна из LTS) или None, если программа не похожа на Java-приложение."""
    jars = find_jars(app)
    if not is_java_launcher(main_data):
        return None
    need = max([jar_java_version(j) for j in jars] or [0])
    return lts_for(need) if need else DEFAULT_NEED


def _java_major(java_exe) -> int:
    try:
        out = subprocess.run([str(java_exe), "-version"], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return 0
    m = re.search(r'version "(\d+)(?:\.(\d+))?', out.stderr + out.stdout)
    if not m:
        return 0
    major = int(m.group(1))
    return int(m.group(2) or 0) if major == 1 else major       # 1.8.0 -> 8


def java_present(target: Path, need: int, environ=None, which=shutil.which, version_of=_java_major) -> bool:
    """Есть ли Java не ниже need: папка java рядом с программой, JAVA_HOME или java в PATH."""
    env = os.environ if environ is None else environ
    cands = [Path(target) / "java" / "bin" / "java.exe"]
    if env.get("JAVA_HOME"):
        cands.append(Path(env["JAVA_HOME"]) / "bin" / "java.exe")
    found = which("java")
    if found:
        cands.append(Path(found))
    return any(c.is_file() and version_of(c) >= need for c in cands)


def install_script(version: int, arch: str) -> str:
    """Install_java.ps1: качает JRE Temurin нужной версии в папку java рядом со скриптом."""
    url = ADOPTIUM.format(ver=version, arch="x32" if arch == "x86" else "x64")
    return ("$ErrorActionPreference = 'Stop'\n"
            "$ProgressPreference = 'SilentlyContinue'\n"
            "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12\n"
            "Set-Location -LiteralPath $PSScriptRoot\n"
            "$zip = Join-Path $PSScriptRoot 'java_runtime.zip'\n"
            "$tmp = Join-Path $PSScriptRoot 'java_tmp'\n"
            f"Invoke-WebRequest '{url}' -OutFile $zip -UseBasicParsing\n"
            "if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force }\n"
            "Expand-Archive -LiteralPath $zip -DestinationPath $tmp -Force\n"
            "$inner = Get-ChildItem -LiteralPath $tmp -Directory | Select-Object -First 1\n"
            "if (-not $inner) { throw 'В архиве нет папки с Java' }\n"
            "if (Test-Path -LiteralPath 'java') { Remove-Item -LiteralPath 'java' -Recurse -Force }\n"
            "Move-Item -LiteralPath $inner.FullName -Destination 'java'\n"
            "Remove-Item -LiteralPath $tmp -Recurse -Force\n"
            "Remove-Item -LiteralPath $zip -Force\n")


INSTALL_BAT = ("@echo off\nchcp 65001 >nul\n"
               'powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install_java.ps1"\n'
               "echo.\npause\n")


def java_check(main: Path, app: Path, target: Path, arch: str, log, main_data=None, runner=None, **kw):
    """Если программе нужна Java, которой нет, создаёт Install_java.bat/.ps1 (и по возможности запускает).
    Возвращает нужную версию, если Java так и не появилась, иначе None."""
    if main_data is None:
        try:
            main_data = Path(main).read_bytes()[:64 * 1024 * 1024]
        except OSError:
            return None
    need = needs_java(main_data, Path(app))
    if not need or java_present(Path(target), need, **kw):
        return None
    try:
        (Path(target) / "Install_java.ps1").write_text(install_script(need, arch), encoding="utf-8")
        (Path(target) / "Install_java.bat").write_text(INSTALL_BAT, encoding="utf-8")
    except OSError as e:
        log(f"Не удалось создать Install_java.bat: {e}")
        return need
    if runner:
        log(f"Нужна Java {need}, скачиваю в папку java рядом с программой...")
        if runner(Path(target) / "Install_java.ps1") and (Path(target) / "java" / "bin" / "java.exe").is_file():
            log("Java установлена в папку java, Launch.bat подхватит её сам.")
            return None
        log("Скачать Java не получилось (нет сети или скрипт заблокирован).")
    log(f"Нужна Java {need} для {Path(main).name}, а на этом компьютере подходящей не нашлось. "
        "Запустите Install_java.bat в папке результата: он скачает Java в папку java внутри портативной "
        "копии (права администратора не нужны), Launch.bat подхватит её сам.")
    return need
