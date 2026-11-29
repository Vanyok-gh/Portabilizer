"""Рендер DirectX 11 для игр на X-Ray 1.6: user.ltx создаётся только если его ещё нет."""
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


def game(r4=True, fsgame="$app_data_root$ = true| false| $fs_root$| _appdata_\\\r\n", user=None):
    app = Path(tempfile.mkdtemp()) / "App"
    (app / "bin").mkdir(parents=True)
    (app / "bin" / "xrEngine.exe").write_bytes(b"MZ")
    if r4:
        (app / "bin" / "xrRender_R4.dll").write_bytes(b"MZ")
    if fsgame is not None:
        (app / "fsgame.ltx").write_bytes(fsgame.encode("ascii"))
    if user is not None:
        (app / "_appdata_").mkdir()
        (app / "_appdata_" / "user.ltx").write_bytes(user)
    return app


logs = []
a = game()
check(P.ensure_xray_renderer(a, logs.append), "есть xrRender_R4.dll, user.ltx нет: создан")
check((a / "_appdata_" / "user.ltx").read_bytes() == b"renderer renderer_r4\r\n", "содержимое: renderer_r4, CRLF")
check(logs and "renderer_r1" in logs[0], "в журнале есть способ вернуть DirectX 9")
check(not P.ensure_xray_renderer(a, logs.append), "повторный вызов ничего не меняет")

a = game(user=b"renderer renderer_r2a\r\n")
check(not P.ensure_xray_renderer(a, logs.append)
      and (a / "_appdata_" / "user.ltx").read_bytes() == b"renderer renderer_r2a\r\n", "свой user.ltx не трогаем")
check(not P.ensure_xray_renderer(game(r4=False), logs.append), "нет xrRender_R4.dll (старая версия движка): ничего")
check(not P.ensure_xray_renderer(game(fsgame=None), logs.append), "нет fsgame.ltx: ничего")
check(not P.ensure_xray_renderer(game(fsgame="$app_data_root$ = true| false| C:\\Users\\x\\\r\n"), logs.append),
      "данные игры не в _appdata_: ничего")

b = Path(tempfile.mkdtemp()) / "App"
b.mkdir()
(b / "tool.exe").write_bytes(b"MZ")
check(not P.ensure_xray_renderer(b, logs.append), "не игра на X-Ray: ничего")

if fails:
    print(f"\nПровалено: {len(fails)}")
    sys.exit(1)
print("\nВсе проверки пройдены")
