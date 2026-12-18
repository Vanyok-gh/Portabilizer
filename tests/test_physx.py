"""PhysX без админа: core из установщика (цепочка cab) + исправление physxloader.dll."""
import struct
import sys
import tempfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import portabilizer_v8 as P  # noqa: E402
import pzp_physx as X  # noqa: E402

fails = []


def check(cond, msg):
    print(("OK   " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


def verinfo(v):
    return b"\xBD\x04\xEF\xFE" + struct.pack("<III", 0x10000, (v[0] << 16) | v[1], (v[2] << 16) | v[3])


def make_cab(name, payload):
    """Один файл, MSZIP, один блок."""
    co = zlib.compressobj(9, zlib.DEFLATED, -15)
    comp = b"CK" + co.compress(payload) + co.flush()
    fname = name.encode() + b"\0"
    coff = 36 + 8
    data_off = coff + 16 + len(fname)
    total = data_off + 8 + len(comp)
    head = b"MSCF" + struct.pack("<IIIIIBBHHHHH", 0, total, 0, coff, 0, 3, 1, 1, 1, 0, 0x1234, 0)
    folder = struct.pack("<IHH", data_off, 1, 1)
    cffile = struct.pack("<IIHHHH", len(payload), 0, 0, 0, 0, 0) + fname
    cfdata = struct.pack("<IHH", 0, len(comp), len(payload)) + comp
    return head + folder + cffile + cfdata


def core(v, tag):
    return b"MZ" + tag * 50 + verinfo(v) + b"end"


CHECK_FN = (b"\x83\xEC\x18\xA1\x10\xD0\x00\x10\x33\xC4\x89\x44\x24\x14\x8D\x44\x24\x04\x50"
            b"\xC7\x44\x24\x04\x06\x00\x00\x00\xE8\x20\xFF\xFF\xFF")


def loader(v=(2, 7, 1, 6), with_check=True):
    return (b"MZ" + b"\0" * 64 + (CHECK_FN if with_check else b"\x90" * len(CHECK_FN))
            + b"\x8D\x4C\x24\x08enableLocalPhysXCore\x00" + verinfo(v) + b"tail")


def installer(cores):
    return b"MZ" + b"\0" * 100 + b"".join(make_cab("PhysXCore.dll.GUID" + str(i), blob) for i, (_v, blob) in enumerate(cores)) + b"\0" * 50


# --- версия и выбор core
check(X.file_version(loader((2, 7, 1, 6))) == (2, 7, 1, 6), "версия из ресурса dll")
check(X.file_version(b"MZ nothing") is None, "нет ресурса версии - None")
cs = [((2, 5, 4, 0), core((2, 5, 4, 0), b"a")), ((2, 7, 1, 9), core((2, 7, 1, 9), b"b")),
      ((2, 7, 1, 7), core((2, 7, 1, 7), b"c")), ((2, 7, 3, 1), core((2, 7, 3, 1), b"d"))]
pick = X.pick_core(cs, (2, 7, 1, 6))
check(pick and pick[0] == (2, 7, 1, 9), "взят core той же ветки SDK с наибольшей сборкой (2.7.1.9)")
check(X.pick_core(cs, (2, 8, 0, 1)) is None, "ветки нет - None, чужую версию не подсовываем")
check(X.pick_core(cs, None) is None, "версия загрузчика неизвестна - None")

# --- cab в установщике
found = X.cores_in_installer(installer(cs))
check(sorted(v for v, _ in found) == sorted(v for v, _ in cs), "найдены все PhysXCore.dll цепочки cab")
check(any(b == core((2, 7, 1, 9), b"b") for _v, b in found), "байты core совпадают с исходными")

# --- патч загрузчика
new, st = X.patch_loader(loader())
check(st == "patched" and new[66:69] == b"\xB0\x01\xC3", "проверка заменена на mov al,1 / ret")
check(len(new) == len(loader()) and new[69:] == loader()[69:], "остальные байты не тронуты")
check(X.patch_loader(new)[1] == "already", "повторный патч - already")
check(X.patch_loader(loader(with_check=False))[1] == "unknown", "незнакомый загрузчик не меняем")
check(X.patch_loader(b"MZ other dll")[1] == "unknown", "не загрузчик - не меняем")

# --- apply на папке App
def make_app(inst=True, ld=True, core_present=False):
    app = Path(tempfile.mkdtemp()) / "App"
    (app / "_redist").mkdir(parents=True)
    if inst:
        (app / "_redist" / "PhysX_7.05.17_SystemSoftware.exe").write_bytes(installer(cs))
    if ld:
        (app / "physxloader.dll").write_bytes(loader())
    if core_present:
        (app / "PhysXCore.dll").write_bytes(b"mine")
    (app / "game.exe").write_bytes(b"MZ")
    return app


logs = []
a = make_app()
check(X.apply(a, logs.append), "apply: изменения сделаны")
check((a / "PhysXCore.dll").read_bytes() == core((2, 7, 1, 9), b"b"), "рядом с загрузчиком лежит core 2.7.1.9")
check((a / "physxloader.dll.orig").read_bytes() == loader(), "оригинал загрузчика сохранён как .orig")
check((a / "physxloader.dll").read_bytes()[66:69] == b"\xB0\x01\xC3", "загрузчик исправлен")
check(any("PhysXCore.dll" in l for l in logs) and not any("Traceback" in l for l in logs), "в журнале есть пояснение")
logs = []
check(not X.apply(a, logs.append), "повторный запуск ничего не меняет")
check((a / "physxloader.dll.orig").read_bytes() == loader(), ".orig не перезаписан")

b = make_app(core_present=True)
X.apply(b, [].append)
check((b / "PhysXCore.dll").read_bytes() == b"mine", "уже лежащий PhysXCore.dll не перезаписывается")
check((b / "physxloader.dll").read_bytes()[66:69] == b"\xB0\x01\xC3", "но загрузчик всё равно исправлен")

logs = []
c = make_app(inst=False)
check(not X.apply(c, logs.append) and not (c / "PhysXCore.dll").exists(), "без установщика core не создаётся")
check(any("установщика PhysX" in l for l in logs), "причина названа в журнале")
logs = []
d = make_app(ld=False)
check(not X.apply(d, logs.append), "нет physxloader.dll - ничего не делаем")

# --- галочка выключена по умолчанию
check(P.COMPAT_OPTIONS.get("physx_local") is False, "опция physx_local по умолчанию выключена")

if fails:
    print(f"\nПровалено: {len(fails)}")
    sys.exit(1)
print("\nВсё в порядке.")
