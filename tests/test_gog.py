"""Тома RAR установщика GOG: определение, пароль, имена томов. innoextract и 7-Zip подменены.
Запуск: python tests/test_gog.py"""
import shutil
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pzp_gog as G
n = [0]


def check(c, m):
    if not c:
        print("ПРОВАЛ:", m); sys.exit(1)
    n[0] += 1


tmp = Path(tempfile.mkdtemp())
try:
    setup = tmp / "setup_game_1.0.exe"; setup.write_bytes(b"MZ")
    check(G.rar_parts(setup) == [], "без .bin")
    b1, b2 = (tmp / f"setup_game_1.0-{i}.bin" for i in (1, 2))
    b1.write_bytes(b"idska32"); check(G.rar_parts(setup) == [], "обычная часть Inno не RAR")
    b1.write_bytes(b"Rar!one"); b2.write_bytes(b"Rar!two")
    check(G.rar_parts(setup) == [b1, b2], "два тома")
    check(G.password("1207660603") == "21eaee53c16a22713043525039fa919b", "пароль")
    for scheme, first in ((".part1.rar", "gog.part1.rar"), (".rar", "gog.rar")):
        calls = []

        def run(cmd, log):
            calls.append(cmd)
            if "--gog-game-id" in cmd:
                run.last = "1207660603"; return True
            f = Path(cmd[-1])
            if cmd[1] == "l":
                ok = f.name == first
                if ok:
                    check(sorted(x.read_bytes() for x in f.parent.iterdir()) == [b"Rar!one", b"Rar!two"], "ссылки")
                return ok
            return True
        check(G.extract(setup, tmp / "out", lambda m: None, run, "inno", "7z"), "распаковано " + scheme)
        check(calls[-1][1] == "x" and Path(calls[-1][-1]).name == first, "схема имён " + scheme)
        check(b1.exists() and b2.exists() and not list(tmp.glob("gog_parts_*")), ".bin целы, ссылки убраны")
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print(f"GOG: {n[0]} проверок пройдено")
