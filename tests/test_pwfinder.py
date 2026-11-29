"""Поиск пароля архивов в скрипте установщика: разбор строковых констант IFPS, hex пароля, archives.cfg.
innounp и распаковка работают только в Windows и здесь подменяются."""
import struct
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pzp_pwfinder as W  # noqa: E402
import pzp_isdone as D  # noqa: E402

fails = []


def check(cond, msg):
    print(("OK   " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


def lit_u(s):
    hdr = bytearray(11)
    hdr[5], hdr[6] = 0x60, 1
    return bytes(hdr) + struct.pack("<i", len(s)) + s.encode("utf-16le")


def lit_a(b):
    hdr = bytearray(11)
    hdr[5], hdr[6] = 0x60, 1
    return bytes(hdr) + struct.pack("<i", len(b)) + b


PAD = b"IFPS" + b"\x00" * 12
TAIL = b"\x00" * 20

# --- Unicode-скрипт: пароль выводится текстом, hex в ANSI
data = PAD + lit_u("{tmp}\\arc.ini") + lit_u("MyPass123") + lit_u("{src}\\data-1.bin") + TAIL
cs = W.candidates_from_script(data)
check(len(cs) == 1 and cs[0]["password_text"] == "MyPass123" and cs[0]["password_printable"],
      "Unicode-скрипт: пароль найден и печатный")
check(cs[0]["password_hex"] == b"MyPass123".hex().upper(), "Unicode-скрипт: hex в ANSI, без нулевых байтов")
check(W.is_printable_pw("u", "abc".encode("utf-16le")) and not W.is_printable_pw("u", b"")
      and not W.is_printable_pw("u", "пароль".encode("utf-16le")), "is_printable_pw: Unicode по тексту")

# --- ANSI-скрипт с непечатными байтами (как в реальных репаках)
pw = bytes.fromhex("03050304030517050334353837")
data = PAD + lit_a(b"arc.ini") + lit_a(pw) + lit_a(b"{src}\\data.bin") + TAIL
cs = W.candidates_from_script(data)
check(len(cs) == 1 and cs[0]["password_hex"] == pw.hex().upper() and not cs[0]["password_printable"],
      "ANSI-скрипт: непечатный пароль возвращается в hex")

# --- два конфига с одним паролем дают один вариант
data = (PAD + lit_u("{tmp}\\arc.ini") + lit_u("Pw1") + lit_u("{src}\\data.bin")
        + lit_u("{tmp}\\arc2.ini") + lit_u("Pw1") + lit_u("{src}\\data1.bin") + TAIL)
check(len(W.candidates_from_script(data)) == 1, "одинаковые пароли схлопываются")

# --- пустой пароль и скрипт без связки
data = PAD + lit_u("{tmp}\\arc.ini") + lit_u("") + lit_u("{src}\\data.bin") + TAIL
check(W.candidates_from_script(data) == [], "пустой пароль не считается найденным")
check(W.candidates_from_script(b"MZ" + b"\x00" * 200) == [], "мусор вместо скрипта: ничего не найдено")

# --- records.inf не архив: имя файла движка рядом с ним не пароль; пароль общий для нескольких архивов важнее
pw = bytes.fromhex("03050304030517050334353837")
data = (PAD + lit_a(b"arc.ini") + lit_a(b"CLS-srep.dll") + lit_a(b"{src}\\records.inf")
        + lit_a(b"{tmp}\\arc.ini") + lit_a(pw) + lit_a(b"{src}\\data.bin")
        + lit_a(b"{tmp}\\arc.ini") + lit_a(pw) + lit_a(b"{src}\\data1.bin") + TAIL)
cs = W.candidates_from_script(data)
check(len(cs) == 1 and cs[0]["password_hex"] == pw.hex().upper(),
      "records.inf отброшен, найден пароль архивов data*.bin")
data = (PAD + lit_a(b"{tmp}\\arc.ini") + lit_a(b"Once") + lit_a(b"{src}\\a.bin")
        + lit_a(b"{tmp}\\arc.ini") + lit_a(b"Twice") + lit_a(b"{src}\\b.bin")
        + lit_a(b"{tmp}\\arc.ini") + lit_a(b"Twice") + lit_a(b"{src}\\c.bin") + TAIL)
check([c["password_text"] for c in W.candidates_from_script(data)] == ["Twice", "Once"],
      "чаще встречающийся пароль идёт первым")

# --- archives.cfg читается pzp_isdone
txt = W.cfg_text("0A0B", ["data.bin", "data1.bin"])
r = D.parse_repack_cfg(txt)
check(r["password_hex"] == "0A0B" and r["archives"] == ["data.bin", "data1.bin"], "cfg_text: читается parse_repack_cfg")
check(D.parse_repack_cfg(W.cfg_text("0A0B"))["archives"] is None, "cfg_text: без архивов строка Archives не пишется")

# --- external_archives: части самого установщика не архивы репака
d = Path(tempfile.mkdtemp())
for n in ("setup.exe", "setup-1.bin", "setup-2.bin", "data.bin", "data1.bin"):
    (d / n).write_bytes(b"x")
check(W.external_archives(d, d / "setup.exe") == ["data.bin", "data1.bin"], "external_archives: без частей setup-N.bin")


# --- autofind_cfg целиком: innounp подменён, кладёт CompiledCode.bin
def make_run(script_bytes):
    def run_fn(cmd, log, ok_codes=(0,)):
        out = Path([c for c in cmd if str(c).startswith("-d")][0][2:])
        (out / "sub").mkdir(parents=True, exist_ok=True)
        (out / "sub" / "CompiledCode.bin").write_bytes(script_bytes)
        return True
    return run_fn


logs = []
script = PAD + lit_u("{tmp}\\arc.ini") + lit_u("MyPass123") + lit_u("{src}\\data.bin") + TAIL
p = W.autofind_cfg(d / "setup.exe", logs.append, make_run(script), lambda *n: "innounp.exe")
cfg = D.parse_repack_cfg(D.read_cfg_text(p)) if p else {}
check(p == d / "archives.cfg" and cfg.get("password_hex") == b"MyPass123".hex().upper()
      and cfg.get("archives") == ["data.bin", "data1.bin"], "autofind_cfg: archives.cfg записан с паролем и архивами")
check(D.find_repack_cfg(d) == d / "archives.cfg", "autofind_cfg: файл находит find_repack_cfg")

d2 = Path(tempfile.mkdtemp())
(d2 / "setup.exe").write_bytes(b"x")
check(W.autofind_cfg(d2 / "setup.exe", logs.append, make_run(b"\x00" * 100), lambda *n: "innounp.exe") is None
      and not (d2 / "archives.cfg").exists(), "autofind_cfg: пароля нет - файл не создаётся")
check(W.autofind_cfg(d2 / "setup.exe", logs.append, make_run(script), lambda *n: None) is None,
      "autofind_cfg: без innounp - None, без исключений")

if fails:
    print(f"\nПровалено: {len(fails)}")
    sys.exit(1)
print("\nВсе проверки пройдены")
