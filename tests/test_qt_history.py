"""Вкладка «История» Qt без PySide6: подменяем Qt заглушками и проверяем логику. Запуск: python tests/test_qt_history.py"""
import sys, types, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class Meta(type):
    def __getattr__(cls, name):
        if name.startswith("__"): raise AttributeError(name)
        return 0


class Dummy(metaclass=Meta):
    def __init__(self, *a, **k): self.items = {}; self.rows = 0
    def __getattr__(self, name):
        if name.startswith("__"): raise AttributeError(name)
        return Dummy()
    def __call__(self, *a, **k): return Dummy()
    def setRowCount(self, n): self.rows = n
    def setItem(self, r, c, it): self.items[(r, c)] = it
    def item(self, r, c): return self.items[(r, c)]


class Item:
    def __init__(self, text): self.text, self.data = text, {}
    def setForeground(self, c): self.color = c
    def setData(self, role, v): self.data[role] = v


for name in ("PySide6", "PySide6.QtGui", "PySide6.QtWidgets"):
    m = types.ModuleType(name)
    m.__getattr__ = lambda attr: Dummy
    sys.modules[name] = m
sys.modules["PySide6.QtWidgets"].QWidget = Dummy
sys.modules["PySide6.QtWidgets"].QTableWidgetItem = Item

import portabilizer_v8 as P
import pzp_qt_history as H

ok = [0]
def check(c, msg):
    ok[0] += 1
    if not c: print("FAIL:", msg); sys.exit(1)

d = Path(tempfile.mkdtemp())
hist = P.History(d / "h.json")
rec = hist.add(source=str(d / "setup.exe"), status="done", started="2026-12-09T09:00:00", target=str(d / "x_portable"), kind="inno")
hist.add(source="a.zip", status="failed", started="2026-12-09T10:00:00")


class Win:
    job = None
    history = hist
    infos = []
    def info(self, *a): self.infos.append(a)
    def log(self, *a): pass


w = Win()
tab = H.HistoryTab(w)
check(tab.table.rows == 2, "две записи в таблице")
check(tab.table.item(0, 1).text == "a.zip" and tab.table.item(1, 1).text == "setup.exe", "новые сверху")
check("нет на диске" in tab.table.item(1, 6).text, "пометка про отсутствующую папку")
check(tab.table.item(0, 0).data[256] and hasattr(tab.table.item(0, 4), "color"), "id и цвет статуса")
check(tab.busy() is False, "не занято")
w.job = object()
check(tab.busy() is True and w.infos, "занято во время задачи")
print(f"qt история: {ok[0]} проверок пройдено")
