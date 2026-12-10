"""Подключение внешнего антивируса: рукопожатие, разбор ответа, статус «подозрительно». Запуск: python tests/test_av.py"""
import json
import sys
import tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import pzp_av as A
import pzp_defender as D
n = [0]


def check(c, m):
    if not c:
        print("ПРОВАЛ:", m); sys.exit(1)
    n[0] += 1


def hs(reply, rc=0):
    return A.handshake("av.exe", lambda cmd, job, timeout: (rc, reply if isinstance(reply, str) else json.dumps(reply)))


# рукопожатие: 1..10 подходит, остальное нет, лишние поля не мешают
for p in (1, 5, 10):
    av = hs({"protocol": p, "name": "MalwareTrace", "version": "0.3.6", "новое": [1]})
    check(isinstance(av, A.Antivirus) and av.protocol == p and av.label() == "MalwareTrace 0.3.6", f"протокол {p}")
for p in (0, 11, 99, "x", None):
    check(isinstance(hs({"protocol": p, "name": "X"}), str), f"протокол {p!r} отклонён")
check(isinstance(hs("мусор"), str), "не JSON")
check(isinstance(hs({"name": "X"}), str), "нет protocol")
check(isinstance(hs('лог\n{"protocol": 2, "name": "A"}'), A.Antivirus), "JSON после мусора")

P = Path("/tmp/x")
r = A.parse(0, json.dumps({"protocol": 1, "status": "clean"}), P)
check(r.status == "clean" and not r.threats, "clean")
r = A.parse(1, json.dumps({"protocol": 3, "status": "suspicious", "reason": "нет подписи", "files": ["/tmp/x/a.exe"]}), P)
check(r.status == "suspicious" and r.threats == ["нет подписи"] and r.files == [Path("/tmp/x/a.exe")], "suspicious")
r = A.parse(2, json.dumps({"protocol": 1, "status": "threat", "threats": [{"name": "Trojan.X", "path": "a"}, "Y"]}), P)
check(r.status == "threats" and r.threats == ["Trojan.X", "Y"], "threat")
r = A.parse(3, json.dumps({"protocol": 1, "status": "failed"}), P)
check(r.status == "failed" and r.reason, "failed")
check(A.parse(0, json.dumps({"protocol": 1, "status": "непонятно"}), P).status == "failed", "неизвестный статус при коде 0 не «чисто»")
check(A.parse(0, json.dumps({"protocol": 11, "status": "clean"}), P).status == "failed", "чужой протокол в ответе")
# без JSON работают коды выхода
for rc, st in ((0, "clean"), (1, "suspicious"), (2, "threats"), (3, "failed"), (9, "failed")):
    check(A.parse(rc, "", P).status == st, f"код {rc}")

# сканер и встраивание в check
with tempfile.TemporaryDirectory() as d:
    f = Path(d) / "a.bin"
    f.write_bytes(b"1")
    av = A.Antivirus("av.exe", "AV", "1", 1)
    calls = []

    def run(reply):
        def r(cmd, job, timeout):
            calls.append(cmd)
            return 0, json.dumps(reply)
        return r
    sc = A.scanner(av, run({"protocol": 1, "status": "suspicious", "threats": ["?"]}))
    check(sc(f).status == "suspicious" and calls[0][1:] == ["--check", str(f.resolve()), "--json"], "команда --check")
    check(sc(Path(d) / "нет").status == "failed", "нет файла")
    logs = []
    try:
        D.check([f], logs.append, lambda k, r: False, scanner=sc, name=av.label())
        check(False, "должна быть остановка")
    except D.ScanStop:
        pass
    check(any("AV 1" in x for x in logs) and any("ПОДОЗРИТЕЛЬНЫЙ" in x for x in logs), "лог подозрительного")
    kinds = []
    D.check([f], logs.append, lambda k, r: kinds.append(k) or True, scanner=sc)
    check(kinds == ["suspicious"], "продолжить по решению пользователя")
    D.check([f], logs.append, lambda k, r: 1 / 0, scanner=A.scanner(av, run({"protocol": 1, "status": "clean"})))
    check(True, "clean не спрашивает")

# поиск: нет антивируса -> None, выключатель, причины в лог
with tempfile.TemporaryDirectory() as d:
    logs = []
    check(A.find(logs.append, {}, d, runner=lambda *a: (0, "")) is None, "ничего не найдено")
    exe = Path(d) / "MalwareTrace.exe"
    exe.write_bytes(b"")
    check(A.find(logs.append, {}, d, runner=lambda *a: (0, "мусор")) is None and logs, "несовместимый пропущен с причиной")
    ok = lambda *a: (0, json.dumps({"protocol": 1, "name": "MalwareTrace", "version": "0.3.6"}))
    check(A.find(None, {}, d, runner=ok).name == "MalwareTrace", "найден рядом")
    check(A.find(None, {"antivirus_off": True}, d, runner=ok) is None, "выключен в настройках")
print(f"OK: {n[0]} проверок")
