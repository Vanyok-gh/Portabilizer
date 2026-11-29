"""Поиск пароля архивов репака Inno Setup / ISDone в скрипте установщика.

Скрипт установщика (CompiledCode.bin, скомпилированный Pascal Script) вызывает функции ISDone и передаёт им
конфигурацию архивов (arc.ini) и пароль. Здесь пароль достаётся из строковых констант скрипта эвристикой:
после имени arc*.ini в пуле строк идёт пароль, а рядом - имя архива.

Модуль без интерфейса и без зависимостей от основной программы: запуск процессов и поиск утилит передаются
функциями, как в pzp_isdone. Разбор байтов проверяется тестами без Windows; распаковку скрипта делает innounp."""
import re
import shutil
import struct
import tempfile
from pathlib import Path

CFG_FILE = "archives.cfg"
ARC_EXTS = (".bin", ".arc", ".data", ".pak", ".001", ".7z", ".rar", ".dat", ".cab", ".freearc")
OPS_HINT = ("ISArcExtract", "ISSrepExtract", "ISPrecompExtract", "ISxDeltaExtract",
            "IS7zipExtract", "ISRarExtract", "ISExec", "ISDoneInit")
MAX_CANDIDATES = 5          # сколько разных паролей показывать, больше - скорее всего мусор


def extract_literals(d: bytes) -> list:
    """Строковые константы скрипта IFPS: список (смещение, 'a' ANSI | 'u' UTF-16, байты)."""
    i, n = 0, len(d) - 15
    out = []
    while i < n:
        if (d[i] == 0 and d[i + 1] == 0 and d[i + 5] in (0x60, 0x40, 0x00, 0x20)
                and d[i + 6] == 1 and d[i + 8] == 0 and d[i + 9] == 0 and d[i + 10] == 0):
            ln = struct.unpack_from("<i", d, i + 11)[0]
            if 0 < ln < 260 and i + 15 + 2 * ln <= len(d):
                raw = d[i + 15: i + 15 + 2 * ln]
                if all(raw[k] == 0 for k in range(1, len(raw), 2)):
                    out.append((i, "u", raw))
                    i += 15 + 2 * ln
                    continue
            if 0 <= ln < 260 and i + 15 + ln <= len(d):
                out.append((i, "a", d[i + 15: i + 15 + ln]))
                i += 15 + ln
                continue
        i += 1
    return out


def decode_text(kind: str, b: bytes) -> str:
    return b.decode("utf-16le", "replace") if kind == "u" else b.decode("cp1251", "replace")


def is_printable_pw(kind: str, b: bytes) -> bool:
    """Пароль из печатных ASCII-символов. Для Unicode-строк проверяется декодированный текст, а не сырые
    байты UTF-16 (у них каждый второй байт нулевой)."""
    if kind == "u":
        text = decode_text(kind, b)
        return bool(text) and all(32 <= ord(ch) < 127 for ch in text)
    return b.isascii() and all(32 <= c < 127 for c in b)


def password_hex(kind: str, b: bytes) -> str:
    """Пароль в hex так, как его ждёт распаковщик (ISDone работает с ANSI). Unicode-строка переводится в ANSI;
    если в ней есть символы вне cp1251, остаются исходные байты UTF-16."""
    if kind == "u":
        try:
            return decode_text(kind, b).encode("cp1251").hex().upper()
        except UnicodeEncodeError:
            return b.hex().upper()
    return b.hex().upper()


def get_imports(d: bytes) -> list:
    return [n for n in OPS_HINT if n.encode() in d]


def find_calls(d: bytes):
    """Связки (конфиг, архив, пароль) в скрипте. Возвращает (список связок, все строки).
    Связка 'strict': пароль идёт сразу за arc*.ini. Связка 'heuristic' (если strict нет): короткая печатная
    строка рядом с именем архива, менее надёжна."""
    lits = extract_literals(d)
    calls = []
    for k, (_off, kind, b) in enumerate(lits):
        s = decode_text(kind, b)
        if (s.startswith("{") and s.lower().endswith(".ini")) or s.lower() in ("arc.ini", "records.ini"):
            nxt = lits[k + 1] if k + 1 < len(lits) else None
            arc = None
            for j in range(k + 1, min(k + 9, len(lits))):
                t = decode_text(lits[j][1], lits[j][2])
                if t.startswith("{src}") or any(t.lower().endswith(ext) for ext in ARC_EXTS):
                    arc = t
                    break
            if nxt and arc:
                calls.append({"kind": "strict", "cfg": s, "archive": arc,
                              "password_hex": password_hex(nxt[1], nxt[2]),
                              "password_text": decode_text(nxt[1], nxt[2]),
                              "password_printable": is_printable_pw(nxt[1], nxt[2])})

    if not calls and get_imports(d):
        for k, (_off, kind, b) in enumerate(lits):
            t = decode_text(kind, b)
            if t.startswith("{src}\\") or any(t.lower().endswith(ext) for ext in ARC_EXTS):
                for j in range(max(0, k - 4), min(len(lits), k + 5)):
                    if j == k:
                        continue
                    ck, cb = lits[j][1], lits[j][2]
                    ct = decode_text(ck, cb)
                    if not ct or ct.startswith("{") or "\\" in ct or "/" in ct:
                        continue
                    if 3 <= len(ct) <= 64 and is_printable_pw(ck, cb):
                        calls.append({"kind": "heuristic", "cfg": "", "archive": t,
                                      "password_hex": password_hex(ck, cb), "password_text": ct,
                                      "password_printable": True})
                        break
    return calls, lits


