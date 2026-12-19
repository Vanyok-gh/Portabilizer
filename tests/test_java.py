"""Java без админа: определение нужной версии, наличие Java, скрипт докачки, Launch.bat."""
import io
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import portabilizer_v8 as P  # noqa: E402
import pzp_java as J  # noqa: E402

n = 0
def check(c, m):
    global n; assert c, "ПРОВАЛ: " + m; n += 1; print("OK   " + m)


def jar(path, major):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("META-INF/MANIFEST.MF", "Main-Class: A\n")
        z.writestr("A.class", b"\xCA\xFE\xBA\xBE\x00\x00" + major.to_bytes(2, "big") + b"rest")


check(J.class_major(b"\xCA\xFE\xBA\xBE\x00\x00\x00\x34") == 52, "class-файл: 52 = Java 8")
check(J.class_major(b"MZ......") is None, "не class-файл - None")
check(J.lts_for(8) == 8 and J.lts_for(9) == 11 and J.lts_for(12) == 17 and J.lts_for(18) == 21 and J.lts_for(30) == 21,
      "ближайшая LTS не ниже нужной, потолок 21")

with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    app = t / "App"; app.mkdir()
    jar(app / "a.jar", 52); jar(app / "lib.jar", 61)
    check(J.jar_java_version(app / "a.jar") == 8 and J.jar_java_version(app / "lib.jar") == 17, "версия Java из jar")
    (app / "bad.jar").write_bytes(b"not a zip")
    check(J.jar_java_version(app / "bad.jar") == 0, "битый jar не роняет")
    check(J.needs_java(b"MZ...Launch4j...", app) == 17, "Launch4j + jar с Java 17: нужна 17")
    app2 = t / "App2"; app2.mkdir(); jar(app2 / "a.jar", 52)
    check(J.needs_java(b"MZ exe4j", app2) == 8, "exe4j + Java 8: нужна 8")
    app3 = t / "App3"; app3.mkdir()
    check(J.needs_java(b"MZ JSmooth", app3) == 17, "нет jar: версия по умолчанию 17")
    check(J.needs_java(b"MZ plain exe", app) is None, "обычный exe - не Java-приложение")

    target = t / "T"; (target / "java" / "bin").mkdir(parents=True)
    (target / "java" / "bin" / "java.exe").write_bytes(b"x")
    check(J.java_present(target, 8, environ={}, which=lambda _: None, version_of=lambda _: 8), "java в папке рядом: есть")
    check(not J.java_present(target, 17, environ={}, which=lambda _: None, version_of=lambda _: 8), "версия ниже нужной: нет")
    empty = t / "E"; empty.mkdir()
    check(not J.java_present(empty, 8, environ={}, which=lambda _: None, version_of=lambda _: 99), "нигде нет Java")
    jh = t / "JH" / "bin"; jh.mkdir(parents=True); (jh / "java.exe").write_bytes(b"x")
    check(J.java_present(empty, 11, environ={"JAVA_HOME": str(t / "JH")}, which=lambda _: None, version_of=lambda _: 17), "JAVA_HOME подходит")
    sysj = t / "sys" / "java.exe"; sysj.parent.mkdir(); sysj.write_bytes(b"x")
    check(J.java_present(empty, 8, environ={}, which=lambda _: str(sysj), version_of=lambda _: 11), "java из PATH подходит")

    ps = J.install_script(17, "x64")
    check("api.adoptium.net/v3/binary/latest/17/ga/windows/x64/jre/hotspot" in ps and "Move-Item" in ps, "скрипт: Temurin 17 x64")
    check("/windows/x32/" in J.install_script(8, "x86"), "для 32-битной программы берётся x32")

    # java_check: создаёт скрипт и просит запустить; успешный runner создаёт java
    logs = []; tgt = t / "R"; tgt.mkdir()
    r = J.java_check(Path("x.exe"), app, tgt, "x64", logs.append, main_data=b"MZ Launch4j", environ={}, which=lambda _: None)
    check(r == 17 and (tgt / "Install_java.ps1").is_file() and (tgt / "Install_java.bat").is_file(), "без runner: скрипты и подсказка")
    check(any("Install_java.bat" in l for l in logs), "в журнале сказано, что запустить")

    def good(ps1):
        (Path(ps1).parent / "java" / "bin").mkdir(parents=True); (Path(ps1).parent / "java" / "bin" / "java.exe").write_bytes(b"x"); return True
    tgt2 = t / "R2"; tgt2.mkdir()
    check(J.java_check(Path("x.exe"), app, tgt2, "x64", [].append, main_data=b"MZ Launch4j", runner=good, environ={}, which=lambda _: None,
                       version_of=lambda _: 17) is None, "runner справился: Java есть")
    check(J.java_check(Path("x.exe"), app, t / "R3", "x64", [].append, main_data=b"MZ plain") is None, "не Java: ничего не делаем")

check('set "JAVA_HOME=%ROOT%java"' in P.LAUNCHER and r'%ROOT%java\bin;%PATH%' in P.LAUNCHER, "Launch.bat подхватывает папку java")
print(f"\nВсё в порядке ({n} проверок).")
