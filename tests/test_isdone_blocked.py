"""ISDone: проверка, запускается ли собранный распаковщик (политика может запрещать новые exe)."""
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pzp_isdone as D  # noqa: E402

fails = []


def check(cond, msg):
    print(("OK   " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


with mock.patch.object(D.subprocess, "run", side_effect=PermissionError(5, "Access is denied")):
    check(D.exe_can_run("x.exe") is False, "WinError 5 при запуске = exe не запускается")
with mock.patch.object(D.subprocess, "run", return_value=mock.Mock(returncode=3)):
    check(D.exe_can_run("x.exe") is True, "обычный запуск с кодом 3 = exe запускается")
with mock.patch.object(D.subprocess, "run", side_effect=D.subprocess.TimeoutExpired("x", 60)):
    check(D.exe_can_run("x.exe") is True, "запуск без ответа = exe запустился")
check("WinError 5" in D.BLOCKED_MESSAGE and "другом компьютере" in D.BLOCKED_MESSAGE,
      "сообщение объясняет причину и что делать")
check(not hasattr(D, "unpacker_command") and not hasattr(D, "POWERSHELL_RUNNER"),
      "запасной запуск через PowerShell убран")

print()
print("FAILED: %d" % len(fails) if fails else "ALL OK")
sys.exit(1 if fails else 0)
