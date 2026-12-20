"""dgVoodoo2: набор обёрток по exe и создание dgVoodoo_fix. Запуск: python tests/test_dgvoodoo.py"""
import sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pzp_dgvoodoo as D
import portabilizer_v8 as P

n = 0
def ok(c, m=""):
    global n
    assert c, m
    n += 1

with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    app = t / "App"; app.mkdir()
    exe = app / "Old.exe"
    exe.write_bytes(b"MZ\0\0DDRAW.dll\0\0")
    ok(D.wanted_files(exe) == ["DDraw.dll", "D3DImm.dll"], D.wanted_files(exe))
    exe.write_bytes(b"MZ\0\0d3d8.dll\0\0")
    ok(D.wanted_files(exe) == ["D3D8.dll"], D.wanted_files(exe))
    exe.write_bytes(b"MZ\0\0nothing")
    ok(D.wanted_files(exe) == list(D.ALL), "без имён берём все")
    (app / "Engine.dll").write_bytes(b"MZ\0\0d3d8.dll\0\0")
    ok(D.wanted_files(exe, [app / "Engine.dll"]) == ["D3D8.dll"], "имя в dll рядом с exe")
    exe.write_bytes(b"MZ\0\0ddraw.dll\0\0d3d8.dll")
    ok(D.wanted_files(exe) == ["DDraw.dll", "D3DImm.dll", "D3D8.dll"], "оба набора без повторов")

    logs = []
    ok(D.write_fix(t, exe, logs.append, "x64") is False and not (t / "dgVoodoo_fix.bat").exists(), "x64: ничего не создаём")
    ok(D.write_fix(t, exe, logs.append, "x86") is True, "x86")
    ps = (t / "dgVoodoo_fix.ps1").read_text(encoding="utf-8")
    bat = (t / "dgVoodoo_fix.bat").read_text(encoding="utf-8")
    ok("@" not in ps.replace("@{", "").replace("@(", ""), "остались незаменённые метки: " + ps[:0])
    ok("'DDraw.dll', 'D3DImm.dll', 'D3D8.dll'" in ps and "api.github.com/repos/dege-diosg/dgVoodoo2" in ps, "файлы и адрес")
    ok("$dest = Join-Path $PSScriptRoot 'App'" in ps, "папка exe")
    ok("dgVoodoo_fix.ps1" in bat and "-ExecutionPolicy Bypass" in bat, "bat вызывает ps1")
    ok(ps.startswith("\ufeff"), "BOM для кириллицы в Windows PowerShell 5")
    ok(P.COMPAT_OPTIONS.get("dgvoodoo") is False, "по умолчанию выключено")
print(f"OK: {n} проверок")
