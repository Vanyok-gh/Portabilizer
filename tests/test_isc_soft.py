"""InstallShield: несовпавший MD5 у файлов справки не валит распаковку, у остальных - валит."""
import hashlib, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pzp_isc as I

n = 0
def check(c, m):
    global n; assert c, "ПРОВАЛ: " + m; n += 1; print("OK   " + m)


class Fake(I.Cabinet):
    def __init__(self, data):
        self.data = data

    def _chunks(self, e):
        yield self.data


def entry(name, size, md5):
    return I.Entry(index=0, flags=0, size=size, comp=size, doff=1, md5=md5, name=name, dir="Help", volume=1)


with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    data = b"hello" * 20
    good = hashlib.md5(data).digest()
    wrong = hashlib.md5(b"other").digest()
    cab = Fake(data)

    r = cab.extract(entry("Thumbs.db", len(data), wrong), t / "a" / "Thumbs.db", soft=True)
    check(r and "Thumbs.db" in r and (t / "a" / "Thumbs.db").read_bytes() == data, "справка: файл остаётся, есть предупреждение")
    for nm in ("page.HTM", "logo.GIF"):
        check(cab.extract(entry(nm, len(data), wrong), t / "b" / nm, soft=True) is not None, nm + ": мягкая проверка")

    try:
        cab.extract(entry("Thumbs.db", len(data), wrong), t / "c" / "Thumbs.db")
        check(False, "без soft порча должна быть ошибкой")
    except I.ISCError:
        check(not (t / "c" / "Thumbs.db").exists(), "без soft ошибка, файл удалён (прежнее поведение)")

    for nm in ("game.exe", "data.pak", "movie.bik"):
        try:
            cab.extract(entry(nm, len(data), wrong), t / "d" / nm, soft=True)
            check(False, nm + ": порча не замечена")
        except I.ISCError:
            check(not (t / "d" / nm).exists(), nm + ": MD5 по-прежнему строгий, файл удалён")

    try:
        cab.extract(entry("Thumbs.db", len(data) + 5, good), t / "e" / "Thumbs.db", soft=True)
        check(False, "размер не тот")
    except I.ISCError:
        check(True, "неверный размер даже у справки - ошибка")

    check(cab.extract(entry("ok.htm", len(data), good), t / "f" / "ok.htm", soft=True) is None, "верный MD5: без предупреждения")
print(f"\nВсё в порядке ({n} проверок).")
