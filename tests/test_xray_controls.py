"""Управление по умолчанию для игр на X-Ray: user.ltx без строк bind дополняется из default_controls.ltx."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import portabilizer_v8 as P  # noqa: E402

fails = []


def check(cond, msg):
    print(("OK   " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


BINDS = b"unbindall\nbind forward kW\nbind back kS\n"


def game(controls=True, dll=None, fsgame="$app_data_root$ = true| false| $fs_root$| _appdata_\\\r\n", user=None):
    app = Path(tempfile.mkdtemp()) / "App"
    (app / "bin").mkdir(parents=True)
    (app / "bin" / "xrEngine.exe").write_bytes(b"MZ")
    if fsgame is not None:
        (app / "fsgame.ltx").write_text(fsgame, encoding="ascii")
    if dll:
        (app / "bin" / dll).write_bytes(b"MZ")
    if controls:
        (app / "gamedata" / "config").mkdir(parents=True)
        (app / "gamedata" / "config" / "default_controls.ltx").write_bytes(BINDS)
    if user is not None:
        (app / "_appdata_").mkdir()
        (app / "_appdata_" / "user.ltx").write_bytes(user)
    return app


logs = []
a = game()
check(P.ensure_xray_controls(a, logs.append), "user.ltx нет, default_controls.ltx есть: создан")
b = (a / "_appdata_" / "user.ltx").read_bytes()
check(b"bind forward kW\r\n" in b and b"bind back kS\r\n" in b and b.endswith(b"\r\n"), "строки bind и CRLF")
check(not P.ensure_xray_controls(a, logs.append), "повторный вызов ничего не меняет")

r = game(user=b"renderer renderer_r4\r\n")
check(P.ensure_xray_controls(r, logs.append), "в user.ltx только рендер: управление добавлено")
b = (r / "_appdata_" / "user.ltx").read_bytes()
check(b.startswith(b"renderer renderer_r4\r\n") and b"bind forward kW" in b, "рендер сохранён, bind дописан")

u = game(user=b"bind forward kUP\r\n")
check(not P.ensure_xray_controls(u, logs.append), "управление игрока уже есть: не трогаем")
check((u / "_appdata_" / "user.ltx").read_bytes() == b"bind forward kUP\r\n", "содержимое не изменилось")

logs.clear()
n = game(controls=False)
check(not P.ensure_xray_controls(n, logs.append), "нет default_controls.ltx: ничего не создано")
check(not (n / "_appdata_" / "user.ltx").exists() and logs and "По умолчанию" in logs[0], "есть подсказка")
check(not P.ensure_xray_controls(game(fsgame=None), logs.append), "нет fsgame.ltx: ничего")
check(not P.ensure_xray_controls(game(fsgame="$app_data_root$ = true| false| C:\\Users\\x\\\r\n"), logs.append),
      "данные игры вне _appdata_: ничего")
e = Path(tempfile.mkdtemp()) / "App"
e.mkdir()
check(not P.ensure_xray_controls(e, logs.append), "не игра на X-Ray: ничего")

old15 = game(controls=False, dll="xrRender_R3.dll")
check(P.ensure_xray_controls(old15, logs.append), "X-Ray 1.5 без открытого default_controls.ltx: шаблон записан")
b = (old15 / "_appdata_" / "user.ltx").read_bytes()
check(b.startswith(b"unbindall\r\n") and b"bind forward kW\r\n" in b and b"bind wpn_fire mouse1\r\n" in b,
      "в шаблоне есть unbindall, ходьба и стрельба")
check(b"renderer" not in b and b"vid_mode" not in b and b"mm_net_srv_name" not in b, "чужих настроек в шаблоне нет")
r4 = game(controls=False, dll="xrRender_R4.dll")
check(not P.ensure_xray_controls(r4, logs.append), "версия с R4 (X-Ray 1.6): шаблон не применяется")

print("\nПровалов:", len(fails))
sys.exit(1 if fails else 0)
