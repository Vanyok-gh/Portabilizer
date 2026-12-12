"""Режим R в окне Qt: версия переключается в самом окне, красная тема, подтверждения перед удалением.
Нужен PySide6 (иначе тест пропускается). Запуск: python tests/test_qt_r.py"""
import os, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtWidgets import QApplication
except ImportError:
    print("PySide6 не установлен: тест пропущен")
    sys.exit(0)
tmp = tempfile.mkdtemp()
os.chdir(tmp)                                   # окно пишет настройки в текущую папку
import portabilizer_v8 as P
import portabilizer_qt as Q

app = QApplication([])
bad = []
def check(c, m):
    print(("OK   " if c else "FAIL ") + m)
    if not c: bad.append(m)

a, b = Path(tmp, "a"), Path(tmp, "b")
for d in (a, b):
    d.mkdir(); (d / "f.txt").write_text("x")
w = Q.Window(radical=True)
check("(R)" in w.windowTitle() and w.theme.get("r") is True, "R: заголовок и красная тема")
check(w.start_btn.text().endswith("(R)"), "R: кнопка запуска помечена")
w.set_radical(False)
check("(R)" not in w.windowTitle() and not w.theme.get("r"), "обычная версия без красной темы")
w.set_radical(True)
w.question = lambda t, x, bt, d: True
w.info = lambda t, x: None
check(w.radical_confirm([str(a), str(b)]) == tmp, "несколько папок: результат рядом с первой")
check(w.radical_confirm([os.path.abspath(os.sep)]) is None, "корень диска не удаляется")
check(w.radical_confirm(str(Path(tmp, "нет.exe"))) is None, "несуществующий файл отклоняется")
w.question = lambda *x: False
check(w.radical_confirm([str(a)]) is None, "отказ в подтверждении: ничего не делаем")
w.src.setText(f"{a}{P.SOURCES_SEP}{b}")
w.start()
check(w.job is None and a.exists() and b.exists(), "после отказа задача не стартует, папки целы")
sys.exit(1 if bad else 0)