def candidates_from_script(data: bytes) -> list:
    """Различные непустые пароли из скрипта, надёжные связки раньше эвристических."""
    calls, _ = find_calls(data)
    # records.inf - список архивов, а не архив: рядом с ним стоит имя файла движка, а не пароль
    calls = [c for c in calls if not c["archive"].lower().endswith(".inf")]
    counts = {}
    for c in calls:
        counts[c["password_hex"]] = counts.get(c["password_hex"], 0) + 1
    # надёжные связки раньше эвристических, затем те пароли, что встречаются у большего числа архивов
    calls.sort(key=lambda c: (c["kind"] != "strict", -counts[c["password_hex"]]))
    out, seen = [], set()
    for c in calls:
        h = c["password_hex"]
        if not h or h in seen:
            continue
        seen.add(h)
        out.append(c)
    return out[:MAX_CANDIDATES]


def find_scripts(folder) -> list:
    """CompiledCode*.bin в папке и подпапках (куда их положил innounp)."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.rglob("*") if p.is_file() and "compiledcode" in p.name.lower())


def find_passwords(setup, log, run_fn, find_tool) -> list:
    """Достаёт скрипт из установщика через innounp и ищет в нём пароль. Возвращает список связок
    (лучшая первой), пустой список - если пароль не нашёлся. innounp нужен: без него скрипт внутри
    сжатого блока установщика не прочитать."""
    innounp = find_tool("innounp.exe")
    if not innounp:
        log("Поиск пароля: нужен innounp.exe (положите рядом или в tools/).")
        return []
    tmp = Path(tempfile.mkdtemp(prefix="pzp_pw_"))
    try:
        log("Ищу пароль архивов в скрипте установщика.")
        run_fn([innounp, "-x", "-m", "-y", f"-d{tmp}", str(setup)], log)
        scripts = find_scripts(tmp)
        if not scripts:
            log("Поиск пароля: скрипт установщика (CompiledCode) не извлечён.")
            return []
        found, seen = [], set()
        for sp in scripts:
            try:
                data = sp.read_bytes()
            except OSError as e:
                log(f"Поиск пароля: не прочитать {sp.name}: {e}")
                continue
            for c in candidates_from_script(data):
                if c["password_hex"] not in seen:
                    seen.add(c["password_hex"])
                    found.append(c)
        return found[:MAX_CANDIDATES]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def cfg_text(password_hex_value: str, archives=None) -> str:
    """Текст archives.cfg в том виде, как его читает pzp_isdone.parse_repack_cfg."""
    lines = [f"PasswordHex = '{password_hex_value}'"]
    if archives:
        lines.append("Archives = @(" + ", ".join(f"'{a}'" for a in archives) + ")")
    return "\r\n".join(lines) + "\r\n"


def external_archives(folder, setup) -> list:
    """Архивы репака рядом с установщиком: .bin, кроме частей самого Inno (<имя>-1.bin, <имя>-2.bin ...)."""
    stem = re.escape(Path(setup).stem)
    return sorted(p.name for p in Path(folder).glob("*.bin")
                  if not re.fullmatch(stem + r"-\d+\.bin", p.name, re.I))


def autofind_cfg(setup, log, run_fn, find_tool):
    """Если archives.cfg рядом с установщиком нет, ищет пароль в скрипте и записывает файл настроек
    (PasswordHex и список архивов). Возвращает путь к файлу или None: пароль не найден или файл не записать.
    Остальные найденные варианты пароля только пишутся в журнал."""
    setup = Path(setup)
    cands = find_passwords(setup, log, run_fn, find_tool)
    if not cands:
        log("Пароль в скрипте установщика не найден: распаковка пойдёт без него.")
        return None
    best = cands[0]
    shown = best["password_text"] if best["password_printable"] else "(не печатные символы)"
    log(f"Найден пароль архивов: {shown} [HEX: {best['password_hex']}]"
        + ("" if best["kind"] == "strict" else " (вариант по косвенным признакам, может не подойти)"))
    for c in cands[1:]:
        log(f"  другой вариант: HEX {c['password_hex']}"
            + (f" ({c['password_text']})" if c["password_printable"] else ""))
    path = setup.parent / CFG_FILE
    try:
        path.write_text(cfg_text(best["password_hex"], external_archives(setup.parent, setup)),
                        encoding="utf-8")
    except OSError as e:
        log(f"Не удалось записать {CFG_FILE} рядом с установщиком: {e}")
        return None
    log(f"Пароль записан в {path}. Если он не подойдёт, поправьте PasswordHex в этом файле.")
    return path
