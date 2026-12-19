"""Набор vc120 содержит MFC/vcamp/vccorlib 2013 (12.0.40664), а имена MFC/ATL известны сканеру.
Запуск: python tests/test_vc120_mfc.py"""
import struct, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import portabilizer_v8 as P
import collect_redist as C
import pzp_cab

n = 0
def ok(c, m):
    global n
    assert c, m
    n += 1

NEED = {"msvcr120", "msvcp120", "vcomp120", "vcamp120", "vccorlib120",
        "mfc120", "mfc120u", "mfcm120", "mfcm120u"}
MACH = {"x86": 0x014C, "x64": 0x8664}
for arch in ("x86", "x64"):
    data = (ROOT / "dx" / f"vc120_{arch}.cab").read_bytes()
    files = dict(pzp_cab.parse(data, 0))
    ok({k[:-4] for k in files} == NEED, f"{arch}: состав {sorted(files)}")
    for name, blob in files.items():
        ok(C.pe_machine(blob) == MACH[arch], f"{arch}/{name}: не та разрядность")
idx = P.dx_index()
for arch in ("x86", "x64"):
    for name in NEED:
        ok((arch, name + ".dll") in idx, f"dx_index без {arch} {name}")
for name in ("mfc120", "mfc140u", "mfc100", "mfcm110", "atl100", "atl110", "vcamp120"):
    ok(P.runtime_family(name), f"{name} не входит в наборы")
ok(P.runtime_family("mfc120").endswith("2013") and P.runtime_family("mfc140").endswith("2015-2022"), "семейства")

with tempfile.TemporaryDirectory() as t:
    exe = Path(t) / "Tool.exe"
    exe.write_bytes(b"MZ\0\0 MFC120U.dll \0 vcomp120.dll \0")
    ok(P.scan_dx_names(exe) == {"mfc120u", "vcomp120"}, P.scan_dx_names(exe))
    # сборка набора прямо из установщика: имена F_CENTRAL_<имя>_<arch> во вложенных cab
    dll = bytearray(b"MZ" + b"\0" * 0x3E)
    dll[0x3C:0x40] = struct.pack("<I", 0x40)
    dll = bytes(dll) + b"PE\0\0" + struct.pack("<H", 0x014C) + b"\0" * 64
    inner = C.cab_write({"F_CENTRAL_mfc120_x86": dll, "F_CENTRAL_zzz_x86": dll})
    outer = C.cab_write({"a2": inner})
    bundle = Path(t) / "vcredist_x86.exe"
    bundle.write_bytes(b"MZ" + b"\0" * 100 + outer)
    got = C.bundle_dlls(bundle)
    ok(set(got) == {("x86", "mfc120.dll"), ("x86", "zzz.dll")}, sorted(got))
print(f"OK: {n} проверок")
