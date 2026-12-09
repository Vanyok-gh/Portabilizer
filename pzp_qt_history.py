"""Вкладка «История» нового окна на Qt: тот же журнал и те же действия, что в старом окне."""
import os
import threading
from pathlib import Path

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

import portabilizer_v8 as P

tr = P.tr
COLORS = {"done": "#6fe39a", "failed": "#ff8a8a", "canceled": "#ffc46b", "interrupted": "#ffc46b"}
HEAD = ("Дата", "Источник", "Версия", "Тип", "Статус", "Размер", "Результат", "Заметки")


class HistoryTab(QWidget):
    """win: окно с полями history, job, bridge, question(), info(), fill_and_start(rec)."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        lay = QVBoxLayout(self)
        self.table = QTableWidget(0, len(HEAD))
        self.table.setHorizontalHeaderLabels([tr(h) for h in HEAD])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        for i, w in enumerate((120, 190, 60, 80, 110, 80, 170)):
            self.table.setColumnWidth(i, w)
        self.table.doubleClicked.connect(self.open_result)
        lay.addWidget(self.table)
        row = QHBoxLayout()
        for text, slot in (("Открыть папку", self.open_result), ("Запустить", self.launch_result),
                           ("Ярлык на рабочий стол", self.make_shortcut), ("Повторить", self.retry),
                           ("Удалить копию", self.delete_portable), ("Удалить исходный файл", self.delete_source),
                           ("Убрать из списка", self.forget), ("Обновить", self.refresh)):
            b = QPushButton(tr(text))
            b.clicked.connect(lambda _=False, f=slot: f())
            row.addWidget(b)
        lay.addLayout(row)
        self.refresh()

    # ---------------------------------------------------------------- список
    def refresh(self):
        recs = list(reversed(self.win.history.all()))
        self.table.setRowCount(len(recs))
        for r, rec in enumerate(recs):
            t = rec.get("target") or ""
            result = "-" if not t else Path(t).name + ("" if Path(t).exists() else tr(" (нет на диске)"))
            status = rec.get("status", "")
            vals = ((rec.get("started") or "").replace("T", " ")[:16], Path(rec.get("source", "")).name,
                    "R" if rec.get("radical") else "", rec.get("kind", ""),
                    P.trx(P.STATUS_RU.get(status, status)), P.fmt_size(rec.get("source_size", 0)), result,
                    "; ".join(P.trx(x) for x in rec.get("note", "").split("; ")))
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c == 4 and status in COLORS:
                    it.setForeground(QColor(COLORS[status]))
                if c == 0:
                    it.setData(256, rec["id"])
                self.table.setItem(r, c, it)

    def selected(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            self.win.info(tr("История"), tr("Сначала выберите запись в списке."))
            return None
        return self.win.history.get(self.table.item(rows[0].row(), 0).data(256))

    def busy(self):
        if self.win.job:
            self.win.info("Portabilizer", tr("Дождитесь окончания текущей задачи (или прервите её)."))
            return True
        return False

    def _target(self, rec, need_dir=True):
        t = Path(rec.get("target") or "")
        if need_dir and (not rec.get("target") or not t.exists()):
            self.win.info(tr("История"), tr("Папки результата нет на диске."))
            return None
        return t

    # -------------------------------------------------------------- действия
    def open_result(self, *_):
        rec = self.selected()
        t = rec and self._target(rec)
        if t:
            bat = t / "Launch.bat"
            if not P.reveal(bat if bat.is_file() else t):
                self.win.info(tr("История"), tr("Откройте вручную:\n{0}", t))

    def launch_result(self):
        rec = self.selected()
        if not rec:
            return
        bat = Path(rec.get("target") or "") / "Launch.bat"
        if not bat.is_file():
            self.win.info(tr("История"), tr("Launch.bat не найден: конвертация не завершена."))
            return
        try:
            os.startfile(str(bat))
        except Exception as e:                              # noqa: BLE001
            self.win.info(tr("История"), tr("Запустите вручную:\n{0}\n\n{1}", bat, e))

    def make_shortcut(self):
        rec = self.selected()
        if not rec:
            return
        t = Path(rec.get("target") or "")
        if not (t / "Launch.bat").is_file():
            self.win.info(tr("История"), tr("Launch.bat не найден: конвертация не завершена."))
            return
        bat, main_rel = t / "Create_Shortcut.bat", rec.get("main_exe") or ""
        if main_rel and (t / "App" / main_rel).is_file():
            try:
                bat, _n, _i = P.write_shortcut_script(t, t / "App", t / "App" / main_rel)
            except OSError:
                pass
        if not bat.is_file():
            self.win.info(tr("История"), tr("Не удалось подготовить ярлык: главный exe не найден."))
        elif P.create_desktop_shortcut(bat, self.win.log):
            self.win.info(tr("История"), tr("Ярлык «{0}» создан на рабочем столе.", P.shortcut_name(t)))
        else:
            self.win.info(tr("История"), tr("Ярлык создать не получилось. Запустите вручную:\n{0}", bat))

    def retry(self):
        rec = self.selected()
        if not rec or self.busy():
            return
        if not Path(rec.get("source", "")).exists():
            self.win.info(tr("История"), tr("Исходного файла уже нет")
                          + (tr(" (его удалил радикальный режим)") if rec.get("source_deleted") else "")
                          + tr(", поэтому повторить нельзя. Скачайте или установите его заново."))
            return
        t = Path(rec.get("target") or "")
        if rec.get("target") and t.exists():
            def work():
                size = P.dir_size(t)
                if not self.win.bridge.ask(lambda: self.win.question(
                        tr("Начать заново?"), tr("Папка уже существует (остаток прошлой попытки):\n{0}\nРазмер: {1}\n\n"
                                                 "Удалить её и начать заново?", t, P.fmt_size(size)),
                        [(tr("Удалить и начать"), True)], False)):
                    return
                self.win.log(f"Удаляю {t} ...")
                if P.delete_target(t, self.win.log):
                    self.win.bridge.call.emit(lambda: self.win.fill_and_start(rec))
                else:
                    self.win.log("Не удалось удалить папку целиком. Закройте программы, которые её "
                                 "используют, и повторите.")
            threading.Thread(target=work, daemon=True).start()
        else:
            self.win.fill_and_start(rec)

    def delete_portable(self):
        rec = self.selected()
        if not rec or self.busy():
            return
        t = self._target(rec)
        if not t:
            return
        if not P.is_deletable_target(t):
            self.win.info(tr("Удаление"), tr("Эта папка не похожа на созданную Portabilizer "
                                             "(нужны имя *_portable и Launch.bat с папкой App). "
                                             "Из осторожности не удаляю."))
            return

        def work():
            size = P.dir_size(t)
            if not self.win.bridge.ask(lambda: self.win.question(
                    tr("Удалить портативную копию?"),
                    tr("{0}\n\nРазмер: {1}\n\nПапка будет удалена безвозвратно. Исходный файл (установщик или "
                       "архив) не затрагивается.", t, P.fmt_size(size)), [(tr("Удалить"), True)], False)):
                return
            self.win.log(f"Удаляю {t} ...")
            ok = P.delete_target(t, self.win.log)
            self.win.log("Папка удалена." if ok else "Удалить удалось не всё: часть файлов занята программой.")
            self.win.bridge.call.emit(self.refresh)
        threading.Thread(target=work, daemon=True).start()

    def delete_source(self):
        rec = self.selected()
        if not rec or self.busy():
            return
        files = [f for f in P.source_group(Path(rec.get("source", ""))) if f.exists()]
        if not files:
            self.win.info(tr("История"), tr("Исходный файл не найден (возможно, уже удалён)."))
            return
        total = sum(f.stat().st_size for f in files)
        listing = "\n".join(f"{f.name}  ({P.fmt_size(f.stat().st_size)})" for f in files[:12])
        if len(files) > 12:
            listing += tr("\n... и ещё {0}", len(files) - 12)
        if not self.win.question(tr("Удалить исходный файл?"),
                                 tr("Будут удалены НАВСЕГДА (мимо корзины), всего {0}:\n\n{1}\n\nПапка: {2}\n\n"
                                    "Это ваш исходный файл, восстановить его будет нельзя. Удалять?",
                                    P.fmt_size(total), listing, files[0].parent), [(tr("Удалить"), True)], False):
            return
        for f in files:
            try:
                f.unlink()
                self.win.log(f"Удалён файл: {f}")
            except OSError as e:
                self.win.log(f"Не удалось удалить {f}: {e}")
        self.refresh()

    def forget(self):
        rec = self.selected()
        if rec and self.win.question(tr("История"), tr("Убрать запись из списка? Файлы на диске не затрагиваются."),
                                     [(tr("Убрать"), True)], False):
            self.win.history.remove(rec["id"])
            self.refresh()
