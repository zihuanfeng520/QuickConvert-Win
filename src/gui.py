"""Windows 11 Fluent Settings & Context Menu Manager GUI (zero Unicode emojis, Lucide SVG icons)."""
from __future__ import annotations

import os
import sys
import webbrowser
from pathlib import Path
from typing import Dict

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSlider,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .config import AppSettings, get_app_icon_path
from .converters.base import (
    find_edge,
    find_ffmpeg,
    find_libreoffice,
    is_com_progid_installed,
)
from .icons import load_svg_icon, load_svg_pixmap
from .registrar import (
    is_classic_context_menu_forced,
    is_classic_menu_registered,
    is_win11_modern_registered,
    is_windows_11,
    register_all,
    unregister_all,
)
from .rules import CATEGORIES, EXT_TO_CATEGORY, get_actions_for_extension
from .updater import ReleaseInfo, UpdateCheckWorker, UpdateDialog
from .version import APP_DISPLAY_NAME, APP_VERSION
from .worker import ProgressToastWindow

_APP_QSS = """
QMainWindow, QWidget#RootWidget {
    background-color: #0F141E;
    color: #E8ECF5;
    font-family: "Microsoft JhengHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
}
QTabWidget::pane {
    border: 1px solid #222B3E;
    background-color: #141B29;
    border-radius: 10px;
    top: -1px;
}
QTabBar::tab {
    background-color: #141B29;
    color: #94A3B8;
    padding: 9px 18px;
    margin-right: 4px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    border: 1px solid #222B3E;
    border-bottom: none;
    font-weight: 600;
}
QTabBar::tab:selected {
    background-color: #1E293B;
    color: #F8FAFC;
    border-color: #38BDF8;
}
QFrame#Card {
    background-color: #182132;
    border: 1px solid #263248;
    border-radius: 10px;
}
QFrame#DropZone {
    background-color: #131B2A;
    border: 1.5px dashed #334155;
    border-radius: 10px;
}
QFrame#DropZone:hover {
    border-color: #38BDF8;
}
QLabel#Muted {
    color: #94A3B8;
    font-size: 12px;
}
QLabel#SectionTitle {
    color: #F8FAFC;
    font-size: 14px;
    font-weight: 700;
}
QPushButton#PrimaryBtn {
    background-color: #2563EB;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 9px 18px;
    font-weight: 600;
}
QPushButton#PrimaryBtn:hover {
    background-color: #1D4ED8;
}
QPushButton#DangerBtn {
    background-color: #2B1A22;
    color: #FCA5A5;
    border: 1px solid #7F1D1D;
    border-radius: 8px;
    padding: 9px 16px;
    font-weight: 600;
}
QPushButton#DangerBtn:hover {
    background-color: #451A23;
}
QPushButton#SecondaryBtn {
    background-color: #1E293B;
    color: #E2E8F0;
    border: 1px solid #334155;
    border-radius: 7px;
    padding: 7px 14px;
}
QPushButton#SecondaryBtn:hover {
    border-color: #38BDF8;
    background-color: #27354C;
}
QCheckBox, QRadioButton {
    color: #E8ECF5;
    spacing: 8px;
}
QComboBox, QLineEdit {
    background-color: #0F172A;
    color: #F8FAFC;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 6px 10px;
    min-height: 22px;
}
QComboBox QAbstractItemView {
    background-color: #0F172A;
    color: #F8FAFC;
    selection-background-color: #2563EB;
    border: 1px solid #334155;
}
QScrollArea, QScrollArea > QWidget > QWidget {
    border: none;
    background: transparent;
}
"""


