"""Проверка через Microsoft Defender: разбор вывода, действия при угрозе, встраивание в конвертацию.
Сам Defender подменён. Запуск: python tests/test_defender.py"""
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import pzp_defender as D
n = [0]


def check(c, m):
    if not c:
        print("ПРОВАЛ:", m); sys.exit(1)
    n[0] += 1


FOUND = r"""Scan starting...
Scan finished.
Scanning C:\t\a.zip found 1 threats.

<===========================LIST OF DETECTED THREATS==========================>
----------------------------- Threat information ------------------------------
Threat                  : Virus:DOS/EICAR_Test_File
Resources               : 2 total
    containerfile       : C:\t\a.zip
    file                : C:\t\a.zip->eicar.com
-------------------------------------------------------------------------------
"""
r = D.parse(2, FOUND, r"C:\t")
check(r.status == "threats" and r.threats == ["Virus:DOS/EICAR_Test_File"], "угроза и название")
check([str(f) for f in r.files] == [r"C:\t\a.zip"], "путь архива, без повтора")
# переведённые подписи
r = D.parse(2, FOUND.replace("Threat    ", "Oht       ").replace("containerfile", "konteiner    "), r"C:\t")
check(r.status == "threats" and r.threats == ["Virus:DOS/EICAR_Test_File"], "без английских подписей")
check(D.parse(0, "Scan starting...\nScan finished.\nScanning x found no threats.\n", "x").status == "clean", "чисто")
for rc, out in ((2, "Scan starting...\nCmdTool: Failed with hr = 0x800106ba. Check the log"), (2, ""), (0, ""),
                (0, "Scanning C:\\x was skipped."), (1, "something")):
    check(D.parse(rc, out, "x").status == "failed", f"не «чисто»: {rc} {out!r}")

tmp = Path(tempfile.mkdtemp())
try:
    f = tmp / "bad.exe"; f.write_bytes(b"x")
    calls = []

    def runner(cmd, job):
        calls.append(cmd); return 0, "Scanning found no threats."
    check(D.scan(f, tool="mp", runner=runner).status == "clean" and "-DisableRemediation" in calls[0], "только проверка")
    check(D.scan(tmp / "none", tool="mp", runner=runner).status == "failed", "файл исчез")
    old, D.find_mpcmdrun = D.find_mpcmdrun, lambda: None
    check(D.scan(f).status == "failed", "Defender не найден")
    D.find_mpcmdrun = old

    # действия
    def threat(target, files):
        return D.Result("threats", target, ["Virus:DOS/X"], files)

    def run_check(choice, res):
        try:
            D.check([res.target], lambda m: None, lambda k, r: choice, scanner=lambda p, j: res)
        except D.ScanStop:
            return "stop"
        return "go"
    other = tmp / "scan"; other.mkdir(); inner = other / "v.exe"; inner.write_bytes(b"x")
    check(run_check("stop", threat(other, [inner])) == "stop" and inner.exists(), "stop ничего не трогает")
    check(run_check("continue", threat(other, [inner])) == "go" and inner.exists(), "continue")
    check(run_check("delete", threat(other, [f, inner])) == "stop" and not inner.exists() and f.exists(),
          "delete: только внутри проверенного")
    for answer, want in ((False, "stop"), (None, "stop"), (True, "go")):
        check(run_check(answer, D.Result("failed", f, reason="x")) == want, f"не проверено: {answer}")

    # встраивание: исходник проверяется до распаковки, результат после
    import portabilizer_v8 as P
    def fake_extract(exe, kind, out, log, job=None):      # настоящий 7-Zip здесь не нужен
        out.mkdir(parents=True, exist_ok=True)
        (out / "app.exe").write_bytes(b"MZ" + b"0" * 100)
        return True
    P.extract = fake_extract
    src = tmp / "app.zip"
    with zipfile.ZipFile(src, "w") as z:
        z.writestr("app.exe", b"MZ" + b"0" * 100)
    seen = []

    def fake(path, job=None):
        seen.append(Path(path)); return D.Result("clean", path)
    real = D.check.__defaults__
    D.check.__defaults__ = (None, fake, real[2])
    P.portabilize(str(src), str(tmp / "out"), lambda m: None, av_prompt=lambda k, r: "stop")
    check([x.name for x in seen] == ["app_portable"], f"архив отдельно не сканируется {seen}")

    # установщик (не архив) по-прежнему проверяется до запуска
    plain = tmp / "tool.exe"; plain.write_bytes(b"MZ" + b"0" * 100)
    seen.clear()
    P.portabilize(str(plain), str(tmp / "out3"), lambda m: None, av_prompt=lambda k, r: "stop")
    check(seen[0] == plain and len(seen) == 2, f"exe: до и после {seen}")
    D.check.__defaults__ = (None, lambda p, j=None: threat(p, [p]), real[2])
    ok = P.portabilize(str(plain), str(tmp / "out2"), lambda m: None, av_prompt=lambda k, r: "stop")
    check(not ok and plain.exists() and not (tmp / "out2" / "tool_portable").exists(), "угроза в exe: работы нет")

    # архив с установщиком: распакованное проверяется до установщика и после работы повторно не сканируется
    D.check.__defaults__ = (None, fake, real[2])
    def fake_chain(exe, kind, out, log, job=None):
        out.mkdir(parents=True, exist_ok=True)
        (out / "setup.exe").write_bytes(b"MZ" + b"0" * 100)
        return True
    keep = P.extract, P.find_disc_msi
    P.extract = fake_chain
    P.find_disc_msi = lambda d: d / "setup.exe" if (d / "setup.exe").is_file() and d.name == "App" else None
    seen.clear()
    ok = P.portabilize(str(src), str(tmp / "out4"), lambda m: None, av_prompt=lambda k, r: "stop")
    P.extract, P.find_disc_msi = keep
    names = [x.name for x in seen]
    check(ok and names[0] == "Extracted_archive" and names.count("Extracted_archive") == 1 and "App" in names[1:]
          and "app_portable" not in names, f"архив с установщиком: {names}")
    D.check.__defaults__ = real
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print(f"проверка на вирусы: {n[0]} проверок пройдено")
