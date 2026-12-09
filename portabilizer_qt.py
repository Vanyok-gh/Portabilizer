"""Новое окно Portabilizer на Qt (первый этап): вкладки «Конвертер» и «Оформление».

Портирование делает тот же portabilize(), что и в старом окне. История уже здесь; диагностика,
версии, ISO, языки, несколько дисков, режим R пока только в старом окне.
Запуск: Portabilizer-qt.bat. Нужен PySide6.
"""
import math
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap, QRadialGradient
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QGridLayout, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QProgressBar,
                               QPushButton, QSlider, QTabWidget, QVBoxLayout, QWidget)

import portabilizer_v8 as P
from pzp_qt_history import HistoryTab

MODES = (("Авто", "auto"), ("Только распаковка", "extract"), ("Только установка (в App)", "install"),
         ("Только Launch.bat", "launcher"))

STYLE = """
QWidget {{ color: white; font-size: 14px; }}
QDialog {{ background: #14202c; }}
QTabWidget::pane {{ background: rgba(10, 20, 30, {panel}); border: 1px solid rgba(255,255,255,50); border-radius: 8px; }}
QTabBar::tab {{ background: rgba(255,255,255,{tab}); padding: 8px 18px; margin-right: 3px;
                border-top-left-radius: 8px; border-top-right-radius: 8px; }}
QTabBar::tab:selected {{ background: rgba(40, 140, 220, {button}); }}
QPushButton {{ background: rgba(40, 140, 220, {button}); border: 1px solid rgba(255,255,255,80);
               border-radius: 8px; padding: 8px 16px; }}
QPushButton:hover {{ background: rgba(70, 170, 250, 230); }}
QPushButton:disabled {{ color: rgba(255,255,255,100); }}
QLineEdit, QPlainTextEdit, QComboBox, QProgressBar {{ background: rgba(0, 0, 0, {field});
               border: 1px solid rgba(255,255,255,60); border-radius: 6px; padding: 5px; }}
QComboBox QAbstractItemView {{ background: #14202c; }}
QProgressBar::chunk {{ background: rgba(60, 200, 130, {button}); border-radius: 4px; }}
QTabWidget QStackedWidget > QWidget {{ background: transparent; }}
"""