class DropTestZone(QFrame):
    """Drag-and-drop quick conversion zone inside the manager window."""

    def __init__(self, on_files_dropped) -> None:
        super().__init__()
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self._callback = on_files_dropped
        self.setMinimumHeight(76)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(12)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(load_svg_pixmap("zap", "#38BDF8", 22))
        lay.addWidget(icon_lbl)

        txt_box = QVBoxLayout()
        txt_box.setSpacing(2)
        t1 = QLabel("快速測試區：把檔案拖曳到這裡，立即執行該檔案最常用的轉換")
        t1.setStyleSheet("font-weight: 600; color: #E2E8F0;")
        t2 = QLabel("支援 Word / PDF / Excel / PPT / 圖片 / 影片 / 音訊（不覆蓋原檔）")
        t2.setObjectName("Muted")
        txt_box.addWidget(t1)
        txt_box.addWidget(t2)
        lay.addLayout(txt_box, 1)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            self._callback(paths)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.settings = AppSettings.load()
        self._cat_checks: Dict[str, QCheckBox] = {}
        self._active_toast: ProgressToastWindow | None = None
        self._update_worker: UpdateCheckWorker | None = None

        self.setWindowTitle(f"{APP_DISPLAY_NAME}  v{APP_VERSION}")
        self.resize(840, 760)
        self.setMinimumSize(740, 660)
        icon_path = get_app_icon_path()
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        root = QWidget()
        root.setObjectName("RootWidget")
        self.setCentralWidget(root)
        self.setStyleSheet(_APP_QSS)

        main_lay = QVBoxLayout(root)
        main_lay.setContentsMargins(20, 18, 20, 18)
        main_lay.setSpacing(14)

        main_lay.addWidget(self._build_header())

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_menu_tab(), load_svg_icon("zap", "#38BDF8", 16), "右鍵選單設定")
        self.tabs.addTab(self._build_quality_tab(), load_svg_icon("sliders-horizontal", "#38BDF8", 16), "轉檔品質與引擎")
        main_lay.addWidget(self.tabs, 1)

        main_lay.addWidget(DropTestZone(self._handle_dropped_files))
        main_lay.addLayout(self._build_footer())

        self._refresh_status()
        if self.settings.check_updates_on_launch and os.environ.get("QUICKCONVERT_NO_UPDATE_CHECK") != "1":
            QTimer.singleShot(900, lambda: self._start_update_check(manual=False))

    def _build_header(self) -> QWidget:
        card = QFrame()
        card.setObjectName("Card")
        lay = QHBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(14)

        logo = QLabel()
        logo.setPixmap(load_svg_pixmap("refresh-cw", "#38BDF8", 32))
        lay.addWidget(logo)

        info = QVBoxLayout()
        info.setSpacing(3)
        title = QLabel(f"{APP_DISPLAY_NAME}  v{APP_VERSION}")
        title.setStyleSheet("font-size: 17px; font-weight: 700; color: #F8FAFC;")
        info.addWidget(title)

        self.status_lbl = QLabel("正在偵測右鍵選單狀態...")
        self.status_lbl.setObjectName("Muted")
        info.addWidget(self.status_lbl)
        lay.addLayout(info, 1)

        self.badge_lbl = QLabel()
        self.badge_lbl.setStyleSheet(
            "background-color: #162B24; color: #4ADE80; border: 1px solid #166534; "
            "border-radius: 12px; padding: 5px 12px; font-weight: 600; font-size: 12px;"
        )
        lay.addWidget(self.badge_lbl)
        return card

    def _build_menu_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(14)

        # Style selection
        style_card = QFrame()
        style_card.setObjectName("Card")
        s_lay = QVBoxLayout(style_card)
        s_lay.setContentsMargins(14, 12, 14, 12)
        s_lay.setSpacing(8)
        st = QLabel("右鍵選單外觀模式")
        st.setObjectName("SectionTitle")
        s_lay.addWidget(st)

        self.style_group = QButtonGroup(self)
        self.rb_scheme2 = QRadioButton("方案 2（預設）：最常用項目直接單擊（如「轉成 MP3 / PDF」）＋ 下方「快速轉檔 >」停頓展開其餘格式")
        self.rb_scheme1 = QRadioButton("方案 1（精簡）：單一「快速轉檔 >」項目，滑鼠停頓後展開該檔案所有轉換格式")
        self.style_group.addButton(self.rb_scheme2)
        self.style_group.addButton(self.rb_scheme1)
        if self.settings.menu_style == "scheme1":
            self.rb_scheme1.setChecked(True)
        else:
            self.rb_scheme2.setChecked(True)
        s_lay.addWidget(self.rb_scheme2)
        s_lay.addWidget(self.rb_scheme1)

        note = QLabel("註：Windows 11 新版縮減右鍵選單受系統規範限制，第一層統一顯示「快速轉檔 >」並在展開第一格放置最常用轉換。")
        note.setObjectName("Muted")
        note.setWordWrap(True)
        s_lay.addWidget(note)
        lay.addWidget(style_card)

        # Category checkboxes in scroll area
        cat_header = QHBoxLayout()
        ct = QLabel("啟用的檔案類型（依副檔名自動顯示對應選項）")
        ct.setObjectName("SectionTitle")
        cat_header.addWidget(ct, 1)

        btn_all = QPushButton("全選")
        btn_all.setObjectName("SecondaryBtn")
        btn_all.clicked.connect(lambda: self._set_all_categories(True))
        btn_none = QPushButton("全不選")
        btn_none.setObjectName("SecondaryBtn")
        btn_none.clicked.connect(lambda: self._set_all_categories(False))
        cat_header.addWidget(btn_all)
        cat_header.addWidget(btn_none)
        lay.addLayout(cat_header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        grid = QGridLayout(inner)
        grid.setContentsMargins(0, 0, 4, 0)
        grid.setSpacing(8)

        enabled_set = set(self.settings.enabled_categories)
        for idx, cat in enumerate(CATEGORIES):
            c_card = QFrame()
            c_card.setObjectName("Card")
            c_lay = QHBoxLayout(c_card)
            c_lay.setContentsMargins(12, 8, 12, 8)
            c_lay.setSpacing(10)

            ic = QLabel()
            ic.setPixmap(load_svg_pixmap(cat.icon_name, "#38BDF8", 20))
            c_lay.addWidget(ic)

            cb = QCheckBox(cat.name)
            cb.setChecked(cat.id in enabled_set)
            cb.setStyleSheet("font-weight: 600;")
            self._cat_checks[cat.id] = cb

            text_col = QVBoxLayout()
            text_col.setSpacing(2)
            text_col.addWidget(cb)
            desc = QLabel(cat.description)
            desc.setObjectName("Muted")
            desc.setWordWrap(True)
            text_col.addWidget(desc)
            c_lay.addLayout(text_col, 1)

            grid.addWidget(c_card, idx // 2, idx % 2)

        scroll.setWidget(inner)
        lay.addWidget(scroll, 1)
        return page

    def _build_quality_tab(self) -> QWidget:
        outer_page = QWidget()
        outer_lay = QVBoxLayout(outer_page)
        outer_lay.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(10)

        # Quality parameters card
        q_card = QFrame()
        q_card.setObjectName("Card")
        q_grid = QGridLayout(q_card)
        q_grid.setContentsMargins(14, 11, 14, 11)
        q_grid.setSpacing(7)

        q_title = QLabel("轉換品質與通知設定")
        q_title.setObjectName("SectionTitle")
        q_grid.addWidget(q_title, 0, 0, 1, 3)

        # JPG quality
        q_grid.addWidget(QLabel("JPG 輸出畫質"), 1, 0)
        self.jpg_slider = QSlider(Qt.Orientation.Horizontal)
        self.jpg_slider.setRange(70, 100)
        self.jpg_slider.setValue(self.settings.jpg_quality)
        self.jpg_val_lbl = QLabel(f"{self.settings.jpg_quality}%")
        self.jpg_slider.valueChanged.connect(lambda v: self.jpg_val_lbl.setText(f"{v}%"))
        q_grid.addWidget(self.jpg_slider, 1, 1)
        q_grid.addWidget(self.jpg_val_lbl, 1, 2)

        # WebP quality
        q_grid.addWidget(QLabel("WebP 輸出畫質"), 2, 0)
        self.webp_slider = QSlider(Qt.Orientation.Horizontal)
        self.webp_slider.setRange(60, 100)
        self.webp_slider.setValue(self.settings.webp_quality)
        self.webp_val_lbl = QLabel(f"{self.settings.webp_quality}%")
        self.webp_slider.valueChanged.connect(lambda v: self.webp_val_lbl.setText(f"{v}%"))
        q_grid.addWidget(self.webp_slider, 2, 1)
        q_grid.addWidget(self.webp_val_lbl, 2, 2)

        # MP3 Bitrate
        q_grid.addWidget(QLabel("MP3 預設位元率"), 3, 0)
        self.mp3_combo = QComboBox()
        self.mp3_combo.addItems(["192k", "256k", "320k"])
        idx = self.mp3_combo.findText(self.settings.mp3_bitrate)
        self.mp3_combo.setCurrentIndex(idx if idx >= 0 else 2)
        q_grid.addWidget(self.mp3_combo, 3, 1, 1, 2)

        # PDF DPI
        q_grid.addWidget(QLabel("PDF / 簡報轉圖解析度"), 4, 0)
        self.dpi_combo = QComboBox()
        self.dpi_combo.addItems(["150 DPI (標準)", "200 DPI (高清推薦)", "300 DPI (印刷級)"])
        dpi_map = {150: 0, 200: 1, 300: 2}
        self.dpi_combo.setCurrentIndex(dpi_map.get(self.settings.pdf_dpi, 1))
        q_grid.addWidget(self.dpi_combo, 4, 1, 1, 2)

        self.auto_close_cb = QCheckBox("轉換完成後自動關閉右下角進度卡片（滑鼠移入時暫停）")
        self.auto_close_cb.setChecked(self.settings.auto_close_toast)
        q_grid.addWidget(self.auto_close_cb, 5, 0, 1, 3)

        lay.addWidget(q_card)

        # Engine status card
        e_card = QFrame()
        e_card.setObjectName("Card")
        e_lay = QVBoxLayout(e_card)
        e_lay.setContentsMargins(14, 11, 14, 11)
        e_lay.setSpacing(6)

        et = QLabel("本機轉檔引擎狀態（無需 Office 也能離線運行）")
        et.setObjectName("SectionTitle")
        e_lay.addWidget(et)

        ffmpeg_ok = find_ffmpeg() is not None
        office_ok = any(
            is_com_progid_installed(p)
            for p in ("Word.Application", "KWPS.Application", "Excel.Application", "PowerPoint.Application")
        )
        edge_ok = find_edge() is not None
        lo_path = find_libreoffice(self.settings.libreoffice_path)

        engines = [
            ("影音引擎 (內建 FFmpeg)", ffmpeg_ok, "已內建就緒" if ffmpeg_ok else "未找到"),
            ("原生 Office / WPS COM", office_ok, "已偵測（優先使用 100% 原版排版）" if office_ok else "未安裝（自動改用內建免安裝引擎）"),
            ("內建免安裝 PDF 引擎 (Edge)", edge_ok, "系統內建就緒（無 Office 裸機保底）" if edge_ok else "未偵測到 Edge"),
            ("LibreOffice 選配高還原引擎", lo_path is not None, str(lo_path) if lo_path else "未安裝（選配，可支援舊版 .doc/.xls/.ppt）"),
        ]
        for label, ok, detail in engines:
            row = QHBoxLayout()
            ic = QLabel()
            ic.setPixmap(load_svg_pixmap("circle-check" if ok else "info", "#4ADE80" if ok else "#94A3B8", 16))
            row.addWidget(ic)
            lbl = QLabel(f"<b>{label}</b>：{detail}")
            lbl.setWordWrap(True)
            row.addWidget(lbl, 1)
            e_lay.addLayout(row)

        # Optional custom LibreOffice path row
        lo_row = QHBoxLayout()
        self.lo_edit = QLineEdit(self.settings.libreoffice_path)
        self.lo_edit.setPlaceholderText("（選填）手動指定 soffice.exe 路徑，留空則自動偵測")
        lo_browse = QPushButton("瀏覽...")
        lo_browse.setObjectName("SecondaryBtn")
        lo_browse.clicked.connect(self._browse_libreoffice)
        lo_dl = QPushButton("下載 LibreOffice")
        lo_dl.setObjectName("SecondaryBtn")
        lo_dl.setIcon(load_svg_icon("download", "#38BDF8", 15))
        lo_dl.clicked.connect(lambda: webbrowser.open("https://www.libreoffice.org/download/download-libreoffice/"))
        lo_row.addWidget(self.lo_edit, 1)
        lo_row.addWidget(lo_browse)
        lo_row.addWidget(lo_dl)
        e_lay.addLayout(lo_row)

        lay.addWidget(e_card)

        # Software update card (GitHub Releases)
        u_card = QFrame()
        u_card.setObjectName("Card")
        u_lay = QHBoxLayout(u_card)
        u_lay.setContentsMargins(16, 12, 16, 12)
        u_lay.setSpacing(12)

        u_icon = QLabel()
        u_icon.setPixmap(load_svg_pixmap("circle-arrow-up", "#38BDF8", 20))
        u_lay.addWidget(u_icon)

        u_col = QVBoxLayout()
        u_col.setSpacing(4)
        u_title = QLabel(f"軟體更新（目前版本 v{APP_VERSION}）")
        u_title.setObjectName("SectionTitle")
        u_col.addWidget(u_title)

        self.auto_update_cb = QCheckBox("每次開啟時自動檢查更新（透過 GitHub Releases，不強制升級）")
        self.auto_update_cb.setChecked(self.settings.check_updates_on_launch)
        self.auto_update_cb.toggled.connect(self._on_auto_update_toggled)
        u_col.addWidget(self.auto_update_cb)
        u_lay.addLayout(u_col, 1)

        self.check_update_btn = QPushButton("手動檢查更新")
        self.check_update_btn.setObjectName("SecondaryBtn")
        self.check_update_btn.setIcon(load_svg_icon("refresh-cw", "#38BDF8", 15))
        self.check_update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.check_update_btn.clicked.connect(lambda: self._start_update_check(manual=True))
        u_lay.addWidget(self.check_update_btn)

        lay.addWidget(u_card)
        lay.addStretch(1)
        scroll.setWidget(page)
        outer_lay.addWidget(scroll)
        return outer_page

    def _build_footer(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(10)

        self.remove_btn = QPushButton("移除所有右鍵選單")
        self.remove_btn.setObjectName("DangerBtn")
        self.remove_btn.setIcon(load_svg_icon("trash-2", "#FCA5A5", 16))
        self.remove_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_btn.clicked.connect(self._on_unregister)
        row.addWidget(self.remove_btn)

        row.addStretch(1)

        self.apply_btn = QPushButton("儲存並套用右鍵選單")
        self.apply_btn.setObjectName("PrimaryBtn")
        self.apply_btn.setIcon(load_svg_icon("shield-check", "#FFFFFF", 16))
        self.apply_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.apply_btn.clicked.connect(self._on_apply)
        row.addWidget(self.apply_btn)
        return row

    def _set_all_categories(self, checked: bool) -> None:
        for cb in self._cat_checks.values():
            cb.setChecked(checked)

    def _browse_libreoffice(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "選擇 LibreOffice (soffice.exe)", "", "Executable (soffice.exe);;All Files (*.*)"
        )
        if path:
            self.lo_edit.setText(path)

    def _collect_settings(self) -> AppSettings:
        dpi_values = [150, 200, 300]
        return AppSettings(
            enabled_categories=[cid for cid, cb in self._cat_checks.items() if cb.isChecked()],
            menu_style="scheme1" if self.rb_scheme1.isChecked() else "scheme2",
            jpg_quality=self.jpg_slider.value(),
            webp_quality=self.webp_slider.value(),
            mp3_bitrate=self.mp3_combo.currentText(),
            pdf_dpi=dpi_values[max(0, self.dpi_combo.currentIndex())],
            auto_close_toast=self.auto_close_cb.isChecked(),
            libreoffice_path=self.lo_edit.text().strip(),
            check_updates_on_launch=self.auto_update_cb.isChecked(),
            skipped_update_version=self.settings.skipped_update_version,
        )

    def _refresh_status(self) -> None:
        win_label = "Windows 11" if is_windows_11() else "Windows 10"
        classic_on = is_classic_menu_registered()
        modern_on = is_win11_modern_registered()
        forced_classic = is_classic_context_menu_forced()

        if is_windows_11():
            mode_txt = "傳統右鍵模式" if forced_classic else "新版右鍵模式"
            detail = (
                f"系統：{win_label}（{mode_txt}）  |  "
                f"傳統選單：{'已啟用' if classic_on else '未註冊'}  |  "
                f"Win11 新版第一層選單：{'已啟用' if modern_on else '未註冊'}"
            )
        else:
            detail = f"系統：{win_label}  |  右鍵選單：{'已啟用' if classic_on else '未註冊'}"
        self.status_lbl.setText(detail)

        if classic_on or modern_on:
            self.badge_lbl.setText("右鍵選單已啟用")
            self.badge_lbl.setStyleSheet(
                "background-color: #162B24; color: #4ADE80; border: 1px solid #166534; "
                "border-radius: 12px; padding: 5px 12px; font-weight: 600; font-size: 12px;"
            )
        else:
            self.badge_lbl.setText("尚未註冊右鍵")
            self.badge_lbl.setStyleSheet(
                "background-color: #2B2118; color: #FBBF24; border: 1px solid #92400E; "
                "border-radius: 12px; padding: 5px 12px; font-weight: 600; font-size: 12px;"
            )

    def _on_apply(self) -> None:
        self.settings = self._collect_settings()
        self.settings.save()
        ext_count, modern_ok, modern_msg = register_all(self.settings)
        self._refresh_status()
        if self.settings.check_updates_on_launch and os.environ.get("QUICKCONVERT_NO_UPDATE_CHECK") != "1":
            QTimer.singleShot(900, lambda: self._start_update_check(manual=False))
        msg = f"已套用設定並註冊 {ext_count} 種檔案副檔名的右鍵選單。\n{modern_msg}"
        if modern_ok:
            QMessageBox.information(self, APP_DISPLAY_NAME, msg)
        else:
            QMessageBox.warning(
                self,
                APP_DISPLAY_NAME,
                msg + "\n\n提示：傳統右鍵選單已立即生效；若需啟用 Win11 新版第一層右鍵，請使用安裝程式重新安裝以匯入本機憑證。",
            )

    def _on_auto_update_toggled(self, checked: bool) -> None:
        self.settings.check_updates_on_launch = checked
        self.settings.save()

    def _start_update_check(self, manual: bool) -> None:
        if self._update_worker is not None and self._update_worker.isRunning():
            return
        if manual:
            self.check_update_btn.setEnabled(False)
            self.check_update_btn.setText("檢查中...")
        worker = UpdateCheckWorker(manual=manual, parent=self)
        worker.update_available.connect(self._on_update_available)
        worker.up_to_date.connect(self._on_up_to_date)
        worker.check_failed.connect(self._on_update_failed)
        worker.finished.connect(self._on_update_worker_finished)
        self._update_worker = worker
        worker.start()

    def _on_update_worker_finished(self) -> None:
        self.check_update_btn.setEnabled(True)
        self.check_update_btn.setText("手動檢查更新")

    def _on_update_available(self, release: ReleaseInfo, manual: bool) -> None:
        if not manual and release.tag_name == self.settings.skipped_update_version:
            return
        dlg = UpdateDialog(release, parent=self)
        dlg.exec()
        if dlg.chosen_action == UpdateDialog.ACTION_SKIP:
            self.settings.skipped_update_version = release.tag_name
            self.settings.save()
        elif dlg.chosen_action == UpdateDialog.ACTION_DISABLE:
            self.settings.check_updates_on_launch = False
            self.auto_update_cb.setChecked(False)
            self.settings.save()

    def _on_up_to_date(self, latest_tag: str, manual: bool) -> None:
        if manual:
            QMessageBox.information(
                self,
                APP_DISPLAY_NAME,
                f"目前已是最新版本（v{APP_VERSION}，線上最新：{latest_tag}）。",
            )

    def _on_update_failed(self, err_msg: str, manual: bool) -> None:
        if manual:
            QMessageBox.warning(self, APP_DISPLAY_NAME, f"檢查更新失敗：\n{err_msg}")

    def _on_unregister(self) -> None:
        unregister_all()
        self._refresh_status()
        if self.settings.check_updates_on_launch and os.environ.get("QUICKCONVERT_NO_UPDATE_CHECK") != "1":
            QTimer.singleShot(900, lambda: self._start_update_check(manual=False))
        QMessageBox.information(self, APP_DISPLAY_NAME, "已完整移除所有 QuickConvert 右鍵選單項目。")

    def _handle_dropped_files(self, paths: list[str]) -> None:
        self.settings = self._collect_settings()
        self.settings.save()

        grouped: dict[str, list[str]] = {}
        unsupported: list[str] = []
        for p in paths:
            ext = Path(p).suffix.lower()
            if ext not in EXT_TO_CATEGORY:
                unsupported.append(Path(p).name)
                continue
            primary, _ = get_actions_for_extension(ext)
            if primary:
                grouped.setdefault(primary.target_id, []).append(p)

        if not grouped:
            QMessageBox.warning(self, APP_DISPLAY_NAME, "拖入的檔案格式目前不在支援清單內。")
            return

        if self._active_toast is None or not self._active_toast.isVisible():
            self._active_toast = ProgressToastWindow(self.settings)
            self._active_toast.show()
        for tid, files in grouped.items():
            self._active_toast.add_jobs(tid, files)

        if unsupported:
            QTimer.singleShot(
                100,
                lambda: QMessageBox.information(
                    self, APP_DISPLAY_NAME, f"已略過不支援的檔案：{', '.join(unsupported[:5])}"
                ),
            )


def run_gui() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    win = MainWindow()
    win.show()
    return app.exec()
