"""Запасной запуск распаковщика ISDone через PowerShell, когда политика запрещает запуск собранного exe.
Сам PowerShell и Windows здесь не запускаются: проверяется текст скрипта и выбор команды."""
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pzp_isdone as D  # noqa: E402

fails = []


def check(cond, msg):
    print(("OK   " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


# --- текст скрипта
t = D.powershell_launcher_text(Path(r"C:\Users\x\ISDone_work\src\Unpacker.cs"))
check("Add-Type" in t, "скрипт собирает код через Add-Type")
check("typeof(UnpackerForm).GetMethod(\"Main\"" in t, "раннер вызывает Main класса UnpackerForm")
check("64 * 1024 * 1024" in t and "SetApartmentState" in t, "Main идёт в STA-потоке с большим стеком")
check("exit [int][PzpRunner]::Run([string[]]$args)" in t, "код выхода Main передаётся наружу")
check(t.count("@'") == 1 and "\r\n'@\r\n" in t, "here-string закрыт в начале строки")
check("System.Windows.Forms" in t, "подключена System.Windows.Forms")
check(r"ReadAllText('C:\Users\x\ISDone_work\src\Unpacker.cs')" in t, "путь к исходнику подставлен")
t2 = D.powershell_launcher_text(Path(r"C:\Users\O'Neil\src\Unpacker.cs"))
check(r"ReadAllText('C:\Users\O''Neil\src\Unpacker.cs')" in t2, "апостроф в пути удваивается")
check("UnpackerForm" in D.UNPACKER_SOURCE and "static int Main(string[] args)" in D.UNPACKER_SOURCE,
      "в исходнике есть класс UnpackerForm и Main(string[] args)")

# --- exe_can_run
with mock.patch.object(D.subprocess, "run", side_effect=PermissionError(5, "Access is denied")):
    check(D.exe_can_run("x.exe") is False, "WinError 5 при запуске = exe не запускается")
with mock.patch.object(D.subprocess, "run", return_value=mock.Mock(returncode=3)):
    check(D.exe_can_run("x.exe") is True, "обычный запуск с кодом 3 = exe запускается")
with mock.patch.object(D.subprocess, "run", side_effect=D.subprocess.TimeoutExpired("x", 60)):
    check(D.exe_can_run("x.exe") is True, "запуск без ответа = exe запустился")

# --- unpacker_command
msgs = []
work = Path(tempfile.mkdtemp())
(work / "src").mkdir()
with mock.patch.object(D, "exe_can_run", return_value=True):
    r = D.unpacker_command(work / "u.exe", work, msgs.append)
check(r == [str(work / "u.exe")] and not msgs, "exe запускается: команда без PowerShell, без сообщений")

with mock.patch.object(D, "exe_can_run", return_value=False), \
        mock.patch.object(D, "find_powershell32", return_value=r"C:\Windows\SysWOW64\WindowsPowerShell\v1.0\powershell.exe"):
    r = D.unpacker_command(work / "u.exe", work, msgs.append)
check(r is not None and r[0].endswith("powershell.exe") and "-STA" in r and r[-1].endswith("run_unpacker.ps1"),
      "exe заблокирован: команда через 32-битный PowerShell в режиме STA")
check((work / "run_unpacker.ps1").is_file(), "скрипт записан в рабочую папку")
check(any("WinError 5" in m for m in msgs), "в журнал попало объяснение")

msgs = []
with mock.patch.object(D, "exe_can_run", return_value=False), mock.patch.object(D, "find_powershell32", return_value=None):
    r = D.unpacker_command(work / "u.exe", work, msgs.append)
check(r is None and any("запасной запуск невозможен" in m for m in msgs), "нет PowerShell: честный отказ с сообщением")

print()
print("FAILED: %d" % len(fails) if fails else "ALL OK")
sys.exit(1 if fails else 0)