class Bridge(QObject):
    """Связь рабочего потока с окном: журнал и вопросы."""
    line = Signal(str)
    call = Signal(object)

    def __init__(self):
        super().__init__()
        self.call.connect(self._do, Qt.QueuedConnection)

    def _do(self, task):
        task()

    def ask(self, func):
        """Выполнить func в потоке окна и дождаться ответа (только из рабочего потока)."""
        done, out = threading.Event(), {}

        def task():
            try:
                out["v"] = func()
            finally:
                done.set()
        self.call.emit(task)
        done.wait()
        return out.get("v")


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"Portabilizer {P.APP_VERSION}")
        self.resize(900, 660)
        self.settings = P.load_settings()
        self.history = P.History()
        self.job = None
        self.phase = 0.0
        self.picture = QPixmap(str(self.settings.get("qt_picture", "")))
        self.bridge = Bridge()

        self.log = P.make_logger(self.bridge.line.emit)
        tabs = self.tabs = QTabWidget()
        tabs.addTab(self.converter_tab(), "Конвертер")
        self.history_tab = HistoryTab(self)
        tabs.addTab(self.history_tab, P.tr("История"))
        tabs.addTab(self.look_tab(), "Оформление")
        self.switch = None
        full = QPushButton("Полный режим")
        full.setToolTip("Старое окно: диагностика, версии, образ ISO, язык, режим R")
        full.clicked.connect(self.to_classic)
        tabs.setCornerWidget(full)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 20, 20, 20)
        outer.addWidget(tabs)
        self.bridge.line.connect(self.log_box.appendPlainText)
        self.restyle()

        for ms, slot in ((33, self.animate), (300, self.show_progress)):
            timer = QTimer(self)
            timer.timeout.connect(slot)
            timer.start(ms)

    # ------------------------------------------------------------ вкладки
    def converter_tab(self):
        tab = QWidget()
        g = QGridLayout(tab)
        self.src, self.dst, self.main_exe = QLineEdit(), QLineEdit(), QLineEdit()
        rows = (("Файл или папка:", self.src, (("Файл...", self.pick_file), ("Папка...", self.pick_folder))),
                ("Куда:", self.dst, (("Выбрать...", self.pick_dst),)),
                ("Главный exe:", self.main_exe, (("Выбрать...", self.pick_exe),)))
        for row, (name, edit, buttons) in enumerate(rows):
            g.addWidget(QLabel(name), row, 0)
            g.addWidget(edit, row, 1)
            box = QHBoxLayout()
            for text, slot in buttons:
                b = QPushButton(text)
                b.clicked.connect(slot)
                box.addWidget(b)
            g.addLayout(box, row, 2)
        self.mode = QComboBox()
        self.mode.addItems([m[0] for m in MODES])
        g.addWidget(QLabel("Режим:"), 3, 0)
        g.addWidget(self.mode, 3, 1)
        buttons = QHBoxLayout()
        self.start_btn, self.cancel_btn = QPushButton("Сделать портативным"), QPushButton("Прервать")
        self.start_btn.clicked.connect(self.start)
        self.cancel_btn.clicked.connect(self.cancel)
        self.cancel_btn.setEnabled(False)
        buttons.addWidget(self.start_btn)
        buttons.addWidget(self.cancel_btn)
        buttons.addStretch()
        g.addLayout(buttons, 4, 0, 1, 3)
        self.status = QLabel("")
        g.addWidget(self.status, 5, 0, 1, 3)
        self.bar = QProgressBar()
        self.bar.setValue(0)
        g.addWidget(self.bar, 6, 0, 1, 3)
        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        g.addWidget(self.log_box, 7, 0, 1, 3)
        return tab

    def look_tab(self):
        tab = QWidget()
        v = QVBoxLayout(tab)
        v.addWidget(QLabel("Прозрачность кнопок, вкладок и панелей:"))
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 90)
        self.slider.setValue(int(self.settings.get("qt_alpha", 45)))
        self.slider.valueChanged.connect(lambda value: (self.remember("qt_alpha", value), self.restyle()))
        v.addWidget(self.slider)
        row = QHBoxLayout()
        for text, slot in (("Выбрать картинку...", self.pick_picture), ("Убрать картинку", self.drop_picture)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch()
        v.addLayout(row)
        self.moving = QCheckBox("Движущийся фон (когда нет картинки)")
        self.moving.setChecked(bool(self.settings.get("qt_animate", True)))
        self.moving.toggled.connect(lambda on: self.remember("qt_animate", on))
        v.addWidget(self.moving)
        v.addStretch()
        return tab

    # ------------------------------------------------------------ оформление
    def remember(self, key, value):
        self.settings = P.load_settings()
        self.settings[key] = value
        P.save_settings(self.settings)

    def restyle(self):
        k = 1 - self.slider.value() / 100
        self.setStyleSheet(STYLE.format(panel=int(210 * k), tab=int(90 * k), button=int(230 * k),
                                        field=int(170 * k)))

    def pick_picture(self):
        path, _ = QFileDialog.getOpenFileName(self, "Картинка", "", "Картинки (*.png *.jpg *.jpeg *.bmp)")
        if path:
            self.picture = QPixmap(path)
            self.remember("qt_picture", path)
            self.update()

    def drop_picture(self):
        self.picture = QPixmap()
        self.remember("qt_picture", "")
        self.update()

    def animate(self):
        if self.picture.isNull() and self.moving.isChecked() and not self.isMinimized():
            self.phase += 0.015
            self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        w, h = self.width(), self.height()
        if not self.picture.isNull():
            img = self.picture.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            p.drawPixmap((w - img.width()) // 2, (h - img.height()) // 2, img)
            return
        p.fillRect(self.rect(), QColor("#0b1622"))
        for i, color in enumerate(("#1e90ff", "#9b4dff", "#00c896")):
            a = self.phase * (1 + i * 0.35) + i * 2.1
            center = QPointF(w * (0.5 + 0.4 * math.cos(a)), h * (0.5 + 0.4 * math.sin(a * 1.3)))
            grad = QRadialGradient(center, max(w, h) * 0.55)
            grad.setColorAt(0, QColor(color))
            grad.setColorAt(1, QColor(0, 0, 0, 0))
            p.fillRect(self.rect(), grad)

    # ------------------------------------------------------------ выбор путей
    def pick_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Установщик, архив или программа")
        if path:
            self.src.setText(path)
            self.dst.setText(self.dst.text() or str(Path(path).parent))

    def pick_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Папка с программой или игрой")
        if path:
            self.src.setText(path)
            self.dst.setText(self.dst.text() or str(Path(path).parent))

    def pick_dst(self):
        self.dst.setText(QFileDialog.getExistingDirectory(self, "Куда сложить результат") or self.dst.text())

    def pick_exe(self):
        path, _ = QFileDialog.getOpenFileName(self, "Главный exe", "", "Программы (*.exe)")
        if path:
            self.main_exe.setText(path)

    # ------------------------------------------------------------ вопросы во время работы
    def to_classic(self):
        if self.job:
            self.info("Portabilizer", "Сначала дождитесь конца задачи или прервите её.")
            return
        s = P.load_settings()
        s["window"] = "classic"
        P.save_settings(s)
        self.switch = "classic"
        self.close()

    def info(self, title, text):
        self.question(title, text, [], None)

    def fill_and_start(self, rec):
        """«Повторить» из истории: подставить источник, режим и папку и запустить."""
        self.src.setText(rec.get("source", ""))
        for i, (_n, value) in enumerate(MODES):
            if value == rec.get("mode", "auto"):
                self.mode.setCurrentIndex(i)
        if rec.get("target"):
            self.dst.setText(str(Path(rec["target"]).parent))
        self.tabs.setCurrentIndex(0)
        self.start()

    def question(self, title, text, buttons, default):
        """Окно с кнопками. buttons: [(надпись, ответ)]. Закрытие окна даёт default."""
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setTextFormat(Qt.PlainText)
        box.setText(text)
        made = {box.addButton(label, QMessageBox.ActionRole): value for label, value in buttons}
        closer = box.addButton("Закрыть", QMessageBox.RejectRole)
        box.setEscapeButton(closer)
        box.exec()
        return made.get(box.clickedButton(), default)

    def av_prompt(self, kind, res):
        if kind == "failed":
            return self.bridge.ask(lambda: self.question(
                "Проверить не удалось",
                f"Microsoft Defender не смог проверить:\n{res.target}\n\nПричина: {res.reason}\n\n"
                "Это НЕ означает, что файл чистый.", [("Продолжить без проверки", True)], False))

        def threats():
            files = "\n".join(str(f) for f in res.files[:10]) or str(res.target)
            choice = self.question(
                "Найдены угрозы", "Угрозы:\n" + "\n".join(res.threats) + f"\n\nФайлы:\n{files}\n\n"
                "«Удалить» стирает эти файлы навсегда.",
                [("Удалить", "delete"), ("В карантин", "quarantine"), ("Всё равно продолжить", "continue")], "stop")
            if choice == "continue" and not self.question(
                    "Найдены угрозы", "Точно продолжить? Файл с угрозой может навредить компьютеру.",
                    [("Да, продолжить", True)], False):
                return "stop"
            return choice
        return self.bridge.ask(threats)

    def choose_exe(self, options):
        def ask():
            labels = [label for label, _path in options]
            label, ok = QInputDialog.getItem(self, "Какую программу запускать?", "Главная программа:",
                                             labels, 0, False)
            return dict(options).get(label) if ok else None
        return self.bridge.ask(ask)

    def dx_prompt(self, text):
        return self.bridge.ask(lambda: self.question(
            "Нужен DirectX", text, [("Положить рядом с игрой", "install"), ("Пропустить", "skip")], "cancel"))

    def shortcut_prompt(self, name, _has_icon):
        return self.bridge.ask(lambda: self.question(
            "Ярлык", f"Создать ярлык «{name}» на рабочем столе?", [("Создать", True)], False))

    def low_space(self, job, text):
        choice = self.question("Заканчивается место на диске", text + "\n\nРабота на паузе.",
                               [("Продолжить", "go"), ("Отменить работу", "cancel")], "wait")
        if choice == "go":
            job.force_resume(P.HARD_FLOOR)
        elif choice == "cancel":
            job.cancel()
        else:
            self.status.setText("Пауза: освободите место и нажмите «Продолжить» в окне.")
            QTimer.singleShot(15000, lambda: self.job is job and job.paused and self.low_space(job, text))

    # ------------------------------------------------------------ работа
    def start(self):
        src, dst = self.src.text().strip(), self.dst.text().strip() or "."
        if self.job or not src:
            return
        mode = MODES[self.mode.currentIndex()][1]
        exe = self.main_exe.text()
        s = self.settings = P.load_settings()
        P.COMPAT_OPTIONS["nofso"] = bool(s.get("nofso"))
        P.SHOT_OPTIONS["png"] = bool(s.get("tga_png"))
        P.SLIM_OPTIONS["trim"] = bool(s.get("slim_trim"))
        P.SLIM_OPTIONS["compress"] = bool(s.get("slim_compress"))

        def on_event(kind, text):
            if kind == "low_space":
                self.bridge.call.emit(lambda: self.low_space(job, text))
        job = self.job = P.Job(on_event=on_event)
        self.log_box.clear()
        self.start_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        log = P.make_logger(self.bridge.line.emit)

        def work():
            ok = False
            try:
                if mode != "launcher" and Path(src).is_file():
                    pre = P.preflight(Path(src), Path(dst), mode, False)
                    if pre.get("exact"):
                        job.expected_total = pre["total"]
                    if pre["level"] != "ok" and not self.bridge.ask(lambda: self.question(
                            "Хватит ли места?", pre["text"], [("Начать всё равно", True)], False)):
                        log("Отменено перед стартом: мало места на диске.")
                        return
                ok = P.portabilize(src, dst, log, mode, exe, job=job, history=self.history,
                                   chooser=self.choose_exe, dx_prompt=self.dx_prompt,
                                   shortcut_prompt=self.shortcut_prompt,
                                   av_prompt=self.av_prompt if sys.platform == "win32" else None)
            except Exception as e:                          # noqa: BLE001
                log(f"Ошибка: {e}")
            finally:
                job.finished = True
                self.bridge.call.emit(lambda: self.finished(ok))
        threading.Thread(target=work, daemon=True).start()

    def show_progress(self):
        job = self.job
        if not job:
            return
        self.status.setText(str(job.stage or ""))
        if job.progress is None:
            self.bar.setRange(0, 0)
        else:
            self.bar.setRange(0, 100)
            self.bar.setValue(int(job.progress))

    def finished(self, ok):
        self.job = None
        self.start_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.bar.setRange(0, 100)
        self.bar.setValue(100 if ok else 0)
        self.status.setText("Готово." if ok else "Не получилось. Подробности в журнале.")
        self.history_tab.refresh()

    def cancel(self):
        if self.job and self.question("Прервать?", "Остановить работу?", [("Остановить", True)], False) and self.job:
            self.job.cancel()

    def closeEvent(self, event):
        if self.job:
            if not self.question("Идёт работа", "Прервать задачу и выйти?", [("Выйти", True)], False):
                event.ignore()
                return
            if self.job:
                self.job.cancel()
        event.accept()


def main():
    app = QApplication(sys.argv)
    win = Window()
    win.show()
    app.exec()
    return win.switch


if __name__ == "__main__":
    sys.exit(0 if main() != "classic" else P.run_gui(window="classic"))
