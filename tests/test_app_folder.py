"""Готовая папка приложения (например, уже распакованная игра) как источник: копируется в App без установщика.
Запуск: python tests/test_app_folder.py"""
import sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pzp_multi
import portabilizer_v8 as P

n = 0
def check(c, m):
    global n; assert c, "ПРОВАЛ: " + m; n += 1

with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    game = t / "Game"
    (game / "bin").mkdir(parents=True)
    (game / "gamedata").mkdir()
    (game / "bin" / "engine.exe").write_bytes(b"MZ" + b"\0" * 2000)
    (game / "gamedata" / "data.txt").write_text("1")

    check(P.is_ready_app_folder(game), "папка с exe без установщика: готовая")
    txt = t / "Txt"; txt.mkdir(); (txt / "a.txt").write_text("1")
    check(not P.is_ready_app_folder(txt), "папка без exe не считается готовой")
    inst = t / "Inst"; inst.mkdir()
    (inst / "setup.exe").write_bytes(b"MZ" + b"\0" * 100 + b"Inno Setup Setup Data" + b"\0" * 1000000)
    check(not P.is_ready_app_folder(inst), "папка с установщиком Inno идёт прежним путём")

    # exe, который 7-Zip опознаёт как NSIS, но называется не по-установочному (лаунчер игры), папку не портит
    launcher = t / "Launch"; (launcher / "bin").mkdir(parents=True)
    (launcher / "bin" / "engine.exe").write_bytes(b"MZ" + b"\0" * 2000)
    (launcher / "Settings.exe").write_bytes(b"Nullsoft" + b"\0" * (600 * 1024))
    check(P.detect_type(launcher / "Settings.exe") == "nsis", "тестовый лаунчер опознан как nsis")
    check(P.is_ready_app_folder(launcher), "Settings.exe (nsis по сигнатуре) не делает папку установщиком")
    (launcher / "Setup.exe").write_bytes(b"Nullsoft" + b"\0" * (600 * 1024))
    check(not P.is_ready_app_folder(launcher), "Setup.exe (nsis) делает папку установщиком")

    # копирование настоящее: правка копии не меняет исходник
    dst = t / "copy"
    cnt = pzp_multi.copy_tree(game, dst)
    check(cnt == 2 and (dst / "gamedata" / "data.txt").read_text() == "1", "copy_tree копирует дерево")
    (dst / "gamedata" / "data.txt").write_text("2")
    check((game / "gamedata" / "data.txt").read_text() == "1", "правка копии не трогает исходник")
    try:
        pzp_multi.copy_tree(game, t / "c2", lambda: True)
        check(False, "остановка должна прерывать копирование")
    except InterruptedError:
        check(True, "остановка прерывает копирование")

    # целиком: папка -> <имя>_portable\App с содержимым, главный exe найден
    logs = []
    ok = P.portabilize(str(game), str(t / "out"), logs.append, "auto", "bin\\engine.exe")
    res = t / "out" / "Game_portable"
    check(ok is True, f"папка собирается: {logs}")
    check((res / "App" / "gamedata" / "data.txt").is_file() and (res / "App" / "bin" / "engine.exe").is_file(),
          "содержимое папки лежит в App")
    check((res / "Launch.bat").is_file(), "Launch.bat создан")
    check((game / "bin" / "engine.exe").is_file(), "исходная папка на месте")

    # полный путь к exe в исходной папке понимается как путь внутри App
    logs2 = []
    ok2 = P.portabilize(str(game), str(t / "out2"), logs2.append, "auto", str(game / "bin" / "engine.exe"))
    check(ok2 is True and not any("вне папки App" in x for x in logs2), f"полный путь исходника принят: {logs2}")
print(f"OK: {n} проверок")
