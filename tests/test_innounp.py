"""Запасной распаковщик для новых Inno Setup: innoextract не справился - берём innounp2."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import portabilizer_v8 as P

calls = []


def fake_run(cmd, log, ok_codes=(0,), job=None, track_progress=False):
    calls.append(cmd[0])
    if cmd[0] == "innoextract.exe":
        out = Path(cmd[cmd.index("-d") + 1])
        (out / "partial").mkdir()          # остатки неудачной попытки
        return False
    out = Path(next(c for c in cmd if c.startswith("-d"))[2:])
    for name in ("{app}/bin/game.exe", "{app}/data.db", "{tmp}/x.dll", "install_script.iss"):
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        (out / name).write_bytes(b"x")
    return True


P.run = fake_run
P.find_tool = lambda *names: names[0]

with tempfile.TemporaryDirectory() as d:
    out = Path(d) / "App"
    assert P.extract(Path(d) / "setup.exe", "inno", out, lambda m: None)
    assert calls == ["innoextract.exe", "innounp2.exe"]
    got = sorted(p.relative_to(out).as_posix() for p in out.rglob("*"))
    assert got == ["bin", "bin/game.exe", "data.db"], got

print("OK")
