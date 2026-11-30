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

    # целиком: папка проекта как источник, в журнале есть предупреждение, сборка при этом проходит
    src = t / "Game"; project(src)
    logs = []
    ok = P.portabilize(str(src), str(t / "out"), logs.append, "auto", "")
    check(ok is True, f"папка собирается: {logs}")
    check(any("нет" in x.lower() and "Engine" in x for x in logs) or any("Engine" in x for x in logs),
          f"в журнале предупреждение про Engine: {logs}")
print(f"OK: {n} проверок")
