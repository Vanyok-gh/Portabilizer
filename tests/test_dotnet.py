""".NET в портативной папке: базовый рантайм вместе с Desktop, автозагрузка, установщики .NET.
Запуск: python tests/test_dotnet.py"""
import json
import sys
import tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import portabilizer_v8 as P  # noqa: E402
n = [0]


def check(c, m):
    if not c:
        print("ПРОВАЛ:", m); sys.exit(1)
    n[0] += 1


d = Path(tempfile.mkdtemp())
main = d / "app.exe"
main.write_bytes(b"MZ")
main.with_name("app.runtimeconfig.json").write_text(json.dumps(
    {"runtimeOptions": {"framework": {"name": "Microsoft.WindowsDesktop.App", "version": "10.0.0"}}}))
nopf = str(d / "nopf")
import os
os.environ.pop("DOTNET_ROOT", None)

out = []
missing = P.dotnet_check(main, d, out.append, program_files=nopf)
ps = (d / "Install_dotnet.ps1").read_text(encoding="utf-8")
check("-Runtime dotnet " in ps and "-Runtime windowsdesktop " in ps, "оба рантайма")
check(ps.index("-Runtime dotnet ") < ps.index("-Runtime windowsdesktop "), "базовый первым")
check(len(missing) == 2, "оба отмечены как отсутствующие")


def good(ps1):
    for name in ("Microsoft.NETCore.App", "Microsoft.WindowsDesktop.App"):
        (d / "dotnet" / "shared" / name / "10.0.1").mkdir(parents=True, exist_ok=True)
    return True


check(P.dotnet_check(main, d, out.append, program_files=nopf, runner=lambda p: False), "неудача видна")
check(any("не получилось" in x for x in out), "сообщение о неудаче")
check(P.dotnet_check(main, d, out.append, program_files=nopf, runner=good) == [], "после загрузки всё есть")
check(P.DOTNET_INSTALLER_RE.match("windowsdesktop-runtime-10.0.16-win-x64 (1).exe"), "установщик узнан")
check(not P.DOTNET_INSTALLER_RE.match("dotnet-tool.exe"), "обычный exe не задет")
src = d / "dotnet-runtime-10.0.0-win-x64.exe"
src.write_bytes(b"MZ")
log = []
check(P.portabilize(str(src), str(d), log.append) is False, "установщик не конвертируется")
check(any("установщик .NET" in x for x in log), "объяснение в журнале")
check(not list(d.glob("*_portable")), "папка не создаётся")
print(f"OK: {n[0]}")
