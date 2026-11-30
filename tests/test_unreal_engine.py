"""Игра на Unreal Engine: папка проекта без Engine рядом даёт предупреждение, корень сборки нет.
Запуск: python tests/test_unreal_engine.py"""
import sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import portabilizer_v8 as P

n = 0
def check(c, m):
    global n; assert c, "ПРОВАЛ: " + m; n += 1

def project(d: Path):
    (d / "Binaries" / "Win64").mkdir(parents=True)
    (d / "Binaries" / "Win64" / "Game.exe").write_bytes(b"MZ" + b"\0" * 2000)
    (d / "Content" / "Paks").mkdir(parents=True)
    (d / "Content" / "Paks" / "Game-Windows.pak").write_bytes(b"1")

with tempfile.TemporaryDirectory() as t:
    t = Path(t)

    only = t / "only" / "App"; project(only)
    check(P.unreal_without_engine(only), "App - папка проекта без Engine: предупреждение")

    root = t / "root" / "App"; project(root / "Game"); (root / "Engine" / "Binaries").mkdir(parents=True)
    check(P.unreal_without_engine(root) is None, "корень сборки с Engine: без предупреждения")

    noeng = t / "noeng" / "App"; project(noeng / "Game")
    check(P.unreal_without_engine(noeng) == "Game", "проект в подпапке, Engine нет: предупреждение")

    plain = t / "plain" / "App"; (plain / "bin").mkdir(parents=True)
    (plain / "bin" / "x.exe").write_bytes(b"MZ" + b"\0" * 2000)
    check(P.unreal_without_engine(plain) is None, "обычная программа: без предупреждения")

    # целиком: папка проекта как источник, Engine рядом нет: в журнале предупреждение, сборка проходит
    solo = t / "solo"; src = solo / "Game"; project(src)
    logs = []
    ok = P.portabilize(str(src), str(t / "out"), logs.append, "auto", "")
    check(ok is True, f"папка собирается: {logs}")
    check(any("ВНИМАНИЕ" in x and "Engine" in x for x in logs), f"в журнале предупреждение про Engine: {logs}")

    # сборка Development (exe без -Shipping): корневой exe узнаётся как Unreal, Launch.bat запускает exe проекта
    build = t / "Build"; project(build / "Game"); (build / "Engine" / "Binaries" / "ThirdParty").mkdir(parents=True)
    (build / "Engine" / "Binaries" / "ThirdParty" / "x.dll").write_bytes(b"1")
    (build / "Game.exe").write_bytes(b"MZ" + b"\0" * 4000)
    check(P.unreal_rank(build / "Game.exe") == 2, "корневой exe сборки Development: Unreal")
    check(P.unreal_rank(build / "Game" / "Binaries" / "Win64" / "Game.exe") == 1, "exe проекта: Unreal, второй сорт")
    check(P.unreal_shipping(build / "Game.exe") == build / "Game" / "Binaries" / "Win64" / "Game.exe",
          "запускаем exe из Binaries без -Shipping")
    logs = []
    ok = P.portabilize(str(build), str(t / "out2"), logs.append, "auto", "")
    res = t / "out2" / "Build_portable"
    bat = (res / "Launch.bat").read_text(encoding="utf-8") if (res / "Launch.bat").exists() else ""
    check(ok is True and "Game\\Binaries\\Win64\\Game.exe" in bat, f"Launch.bat запускает exe проекта: {logs}")
    check(not any("ВНИМАНИЕ" in x for x in logs), "корень сборки без предупреждения")

    # папка проекта, Engine лежит рядом с ней: берутся обе, имя проекта сохраняется
    side = t / "side"; project(side / "Game"); (side / "Engine" / "Binaries" / "ThirdParty").mkdir(parents=True)
    (side / "Engine" / "Binaries" / "ThirdParty" / "x.dll").write_bytes(b"1")
    logs = []
    ok = P.portabilize(str(side / "Game"), str(t / "out3"), logs.append, "auto", "")
    res = t / "out3" / "Game_portable"
    bat = (res / "Launch.bat").read_text(encoding="utf-8") if (res / "Launch.bat").exists() else ""
    check(ok is True, f"папка проекта с соседней Engine собирается: {logs}")
    check((res / "App" / "Game" / "Content" / "Paks" / "Game-Windows.pak").is_file()
          and (res / "App" / "Engine" / "Binaries" / "ThirdParty" / "x.dll").is_file(),
          "в App лежат Game\\ и Engine\\")
    check("Game\\Binaries\\Win64\\Game.exe" in bat, f"Launch.bat запускает exe в папке проекта: {bat}")
    check(not any("ВНИМАНИЕ" in x for x in logs), f"Engine найдена: без предупреждения: {logs}")
print(f"OK: {n} проверок")
