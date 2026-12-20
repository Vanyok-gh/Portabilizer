"""Окно Portabilizer на Qt: все вкладки полной версии, включая режим R (радикальный) и несколько источников через « | ».

Портирование делает тот же portabilize(), что и в старом окне. Запуск из исходников: Portabilizer-qt.bat. Нужен PySide6.
"""
import base64
import json
import math
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPixmap, QRadialGradient
from PySide6.QtWidgets import (QApplication, QCheckBox, QColorDialog, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QProgressBar,
                               QPushButton, QSlider, QTabWidget, QVBoxLayout, QWidget)

import portabilizer_v8 as P
import pzp_look
import pzp_qt_anim as QA
import pzp_qt_look as QL
from pzp_qt_history import HistoryTab
from pzp_qt_tabs import DiagTab, IsoTab, LangTab, VersionTab

RUNS = (("Авто (без UAC, если exe просит админа)", "auto"), ("Всегда без UAC", "noadmin"),
        ("Всегда с UAC (как в оригинале)", "admin"))
OPTIONS = (("tga_png", "Скриншоты игры: TGA в PNG после выхода"),
           ("nofso", "Отключить оптимизацию во весь экран (старые игры)"),
           ("slim_trim", "Убрать лишнее (установщики VC/DirectX, чужие Readme)"),
           ("slim_compress", "Сжать папку средствами NTFS"),
           ("force_fsgame", "X-Ray: заменить fsgame.ltx стандартным (если игра не стартует из-за путей)"),
           ("dgvoodoo", "Старая графика (dgVoodoo2: DirectDraw и Direct3D 8, скачивается с GitHub)"),
           ("physx_local", "PhysX без админа (старые игры: положить PhysXCore.dll рядом, исправить physxloader.dll)"))
