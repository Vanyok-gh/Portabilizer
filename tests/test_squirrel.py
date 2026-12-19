"""Squirrel.Windows: Setup.exe с вшитым пакетом читается без запуска."""
import io
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import portabilizer_v8 as P  # noqa: E402
import pzp_squirrel as S  # noqa: E402

n = 0
def check(c, m):
    global n; assert c, "ПРОВАЛ: " + m; n += 1; print("OK   " + m)


def nupkg(files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for k, v in files.items():
            z.writestr(k, v)
    return b.getvalue()


def setup_exe(path, nupkgs, trailing=b"\0" * 5000):
    outer = io.BytesIO()
    with zipfile.ZipFile(outer, "w", zipfile.ZIP_STORED) as z:
        z.writestr("RELEASES", "ABC App-1.0.0-full.nupkg 123\n")
        for name, blob in nupkgs.items():
            z.writestr(name, blob)
    Path(path).write_bytes(b"MZ" + b"\x90" * 3000 + outer.getvalue() + trailing)   # zip в ресурсе: после него ещё данные exe


FILES = {
    "[Content_Types].xml": "<x/>", "_rels/.rels": "<r/>", "package/services/metadata/core-properties/p.psmdcp": "m",
    "App.nuspec": "<n/>",
    "lib/net45/App.exe": b"MZ" + b"A" * 300, "lib/net45/My%20Lib.dll": b"dll",
    "lib/net45/sub/data.txt": b"hello", "lib/native/other.dll": b"other",
    "lib/net45/..%2f..%2fevil.txt": b"evil",
}

with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    exe = t / "App-Setup.exe"
    setup_exe(exe, {"App-1.0.0-full.nupkg": nupkg(FILES)})
    head = exe.read_bytes()[:4 * 1024 * 1024]
    check(S.looks_like_squirrel(head), "признак Squirrel: в начале exe zip с -full.nupkg")
    check(not S.looks_like_squirrel(b"MZ" + b"\0" * 5000), "обычный exe не принимается за Squirrel")
    check(P.detect_type(exe) == "squirrel", "detect_type: squirrel")
    plain = t / "plain.exe"; plain.write_bytes(b"MZ" + b"\x90" * 9000)
    check(P.detect_type(plain) == "plain", "detect_type: обычный exe остаётся plain")

    out = t / "App"; logs = []
    check(P.extract(exe, "squirrel", out, logs.append), "распаковка удалась")
    check((out / "App.exe").read_bytes().startswith(b"MZ"), "App.exe на месте, без lib/net45 в пути")
    check((out / "My Lib.dll").read_bytes() == b"dll", "%20 в имени превращён в пробел")
    check((out / "sub" / "data.txt").read_bytes() == b"hello", "вложенные папки сохранены")
    check(not (out / "other.dll").exists() and not (out / "App.nuspec").exists() and not (out / "[Content_Types].xml").exists(),
          "берётся только lib/net45, служебное не копируется")
    check(not list(t.rglob("evil.txt")), "имена с .. не выходят из папки")
    check(any("извлечено файлов" in l for l in logs), "итог в журнале")

    # несколько версий: берётся последняя по имени
    exe2 = t / "Two.exe"
    setup_exe(exe2, {"App-1.0.0-full.nupkg": nupkg({"lib/net45/App.exe": b"old"}),
                     "App-1.1.0-full.nupkg": nupkg({"lib/net45/App.exe": b"new"})})
    out2 = t / "O2"; P.extract(exe2, "squirrel", out2, [].append)
    check((out2 / "App.exe").read_bytes() == b"new", "при нескольких пакетах берётся последний")

    # только delta: понятная причина
    exe3 = t / "Delta.exe"; logs = []
    setup_exe(exe3, {"App-1.1.0-delta.nupkg": nupkg({"lib/net45/a": b"x"}), "App-1.0.0-full.nupkg.x": b"y"})
    check(not S.extract(exe3, t / "O3", logs.append) and logs, "нет -full.nupkg: отказ с пояснением")
    # без lib
    exe4 = t / "NoLib.exe"; logs = []
    setup_exe(exe4, {"App-1.0.0-full.nupkg": nupkg({"App.nuspec": "<n/>"})})
    check(not S.extract(exe4, t / "O4", logs.append) and any("lib" in l for l in logs), "нет lib: отказ с пояснением")
print(f"\nВсё в порядке ({n} проверок).")
