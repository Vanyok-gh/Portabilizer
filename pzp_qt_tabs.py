"""Остальные вкладки окна на Qt: «Язык», «Образ ISO», «Диагностика», «Версии»."""
import re
import threading
import time
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QProgressBar, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

import portabilizer_v8 as P

tr = P.tr


def iso_defaults(folder: str):
    """Метка тома и имя файла образа по имени папки с файлами диска."""
    p = Path(folder)
    label = re.sub(r"[^A-Za-z0-9_]", "_", p.name).upper()[:32]
    out = str(p.with_suffix(".iso")) if p.suffix == "" else str(p) + ".iso"
    return label, out


# ------------------------------------------------------------------ язык
class LangTab(QWidget):
    """Список языков: сверху название на самом языке, под ним оно же на языке интерфейса."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        v = QVBoxLayout(self)
        v.addWidget(QLabel(tr("Язык интерфейса:")))
        note = QLabel(tr("Язык меняется сразу: окно перезапустится само, настройки сохранятся."))
        note.setWordWrap(True)
        v.addWidget(note)
        self.list = QListWidget()
        cur = P.get_lang()
        for code, native in P.LANGS:
            here = P.lang_name(cur, code)
            text = native + (f"\n{here}" if here != native else "") + ("   ✓" if code == cur else "")
            item = QListWidgetItem(text)
            item.setData(256, code)
            self.list.addItem(item)
            if code == cur:
                self.list.setCurrentItem(item)
        self.list.itemClicked.connect(lambda it: self.choose(it.data(256)))
        v.addWidget(self.list)

    def choose(self, code):
        if code == P.get_lang():
            return
        if self.win.job:
            self.win.info(tr("Язык"), tr("Сначала дождитесь конца задачи или прервите её: после смены языка окно перезапускается."))
            return
        s = P.load_settings()
        s["language"] = code
        P.save_settings(s)
        self.win.switch = "qt"
        self.win.close()


# ------------------------------------------------------------------ ISO
class IsoTab(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win, self.stop, self.busy = win, False, False
        g = QGridLayout(self)
        self.src, self.label, self.out = QLineEdit(), QLineEdit(), QLineEdit()
        for r, (text, edit, slot) in enumerate(((tr("Папка с файлами диска:"), self.src, self.pick_src),
                                                 (tr("Метка тома:"), self.label, None),
                                                 (tr("Файл образа:"), self.out, self.pick_out))):
            g.addWidget(QLabel(text), r, 0)
            g.addWidget(edit, r, 1)
            if slot:
                b = QPushButton("...")
                b.clicked.connect(slot)
                g.addWidget(b, r, 2)
        hint = QLabel(tr("Метка тома должна совпадать с той, что ждёт программа (например, TRAOD1). Готовый образ подключается "
                         "правой кнопкой: Подключить (Windows 10 и 11), он появится как DVD-привод с этой меткой."))
        hint.setWordWrap(True)
        g.addWidget(hint, 3, 0, 1, 3)
        row = QHBoxLayout()
        self.go, self.cancel_btn = QPushButton(tr("Создать ISO")), QPushButton(tr("Прервать"))
        self.cancel_btn.setEnabled(False)
        self.go.clicked.connect(self.start)
        self.cancel_btn.clicked.connect(lambda: setattr(self, "stop", True))
        row.addWidget(self.go)
        row.addWidget(self.cancel_btn)
        row.addStretch()
        g.addLayout(row, 4, 0, 1, 3)
        self.bar = QProgressBar()
        g.addWidget(self.bar, 5, 0, 1, 3)
        self.status = QLabel(tr("Готов к работе."))
        g.addWidget(self.status, 6, 0, 1, 3)
        g.setRowStretch(7, 1)
        g.setColumnStretch(1, 1)

    def pick_src(self):
        d = QFileDialog.getExistingDirectory(self, tr("Папка с файлами диска:"))
        if d:
            self.src.setText(d)
            label, out = iso_defaults(d)
            if not self.label.text().strip():
                self.label.setText(label)
            if not self.out.text().strip():
                self.out.setText(out)

    def pick_out(self):
        f, _ = QFileDialog.getSaveFileName(self, tr("Файл образа:"), self.out.text() or "disc.iso", tr("Образ диска") + " (*.iso)")
        if f:
            self.out.setText(f)

    def check(self):
        src, label, out = self.src.text().strip(), self.label.text().strip(), self.out.text().strip()
        if not src or not Path(src).is_dir():
            return tr("Выберите папку с файлами диска.")
        if not label or len(label) > 32:
            return tr("Метка тома должна быть от 1 до 32 символов.")
        if not out:
            return tr("Укажите, куда сохранить образ.")
        return None

    def start(self):
        if self.busy:
            return
        problem = self.check()
        if problem:
            self.win.info(tr("Образ ISO"), problem)
            return
        src, label, out = self.src.text().strip(), self.label.text().strip(), self.out.text().strip()
        if Path(out).exists() and not self.win.question(tr("Образ ISO"), tr("Файл уже есть:\n{0}\n\nЗаменить его?", out),
                                                        [(tr("Заменить"), True)], False):
            return
        self.busy, self.stop = True, False
        self.go.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.bar.setValue(0)
        self.status.setText(tr("Собираю образ..."))
        self.win.log(f"ISO: собираю {out} из {src}, метка {label}")
        call = self.win.bridge.call.emit

        def progress(done, total):
            pct = int(100 * done / total) if total else 100
            call(lambda: (self.bar.setValue(pct), self.status.setText(tr("Собираю образ... {0}%", pct))))

        def work():
            try:
                size = P.build_iso(src, out, label, progress, should_stop=lambda: self.stop)
            except P.IsoError as e:
                self.win.log(f"ISO: {e}")
                msg = tr("Образ не создан.") if self.stop else str(e)
                call(lambda: self.finish(False, msg))
                return
            except OSError as e:
                self.win.log(f"ISO: ошибка записи: {e}")
                call(lambda: self.finish(False, str(e)))
                return
            self.win.log(f"ISO: готово, {P.fmt_size(size)}")
            call(lambda: self.finish(True, tr("Готово: {0} ({1})", out, P.fmt_size(size))))
        threading.Thread(target=work, daemon=True).start()

    def finish(self, ok, text):
        self.busy = False
        self.go.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        if ok:
            self.bar.setValue(100)
        self.status.setText(text)


# ------------------------------------------------------------------ диагностика
class DiagTab(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.static, self.prev, self.n = {}, {"t": None, "r": 0, "w": 0}, 0
        self.gpu = {"names": None, "data": None, "active": False}
        g = QGridLayout(self)
        self.info = QLabel(tr("Собираю сведения о системе..."))
        self.info.setWordWrap(True)
        g.addWidget(self.info, 0, 0, 1, 3)
        self.bars = {}
        for r, (key, title) in enumerate((("cpu", tr("Процессор")), ("ram", tr("Память")), ("gpu", tr("Видеокарта"))), 1):
            bar, text = QProgressBar(), QLabel(tr("н/д"))
            g.addWidget(QLabel(title), r, 0)
            g.addWidget(bar, r, 1)
            g.addWidget(text, r, 2)
            self.bars[key] = (bar, text)
        self.io = QLabel(tr("Диск: н/д"))
        g.addWidget(self.io, 4, 0, 1, 3)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([tr("Диск"), tr("Объём"), tr("Свободно"), tr("Занято")])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        g.addWidget(self.table, 5, 0, 1, 3)
        if not P.psutil:
            warn = QLabel(tr("Нагрузка CPU/RAM недоступна: установите psutil (pip install psutil). В собранном Portabilizer.exe он уже внутри."))
            warn.setWordWrap(True)
            g.addWidget(warn, 6, 0, 1, 3)
        g.setColumnStretch(1, 1)
        threading.Thread(target=self.gpu_worker, daemon=True).start()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_all)
        self.timer.start(1500)

    def gpu_worker(self):
        self.gpu["names"] = P.gpu_names()
        while True:
            if self.gpu["active"]:
                self.gpu["data"] = P.gpu_load()
            time.sleep(4)

    def update_all(self):
        try:
            self.gpu["active"] = self.isVisible()
            if not self.isVisible():
                return
            ps = P.psutil
            if not self.static:
                total = ps.virtual_memory().total if ps else 0
                cores = tr("{0} ядер / {1} потоков", ps.cpu_count(logical=False), ps.cpu_count()) if ps else ""
                self.static = {"cpu": f"{P.cpu_name()} {('- ' + cores) if cores else ''}".strip(),
                               "ram": P.fmt_size(total) if total else tr("н/д"),
                               "os": f"{P.platform.system()} {P.platform.release()} ({P.platform.machine()})"}
            names = self.gpu["names"]
            gpu_txt = tr("определяю...") if names is None else (", ".join(names) or tr("н/д"))
            self.info.setText(tr("Система: {0}\nПроцессор: {1}\nОперативная память: {2}\nВидеокарта: {3}",
                                 self.static["os"], self.static["cpu"], self.static["ram"], gpu_txt))
            if ps:
                cpu, vm = ps.cpu_percent(interval=None), ps.virtual_memory()
                self.bars["cpu"][0].setValue(int(cpu))
                self.bars["cpu"][1].setText(f"{cpu:.0f}%")
                self.bars["ram"][0].setValue(int(vm.percent))
                self.bars["ram"][1].setText(tr("{0:.0f}%  ({1} из {2})", vm.percent, P.fmt_size(vm.used), P.fmt_size(vm.total)))
                io, now = ps.disk_io_counters(), time.time()
                if io and self.prev["t"]:
                    dt = max(0.001, now - self.prev["t"])
                    self.io.setText(tr("Диск: чтение {0}/с, запись {1}/с", P.fmt_size((io.read_bytes - self.prev["r"]) / dt),
                                       P.fmt_size((io.write_bytes - self.prev["w"]) / dt)))
                if io:
                    self.prev.update(t=now, r=io.read_bytes, w=io.write_bytes)
            data = self.gpu["data"]
            if data:
                extra = (tr(", память {0} из {1}, {2:.0f} °C", P.fmt_size(data["mem_used"]), P.fmt_size(data["mem_total"]), data["temp"])
                         if "mem_used" in data else tr(" (оценка по 3D)"))
                self.bars["gpu"][0].setValue(int(data["util"]))
                self.bars["gpu"][1].setText(f"{data['util']:.0f}%{extra}")
            elif self.gpu["names"] is not None:
                self.bars["gpu"][1].setText(tr("нагрузка недоступна"))
            self.n += 1
            if self.n % 4 == 1:
                self.fill_drives()
        except Exception:                                   # noqa: BLE001 - диагностика не должна ронять окно
            pass

    def fill_drives(self):
        target = Path(self.win.dst.text() or ".").resolve().anchor
        drives = P.list_drives()
        self.table.setRowCount(len(drives))
        for r, (drive, total, used, free) in enumerate(drives):
            label = drive + (tr("  <- куда сохраняем") if target and drive.upper().startswith(target.upper()) else "")
            for c, v in enumerate((label, P.fmt_size(total), P.fmt_size(free), f"{used * 100 // max(1, total)}%")):
                self.table.setItem(r, c, QTableWidgetItem(v))


# ------------------------------------------------------------------ версии
class VersionTab(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.result, self.done = None, True
        v = QVBoxLayout(self)
        intro = QLabel(tr("Выберите, как Portabilizer делает портативные копии. Переключаться можно в любой момент "
                          "(это лишь меняет режим работы). При каждом запуске программа стартует в обычной версии."))
        intro.setWordWrap(True)
        v.addWidget(intro)
        cards = QHBoxLayout()
        for title, text, button, radical in (
                ("Portabilizer", tr("Безопасная версия.\n\nИсходный файл (установщик, пакет или архив) остаётся нетронутым, рядом создаётся "
                                    "портативная папка.\n\nМинус: на диске остаются обе копии: и исходник, и портативная папка.\n\n"
                                    "Подходит почти для всего, особенно если вы не уверены, что программа заработает."),
                 tr("Включить обычную версию"), False),
                (tr("Portabilizer (R) - радикальный"), tr("Радикальная версия (риск).\n\nИсходник не остаётся: после успешной сборки УДАЛЯЮТСЯ "
                                                            "исходный файл (все тома архива), исходные папки и несколько дисков, а также временные "
                                                            "копии. Портативная папка создаётся рядом с исходником.\n\nУдаление идёт только после "
                                                            "проверки, корень диска и папки пользователя никогда не удаляются. Если прервать перенос "
                                                            "посередине, исходная папка останется неполной, а вернуть удалённое нельзя. Перед каждым "
                                                            "запуском программа просит подтверждение. Полное описание и сам режим R: «Полный режим»."),
                 tr("Включить версию (R)"), True)):
            box = QVBoxLayout()
            head = QLabel(title)
            body = QLabel(text)
            body.setWordWrap(True)
            btn = QPushButton(button)
            btn.clicked.connect(lambda _=False, r=radical: self.switch(r))
            box.addWidget(head)
            box.addWidget(body, 1)
            box.addWidget(btn)
            cards.addLayout(box)
        v.addLayout(cards, 1)
        v.addWidget(QLabel(tr("Версия программы: {0}", P.APP_VERSION)))
        self.upd = QCheckBox(tr("Проверять наличие новых версий при запуске (запрос к GitHub, никакие данные не отправляются)"))
        self.upd.setChecked(bool(win.settings.get("check_updates", True)))
        self.upd.toggled.connect(lambda on: win.remember("check_updates", on))
        v.addWidget(self.upd)
        row = QHBoxLayout()
        now = QPushButton(tr("Проверить сейчас"))
        now.clicked.connect(lambda: self.check(True))
        self.note = QLabel("")
        row.addWidget(now)
        row.addWidget(self.note, 1)
        v.addLayout(row)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)

    def switch(self, radical):
        if self.win.job:
            self.win.info("Portabilizer", tr("Сначала дождитесь конца задачи или прервите её."))
            return
        if radical:                                         # режим R работает в полном окне
            self.win.switch = "classic_r"
            self.win.close()
        else:
            self.win.info("Portabilizer", tr("Обычная версия уже включена."))

    def check(self, manual=False):
        if not self.done:
            return
        s = P.load_settings()
        if not manual:
            if not self.upd.isChecked() or not P.update_check_due(s):
                return
            s["last_update_check"] = time.time()
            P.save_settings(s)
        self.manual, self.result, self.done = manual, None, False

        def work():
            self.result = P.check_update()
            self.done = True
        threading.Thread(target=work, daemon=True).start()
        self.timer.start(800)

    def poll(self):
        if not self.done:
            return
        self.timer.stop()
        r = self.result
        if r:
            text = tr("Доступна новая версия: {0}.", r["tag"]) + " " + (r.get("page") or P.UPDATE_URL)
        elif self.manual:
            text = tr("У вас последняя версия ({0}) или нет связи с GitHub.", P.APP_VERSION)
        else:
            return
        self.note.setText(text)
        self.win.status.setText(text)