MODES = (("Авто", "auto"), ("Только распаковка", "extract"), ("Только установка (в App)", "install"),
         ("Только Launch.bat", "launcher"))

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
    def __init__(self, radical=False):
        super().__init__()
        self.radical = bool(radical)
        self.setWindowTitle(f"Portabilizer {P.APP_VERSION}")
        self.resize(900, 660)
        self.settings = P.load_settings()
        P.init_language(self.settings)
        self.history = P.History()
        self.job = None
        self.phase = 0.0
        self.picture = QPixmap(str(self.settings.get("qt_picture", "")))
        self.anim = None                    # анимированный фон (GIF), см. pzp_qt_anim
        self.anim_timer = QTimer(self)
        self.anim_timer.setSingleShot(True)
        self.anim_timer.timeout.connect(self.anim_step)
        self.bridge = Bridge()

        self.log = P.make_logger(self.bridge.line.emit)
        tabs = self.tabs = QTabWidget()
        tabs.addTab(self.converter_tab(), P.tr("Конвертер"))
        self.history_tab = HistoryTab(self)
        tabs.addTab(self.history_tab, P.tr("История"))
        self.diag_tab, self.version_tab = DiagTab(self), VersionTab(self)
        tabs.addTab(self.diag_tab, P.tr("Диагностика"))
        tabs.addTab(self.version_tab, P.tr("Версии"))
        tabs.addTab(IsoTab(self), P.tr("Образ ISO"))
        tabs.addTab(self.look_tab(), P.tr("Оформление"))
        tabs.addTab(LangTab(self), P.tr("Язык"))
        self.switch = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 20, 20, 20)
        outer.addWidget(tabs)
        self.bridge.line.connect(self.log_box.appendPlainText)
        self.apply_version()
        QTimer.singleShot(2500, self.version_tab.check)
        saved = self.settings.get("qt_anim", "")
        if saved and Path(saved).is_file():
            QTimer.singleShot(200, lambda: self.load_animation(saved, remember=False))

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
            g.addWidget(QLabel(P.tr(name)), row, 0)
            g.addWidget(edit, row, 1)
            box = QHBoxLayout()
            for text, slot in buttons:
                b = QPushButton(P.tr(text))
                b.clicked.connect(slot)
                box.addWidget(b)
            g.addLayout(box, row, 2)
        self.mode = QComboBox()
        self.mode.addItems([P.tr(m[0]) for m in MODES])
        g.addWidget(QLabel(P.tr("Режим:")), 3, 0)
        g.addWidget(self.mode, 3, 1)
        self.run = QComboBox()
        self.run.addItems([P.tr(r[0]) for r in RUNS])
        self.run.setCurrentIndex(next((i for i, r in enumerate(RUNS) if r[1] == self.settings.get("run_policy", "auto")), 0))
        self.run.currentIndexChanged.connect(lambda i: self.remember("run_policy", RUNS[i][1]))
        g.addWidget(QLabel(P.tr("Запуск:")), 4, 0)
        g.addWidget(self.run, 4, 1)
        opts = QGridLayout()
        for i, (key, text) in enumerate(OPTIONS):
            box = QCheckBox(P.tr(text))
            box.setChecked(bool(self.settings.get(key, False)))
            box.toggled.connect(lambda on, k=key: self.remember(k, on))
            opts.addWidget(box, i // 2, i % 2)
        g.addLayout(opts, 5, 0, 1, 3)
        buttons = QHBoxLayout()
        self.start_btn, self.cancel_btn = QPushButton(P.tr("Сделать портативным")), QPushButton(P.tr("Прервать"))
        self.start_btn.clicked.connect(self.start)
        self.cancel_btn.clicked.connect(self.cancel)
        self.cancel_btn.setEnabled(False)
        buttons.addWidget(self.start_btn)
        buttons.addWidget(self.cancel_btn)
        buttons.addStretch()
        g.addLayout(buttons, 6, 0, 1, 3)
        self.hint = QLabel("")
        self.hint.setWordWrap(True)
        self.hint.setStyleSheet("color: #ff6b6b;")
        g.addWidget(self.hint, 7, 0, 1, 3)
        self.status = QLabel("")
        g.addWidget(self.status, 8, 0, 1, 3)
        self.bar = QProgressBar()
        self.bar.setValue(0)
        g.addWidget(self.bar, 9, 0, 1, 3)
        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        g.addWidget(self.log_box, 10, 0, 1, 3)
        return tab

    def look_tab(self):
        tab = QWidget()
        g = QGridLayout(tab)
        self.themes = QL.all_themes()
        self.theme_boxes = []
        rows = ((P.tr("Тема:"), "appearance", self.appearance_choices),
                (P.tr("Тёмная красная (R):"), "dark_r", lambda: self.red_choices("dark")),
                (P.tr("Светлая красная (R):"), "light_r", lambda: self.red_choices("light")))
        for r, (label, key, getter) in enumerate(rows):
            box = QComboBox()
            g.addWidget(QLabel(label), r, 0)
            g.addWidget(box, r, 1, 1, 2)
            box.activated.connect(lambda _i, k=key, b=box: self.theme_chosen(k, b))
            self.theme_boxes.append((box, key, getter))
        self.swatches = QHBoxLayout()
        g.addLayout(self.swatches, 3, 0, 1, 3)
        self.swatch_note = QLabel("")
        self.swatch_note.setWordWrap(True)
        g.addWidget(self.swatch_note, 4, 0, 1, 3)
        row = QHBoxLayout()
        for text, slot in ((P.tr("Выбрать свой цвет..."), self.pick_color), (P.tr("Открыть папку themes"), self.open_themes),
                           (P.tr("Обновить список тем"), self.reload_themes)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch()
        g.addLayout(row, 5, 0, 1, 3)

        self.scale_box, self.alpha_box = QComboBox(), QComboBox()
        self.scale_box.addItems([f"{v} %" for v in pzp_look.SCALES])
        self.alpha_box.addItems([f"{v} %" for v in pzp_look.ALPHAS])
        self.scale_box.setCurrentText(f"{pzp_look.setting(self.settings, 'ui_scale', pzp_look.SCALES, 100)} %")
        self.alpha_box.setCurrentText(f"{pzp_look.setting(self.settings, 'ui_alpha', pzp_look.ALPHAS, 0)} %")
        self.scale_box.activated.connect(lambda _i: self.size_alpha("ui_scale", self.scale_box))
        self.alpha_box.activated.connect(lambda _i: self.size_alpha("ui_alpha", self.alpha_box))
        g.addWidget(QLabel(P.tr("Размер интерфейса:")), 6, 0)
        g.addWidget(self.scale_box, 6, 1)
        g.addWidget(QLabel(P.tr("Прозрачность окна:")), 7, 0)
        g.addWidget(self.alpha_box, 7, 1)

        g.addWidget(QLabel(P.tr("Прозрачность кнопок, вкладок и панелей:")), 8, 0, 1, 3)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 90)
        self.slider.setValue(int(self.settings.get("qt_alpha", 45)))
        self.slider.valueChanged.connect(lambda value: (self.remember("qt_alpha", value), self.restyle()))
        g.addWidget(self.slider, 9, 0, 1, 3)
        row = QHBoxLayout()
        for text, slot in ((P.tr("Выбрать картинку..."), self.pick_picture),
                           (P.tr("Добавить анимированную картинку..."), self.pick_animation),
                           (P.tr("Убрать картинку"), self.drop_picture)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch()
        g.addLayout(row, 10, 0, 1, 3)
        self.loop_blend = QCheckBox(P.tr("Анимация без шва: конец плавно переходит в начало"))
        self.loop_blend.setChecked(bool(self.settings.get("qt_anim_blend", True)))
        self.loop_blend.toggled.connect(self.loop_blend_changed)
        g.addWidget(self.loop_blend, 13, 0, 1, 3)
        self.moving = QCheckBox(P.tr("Движущийся фон (когда нет картинки)"))
        self.moving.setChecked(bool(self.settings.get("qt_animate", True)))
        self.moving.toggled.connect(lambda on: self.remember("qt_animate", on))
        g.addWidget(self.moving, 11, 0, 1, 3)
        g.addWidget(QLabel(P.tr("Вид движущегося фона:")), 12, 0)
        self.bg_style = QComboBox()
        for name, value in ((P.tr("Волны"), "waves"), (P.tr("Цветные пятна"), "blobs")):
            self.bg_style.addItem(name, value)
        self.bg_style.setCurrentIndex(1 if self.settings.get("qt_bg_style") == "blobs" else 0)
        self.bg_style.activated.connect(lambda _i: (self.remember("qt_bg_style", self.bg_style.currentData()), self.update()))
        g.addWidget(self.bg_style, 12, 1)
        old = QPushButton(P.tr("Старая версия"))
        old.setToolTip(P.tr("Старое окно Tkinter: режим R, несколько дисков"))
        old.clicked.connect(self.to_classic)
        g.addWidget(old, 14, 0)
        g.setRowStretch(15, 1)
        g.setColumnStretch(1, 1)
        self.fill_theme_boxes()
        return tab

    # ------------------------------------------------------------ оформление
    def appearance_choices(self):
        d = {P.trx(v): k for k, v in P.APPEARANCES.items()}
        d[P.trx(QL.SAMPLE["name"])] = "qt_blue"
        for tid, t in self.themes.items():
            if not t.get("r") and t.get("user"):
                d[P.trx(t["name"]) + P.tr(" (своя)")] = tid
        return d

    def red_choices(self, kind):
        return {P.trx(t["name"]) + (P.tr(" (своя)") if t.get("user") else ""): tid
                for tid, t in self.themes.items() if t.get("r") and t["kind"] == kind}

    def fill_theme_boxes(self):
        defaults = {"appearance": "qt_blue", "dark_r": "dark_r_charcoal", "light_r": "light_r"}
        for box, key, getter in self.theme_boxes:
            choices = getter()
            box.clear()
            box.addItems(list(choices))
            now = self.settings.get(key, defaults[key])
            box.setCurrentText(next((n for n, k in choices.items() if k == now), next(iter(choices), "")))

    def theme_chosen(self, key, box):
        choices = next(g for b, k, g in self.theme_boxes if k == key)()
        self.remember(key, choices.get(box.currentText(), self.settings.get(key)))
        self.restyle()

    def reload_themes(self):
        self.themes = QL.all_themes()
        self.fill_theme_boxes()
        self.restyle()

    def open_themes(self):
        d = P.app_dir() / "themes"
        try:
            d.mkdir(exist_ok=True)
            ex = d / P.tr("_пример.json")
            if not ex.exists():
                t = {k: v for k, v in self.themes["dark_r_charcoal"].items() if k not in ("id", "user")}
                t["name"] = P.tr("Моя тема")
                ex.write_text(json.dumps(t, ensure_ascii=False, indent=2), encoding="utf-8")
            P.reveal(d)
        except OSError as e:
            self.info("Portabilizer", P.tr("Не удалось открыть папку: {0}", e))

    def use_color(self, accent, tint):
        try:
            s = P.load_settings()
            QL.apply_color(s, accent, tint, self.theme["kind"])
            P.save_settings(s)
        except (ValueError, OSError) as e:
            self.info(P.tr("Свой цвет"), str(e))
            return
        self.settings = P.load_settings()
        self.reload_themes()

    def pick_color(self):
        col = QColorDialog.getColor(QColor(self.theme["accent"]), self, P.tr("Главный цвет (кнопки, прогресс)"))
        if not col.isValid():
            return
        tint = self.question(P.tr("Свой цвет"), P.tr("Подкрасить в этот цвет и фон окна?\n\nДа - фон станет выбранного цвета.\n"
                                                    "Нет - фон останется нейтральным, цвет будет только у кнопок и акцентов."),
                             [(P.tr("Да"), True), (P.tr("Нет"), False)], False)
        self.use_color(col.name(), col.name() if tint else None)

    def size_alpha(self, key, box):
        self.remember(key, int(box.currentText().split()[0]))
        self.restyle()

    def restyle(self):
        self.settings = P.load_settings()
        self.theme = QL.chosen_theme(self.settings, self.themes, P.system_prefers_dark(), self.radical)
        k = 1 - self.slider.value() / 100
        scale = pzp_look.setting(self.settings, "ui_scale", pzp_look.SCALES, 100)
        self.setStyleSheet(QL.style_sheet(self.theme, int(210 * k), int(90 * k), int(230 * k), int(170 * k), scale))
        self.setWindowOpacity(1 - pzp_look.setting(self.settings, "ui_alpha", pzp_look.ALPHAS, 0) / 100)
        while self.swatches.count():
            item = self.swatches.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for role in QL.SHADES:
            sw = QFrame()
            sw.setFixedSize(34, 22)
            sw.setStyleSheet(f"background: {self.theme[role]}; border: 1px solid {self.theme['border']};")
            self.swatches.addWidget(sw)
        self.swatches.addStretch()
        self.swatch_note.setText(P.tr("Сейчас: ") + P.trx(self.theme["name"]) + P.tr(
            ". Цвета: фон, поля, кнопки, текст, второстепенный, акцент, успех, предупреждение, ошибка."))
        self.update()

    def remember(self, key, value):
        self.settings = P.load_settings()
        self.settings[key] = value
        P.save_settings(self.settings)

    def pick_picture(self):
        path, _ = QFileDialog.getOpenFileName(self, P.tr("Картинка"), "", P.tr("Картинки") + " (*.png *.jpg *.jpeg *.bmp)")
        if not path:
            return
        pix = QPixmap(path)
        if pix.isNull():
            self.info("Portabilizer", P.tr("Не удалось использовать картинку: {0}", P.tr("картинка не читается")))
            return
        self.picture = pix
        self.anim = None
        self.anim_timer.stop()
        self.remember("qt_anim", "")
        self.remember("qt_picture", path)
        small = pix.toImage().scaled(64, 64, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).convertToFormat(QImage.Format_RGB32)
        main, accent = pzp_look.palette(QL.image_sample(small))     # цвета окна и кнопок под картинку
        self.use_color(accent, main)

    def pick_animation(self):
        path, _ = QFileDialog.getOpenFileName(self, P.tr("Анимированная картинка"), "",
                                              P.tr("Анимация") + " (*.gif *.webp *.apng)")
        if path:
            self.load_animation(path)

    def load_animation(self, path, remember=True) -> bool:
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            data = QA.load(path, self.loop_blend.isChecked())
        finally:
            QApplication.restoreOverrideCursor()
        if not data:
            if remember:
                self.info("Portabilizer", P.tr("Не удалось использовать картинку: {0}", P.tr("это не анимация или файл не читается")))
            return False
        self.anim = QA.Player(*data)
        self.picture = QPixmap()
        if remember:
            self.remember("qt_anim", path)
            self.remember("qt_picture", "")
            small = self.anim.frame().scaled(64, 64, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            main, accent = pzp_look.palette(QL.image_sample(small.convertToFormat(QImage.Format_RGB32)))
            self.use_color(accent, main)
        self.anim_timer.start(self.anim.delay())
        self.update()
        return True

    def anim_step(self):
        if not self.anim:
            return
        self.anim.advance()
        if not self.isMinimized():
            self.update()
        self.anim_timer.start(self.anim.delay())

    def loop_blend_changed(self, on):
        self.remember("qt_anim_blend", on)
        path = self.settings.get("qt_anim", "")
        if self.anim and path:
            self.load_animation(path, remember=False)

    def drop_picture(self):
        self.picture = QPixmap()
        self.anim = None
        self.anim_timer.stop()
        self.remember("qt_picture", "")
        self.remember("qt_anim", "")
        self.update()

    def animate(self):
        if self.picture.isNull() and not self.anim and self.moving.isChecked() and not self.isMinimized():
            self.phase += 0.015
            self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        w, h = self.width(), self.height()
        if self.anim:
            frame = self.anim.frame()
            img = frame.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.FastTransformation)
            p.drawImage((w - img.width()) // 2, (h - img.height()) // 2, img)
            return
        if not self.picture.isNull():
            img = self.picture.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            p.drawPixmap((w - img.width()) // 2, (h - img.height()) // 2, img)
            return
        p.fillRect(self.rect(), QColor(self.theme["bg"]))
        if self.bg_style.currentData() == "waves":
            QA.paint_waves(p, w, h, self.phase, QL.blobs(self.theme), self.theme["kind"] == "light")
            return
        for i, color in enumerate(QL.blobs(self.theme)):
            a = self.phase * (1 + i * 0.35) + i * 2.1
            center = QPointF(w * (0.5 + 0.4 * math.cos(a)), h * (0.5 + 0.4 * math.sin(a * 1.3)))
            grad = QRadialGradient(center, max(w, h) * 0.55)
            grad.setColorAt(0, QColor(color).darker(150) if self.theme["kind"] == "light" else QColor(color))
            grad.setColorAt(1, QColor(0, 0, 0, 0))
            p.fillRect(self.rect(), grad)

    # ------------------------------------------------------------ выбор путей
    def pick_file(self):
        path, _ = QFileDialog.getOpenFileName(self, P.tr("Установщик, архив или программа"))
        if path:
            self.src.setText(path)
            self.dst.setText(self.dst.text() or str(Path(path).parent))

    def pick_folder(self):
        path = QFileDialog.getExistingDirectory(self, P.tr("Папка с программой или игрой"))
        if path:
            old = self.src.text().strip()
            self.src.setText(f"{old}{P.SOURCES_SEP}{path}" if self.radical and old and Path(old.split(P.SOURCES_SEP)[0]).is_dir() else path)
            self.dst.setText(self.dst.text() or str(Path(path).parent))

    def pick_dst(self):
        self.dst.setText(QFileDialog.getExistingDirectory(self, P.tr("Куда сложить результат")) or self.dst.text())

    def pick_exe(self):
        path, _ = QFileDialog.getOpenFileName(self, P.tr("Главный exe"), "", P.tr("Программы (*.exe)"))
        if path:
            self.main_exe.setText(path)

    # ------------------------------------------------------------ вопросы во время работы
    def apply_version(self):
        """Обычная версия или R: заголовок, кнопка запуска, подсказка, красная тема и значок."""
        r = self.radical
        self.setWindowTitle(P.tr("Portabilizer (R) - радикальный режим") if r else f"Portabilizer {P.APP_VERSION}")
        self.start_btn.setText(P.tr("Сделать портативным (R)") if r else P.tr("Сделать портативным"))
        self.hint.setText(P.r_hint() if r else "")
        self.hint.setVisible(r)
        try:
            data = base64.b64decode(P.ICONS["red64" if r else "blue64"])
            pm = QPixmap()
            pm.loadFromData(data)
            self.setWindowIcon(QIcon(pm))
        except Exception:                                   # noqa: BLE001 - значок необязателен
            pass
        self.restyle()

    def set_radical(self, radical):
        if self.job:
            self.info("Portabilizer", P.tr("Сначала дождитесь конца задачи или прервите её."))
            return
        self.radical = bool(radical)
        self.apply_version()

    def to_classic(self):
        if self.job:
            self.info("Portabilizer", "Сначала дождитесь конца задачи или прервите её.")
            return
        s = P.load_settings()
        s["window"] = "classic"
        P.save_settings(s)
        self.switch = "classic_r" if self.radical else "classic"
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
        box.setWindowTitle(P.trx(title))
        box.setTextFormat(Qt.PlainText)
        box.setText(P.trx(text))
        made = {box.addButton(P.trx(label), QMessageBox.ActionRole): value for label, value in buttons}
        closer = box.addButton(P.tr("Закрыть"), QMessageBox.RejectRole)
        box.setEscapeButton(closer)
        box.exec()
        return made.get(box.clickedButton(), default)

    def av_prompt(self, kind, res):
        if kind == "failed":
            return self.bridge.ask(lambda: self.question(
                "Проверить не удалось",
                f"Microsoft Defender не смог проверить:\n{res.target}\n\nПричина: {res.reason}\n\n"
                "Это НЕ означает, что файл чистый.", [("Продолжить без проверки", True)], False))

        if kind == "suspicious":
            def suspicious():
                choice = self.question(
                    "Подозрительный файл",
                    f"Антивирус считает файл подозрительным:\n{res.target}\n\n" + "\n".join(res.threats),
                    [("Открыть антивирус", "open"), ("Продолжить на свой риск", "go")], "stop")
                if choice == "go" and not self.question(
                        "Подозрительный файл", "Точно продолжить? Файл может навредить компьютеру.",
                        [("Да, продолжить", True)], False):
                    return False
                return {"open": "open", "go": True}.get(choice, False)
            return self.bridge.ask(suspicious)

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
            label, ok = QInputDialog.getItem(self, P.tr("Какую программу запускать?"), P.tr("Главная программа:"),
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
            self.status.setText(P.tr("Пауза: освободите место и нажмите «Продолжить» в окне."))
            QTimer.singleShot(15000, lambda: self.job is job and job.paused and self.low_space(job, text))

    # ------------------------------------------------------------ работа
    def radical_confirm(self, src):
        """Подтверждение перед удалением исходника. Возвращает папку результата или None, если отказались."""
        yes = [(P.tr("Продолжить"), True)]
        warn = lambda text: self.info("Portabilizer (R)", text) or None   # noqa: E731
        if isinstance(src, list):
            paths = [Path(x) for x in src]
            for x in paths:
                why = P.radical_unsafe_source(x)
                if why:
                    return warn(P.tr("{0}: {1}. Режим R для такого пути отключён.", x.name, P.trx(why)))
            listing = "\n".join(f"  {x.name}  ({P.tr('папка') if x.is_dir() else P.tr('файл')})" for x in paths[:8])
            if len(paths) > 8:
                listing += P.tr("\n  ... и ещё {0}", len(paths) - 8)
            ask = self.question(
                P.tr("Portabilizer (R): исходные папки и файлы будут удалены"),
                P.tr("Вы правда хотите сделать это портативным в радикальном режиме?\n\nПосле успешной сборки будут УДАЛЕНЫ НАВСЕГДА (мимо корзины):\n{0}\nвсего {1}.\n\nЕсли это диск Relic (gameInst.exe и Data), его файлы не копируются, а ПЕРЕНОСЯТСЯ в App: если прервать работу посередине, папка диска останется неполной.\n\nУдаление произойдёт только если сборка удалась и всё проверено. Результат будет создан рядом с первой папкой.\n\nПродолжить?",
                     listing, P.fmt_size(P.radical_sources_size(paths))), yes, False)
            return str(paths[0].parent) if ask else None
        sp = Path(src)
        if not sp.is_file():
            return warn(P.tr("Файл не найден."))
        files = [f for f in P.source_group(sp) if f.exists()]
        total = sum(f.stat().st_size for f in files)
        listing = "\n".join(f"  {f.name}  ({P.fmt_size(f.stat().st_size)})" for f in files[:8])
        if len(files) > 8:
            listing += P.tr("\n  ... и ещё {0}", len(files) - 8)
        try:
            plain = P.detect_type(sp) == "plain"
        except OSError:
            plain = False
        if plain:
            ask = self.question(
                P.tr("Portabilizer (R): файл будет перенесён"),
                P.tr("{0} ({1}) будет ПЕРЕНЕСЁН в папку App рядом с собой: копии не создаётся, дополнительное место не нужно.\n\nНа прежнем месте файла больше не будет. Вернуть его можно, достав из папки App.\n\nПродолжить?", sp.name, P.fmt_size(total)), yes, False)
        else:
            ask = self.question(
                P.tr("Portabilizer (R): исходный файл будет удалён"),
                P.tr("Вы правда хотите сделать этот файл портативным в радикальном режиме?\n\nПосле успешной сборки будут УДАЛЕНЫ НАВСЕГДА (мимо корзины):\n{0}\nвсего {1}, а также временные копии.\n\nВернуть исходный файл потом будет нельзя. Если что-то пойдёт не так (например, игра не запустится), его придётся скачивать или ставить с платформы заново.\n\nУдаление произойдёт только если сборка удалась и всё проверено; при ошибке или отмене файл останется. Результат будет создан рядом с исходным файлом.\n\nПродолжить?", listing, P.fmt_size(total)), yes, False)
        return str(sp.parent) if ask else None

    def start(self):
        src, dst = self.src.text().strip(), self.dst.text().strip() or "."
        if self.job or not src:
            return
        mode = MODES[self.mode.currentIndex()][1]
        exe = self.main_exe.text()
        radical = self.radical and mode != "launcher"
        parts = [x.strip() for x in src.split(P.SOURCES_SEP) if x.strip()]
        if len(parts) > 1 or (len(parts) == 1 and Path(parts[0]).is_dir()):
            src = parts
        if radical:
            dst = self.radical_confirm(src)
            if dst is None:
                return
        s = self.settings = P.load_settings()
        P.RUN_POLICY["value"] = s.get("run_policy", "auto")
        P.COMPAT_OPTIONS["nofso"] = bool(s.get("nofso"))
        P.COMPAT_OPTIONS["force_fsgame"] = bool(s.get("force_fsgame"))
        P.COMPAT_OPTIONS["physx_local"] = bool(s.get("physx_local"))
        P.COMPAT_OPTIONS["dgvoodoo"] = bool(s.get("dgvoodoo"))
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
                if mode != "launcher" and not isinstance(src, list) and Path(src).is_file():
                    pre = P.preflight(Path(src), Path(dst), mode, radical)
                    if pre.get("exact"):
                        job.expected_total = pre["total"]
                    if pre["level"] != "ok" and not self.bridge.ask(lambda: self.question(
                            "Хватит ли места?", pre["text"], [("Начать всё равно", True)], False)):
                        log("Отменено перед стартом: мало места на диске.")
                        return
                ok = P.portabilize(src, dst, log, mode, exe, job=job, history=self.history,
                                   chooser=self.choose_exe, radical=radical, confirmed=radical, dx_prompt=self.dx_prompt,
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
        self.status.setText(P.trx(str(job.stage or "")))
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
        self.status.setText(P.tr("Готово.") if ok else P.tr("Не получилось. Подробности в журнале."))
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


def main(radical=False):
    """Окно Qt. Возвращает, что открыть дальше: "qt" (после смены языка), "classic" или None."""
    app = QApplication.instance() or QApplication(sys.argv)   # при смене языка окно открывается заново
    win = Window(radical)
    win.show()
    app.exec()
    P.RESTART["radical"] = win.radical                        # смена языка: версия (обычная или R) сохраняется
    return win.switch


if __name__ == "__main__":
    sys.exit(0 if main() != "classic" else P.run_gui(window="classic"))
