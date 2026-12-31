"""Apple HIG / macOS System Settings-inspired Manager GUI for QuickConvert.

Follows apple-design skill principles:
- Neutral semantic Light & Dark palettes following Windows system appearance (>=4.5:1 contrast)
- macOS two-pane Sidebar + Inset Grouped Lists with hairline dividers
- Custom animated AppleToggleSwitch & AppleSegmentedControl
- Restraint: one prominent accent CTA per view, monochrome chrome, zero Unicode emojis
- Native Windows 11/10 DWM dark title bar integration
"""
from __future__ import annotations

import os
import sys
import webbrowser
from pathlib import Path
from typing import Dict, List

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .apple_widgets import (
    CATEGORY_BADGE_COLORS,
    DARK_TOKENS,
    LIGHT_TOKENS,
    AppleGroupedCard,
    AppleIconBadge,
    AppleSegmentedControl,
    AppleToggleSwitch,
    SidebarNavButton,
    ThemeTokens,
)
from .config import AppSettings, get_app_icon_path
from .converters.base import (
    find_edge,
    find_ffmpeg,
    find_libreoffice,
    is_com_progid_installed,
)
from .dwm import apply_window_dwm_style, is_system_dark_mode
from .icons import load_svg_icon, load_svg_pixmap
from .lo_manager import (
    LibreOfficeInstallWorker,
    find_managed_soffice,
    get_managed_libreoffice_size_mb,
    remove_managed_libreoffice,
)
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


def _build_qss(t: ThemeTokens) -> str:
    return f"""
    QMainWindow, QWidget#RootWidget {{
        background-color: {t.bg_window};
        color: {t.label};
        font-family: "Microsoft JhengHei UI", "Segoe UI", sans-serif;
        font-size: 13px;
    }}
    QFrame#Sidebar {{
        background-color: {t.bg_sidebar};
        border-right: 1px solid {t.separator};
    }}
    QFrame#BottomBar {{
        background-color: {t.bg_sidebar};
        border-top: 1px solid {t.separator};
    }}
    QLabel#PageTitle {{
        color: {t.label};
        font-size: 21px;
        font-weight: 700;
    }}
    QLabel#PageSubtitle {{
        color: {t.label_secondary};
        font-size: 12.5px;
    }}
    QLabel#GroupHeader {{
        color: {t.label_secondary};
        font-size: 11.5px;
        font-weight: 600;
        padding-left: 6px;
    }}
    QLabel#RowTitle {{
        color: {t.label};
        font-size: 13px;
        font-weight: 600;
    }}
    QLabel#RowSubtitle {{
        color: {t.label_secondary};
        font-size: 12px;
    }}
    QFrame#DropZone {{
        background-color: {t.bg_cell};
        border: 1px dashed {t.separator};
        border-radius: 12px;
    }}
    QFrame#DropZone:hover {{
        border-color: {t.accent};
    }}
    QPushButton#ProminentBtn {{
        background-color: {t.accent_fill};
        color: #FFFFFF;
        border: none;
        border-radius: 8px;
        padding: 8px 18px;
        min-height: 18px;
        font-weight: 600;
        font-size: 13px;
    }}
    QPushButton#ProminentBtn:hover {{
        background-color: {t.accent_fill_hover};
    }}
    QPushButton#SecondaryBtn {{
        background-color: {t.bg_elevated};
        color: {t.label};
        border: 1px solid {t.border_hairline};
        border-radius: 7px;
        padding: 6px 13px;
        min-height: 18px;
        font-size: 12.5px;
        font-weight: 500;
    }}
    QPushButton#SecondaryBtn:hover {{
        background-color: {t.bg_hover};
        border-color: {t.accent};
    }}
    QPushButton#DestructiveGhostBtn {{
        background-color: transparent;
        color: {t.red_text};
        border: 1px solid transparent;
        border-radius: 8px;
        padding: 7px 12px;
        font-size: 12.5px;
        font-weight: 600;
    }}
    QPushButton#DestructiveGhostBtn:hover {{
        background-color: rgba(255, 69, 58, 0.12);
    }}
    QPushButton#DestructiveGhostBtn:disabled {{
        color: {t.label_tertiary};
        background-color: transparent;
    }}
    QProgressBar#InlineProgress {{
        background-color: {t.switch_off};
        border: none;
        border-radius: 3px;
        height: 6px;
    }}
    QProgressBar#InlineProgress::chunk {{
        background-color: {t.accent};
        border-radius: 3px;
    }}
    QPushButton#LinkBtn {{
        background: transparent;
        color: {t.accent_text};
        border: none;
        padding: 4px 8px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#LinkBtn:hover {{
        text-decoration: underline;
    }}
    QComboBox, QLineEdit {{
        background-color: {t.input_bg};
        color: {t.label};
        border: 1px solid {t.border_hairline};
        border-radius: 7px;
        padding: 5px 10px;
        min-height: 22px;
        font-size: 12.5px;
    }}
    QComboBox:focus, QLineEdit:focus {{
        border-color: {t.accent};
    }}
    QComboBox QAbstractItemView {{
        background-color: {t.bg_cell};
        color: {t.label};
        selection-background-color: {t.accent_fill};
        selection-color: #FFFFFF;
        border: 1px solid {t.separator};
    }}
    QSlider::groove:horizontal {{
        height: 4px;
        background: {t.switch_off};
        border-radius: 2px;
    }}
    QSlider::sub-page:horizontal {{
        background: {t.accent};
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        background: #FFFFFF;
        border: 1px solid rgba(0, 0, 0, 0.25);
        width: 16px;
        height: 16px;
        margin: -6px 0;
        border-radius: 8px;
    }}
    QScrollArea, QScrollArea > QWidget > QWidget {{
        border: none;
        background: transparent;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 7px;
        margin: 4px 2px 4px 0;
    }}
    QScrollBar::handle:vertical {{
        background: {t.label_tertiary};
        border-radius: 3px;
        min-height: 28px;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    """


class DropTestZone(QFrame):
    """Minimal Apple-style drag-and-drop quick conversion zone."""

    def __init__(self, tokens: ThemeTokens, on_files_dropped) -> None:
        super().__init__()
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self._callback = on_files_dropped

        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 11, 14, 11)
        lay.setSpacing(12)

        badge = AppleIconBadge("zap", tokens.accent, size=28, icon_size=15)
        lay.addWidget(badge)

        col = QVBoxLayout()
        col.setSpacing(1)
        t1 = QLabel("拖曳任意檔案到此處立即試轉")
        t1.setObjectName("RowTitle")
        t2 = QLabel("自動執行該格式最常用轉換，不覆蓋原檔")
        t2.setObjectName("RowSubtitle")
        col.addWidget(t1)
        col.addWidget(t2)
        lay.addLayout(col, 1)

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
        self.tokens = DARK_TOKENS if is_system_dark_mode() else LIGHT_TOKENS
        self._cat_toggles: Dict[str, AppleToggleSwitch] = {}
        self._nav_buttons: List[SidebarNavButton] = []
        self._active_toast: ProgressToastWindow | None = None
        self._update_worker: UpdateCheckWorker | None = None
        self._lo_worker: LibreOfficeInstallWorker | None = None

        self.setWindowTitle(f"{APP_DISPLAY_NAME}  v{APP_VERSION}")
        self.resize(880, 770)
        self.setMinimumSize(820, 600)
        icon_path = get_app_icon_path()
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        root = QWidget()
        root.setObjectName("RootWidget")
        self.setCentralWidget(root)
        self.setStyleSheet(_build_qss(self.tokens))

        shell = QHBoxLayout(root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)

        shell.addWidget(self._build_sidebar())

        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(0)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_menu_page())
        self.stack.addWidget(self._build_quality_page())
        self.stack.addWidget(self._build_engines_page())
        right_col.addWidget(self.stack, 1)
        right_col.addWidget(self._build_bottom_bar())

        right_wrap = QWidget()
        right_wrap.setLayout(right_col)
        shell.addWidget(right_wrap, 1)

        self._select_page(0)
        self._refresh_status()

        if self.settings.check_updates_on_launch and os.environ.get("QUICKCONVERT_NO_UPDATE_CHECK") != "1":
            QTimer.singleShot(900, lambda: self._start_update_check(manual=False))

    def showEvent(self, event) -> None:
        super().showEvent(event)
        apply_window_dwm_style(int(self.winId()), dark=self.tokens.dark, rounded=True)

    # -----------------------------------------------------------------------
    # Left Sidebar (macOS System Settings)
    # -----------------------------------------------------------------------
    def _build_sidebar(self) -> QWidget:
        sb = QFrame()
        sb.setObjectName("Sidebar")
        sb.setFixedWidth(220)
        lay = QVBoxLayout(sb)
        lay.setContentsMargins(14, 18, 14, 16)
        lay.setSpacing(6)

        # Compact brand header
        brand = QHBoxLayout()
        brand.setContentsMargins(4, 0, 4, 10)
        brand.setSpacing(10)
        app_badge = AppleIconBadge("refresh-cw", self.tokens.accent, size=34, icon_size=18)
        brand.addWidget(app_badge)
        b_col = QVBoxLayout()
        b_col.setSpacing(1)
        b_name = QLabel("快速轉檔")
        b_name.setStyleSheet(f"font-size: 15px; font-weight: 700; color: {self.tokens.label};")
        b_ver = QLabel(f"QuickConvert v{APP_VERSION}")
        b_ver.setObjectName("RowSubtitle")
        b_col.addWidget(b_name)
        b_col.addWidget(b_ver)
        brand.addLayout(b_col, 1)
        lay.addLayout(brand)

        nav_specs = [
            ("右鍵選單", "zap", "#0088FF"),
            ("轉檔品質", "sliders-horizontal", "#AF52DE"),
            ("引擎與更新", "shield-check", "#30D158"),
        ]
        for idx, (label, ic, col_hex) in enumerate(nav_specs):
            btn = SidebarNavButton(label, ic, col_hex, self.tokens)
            btn.clicked.connect(lambda _=False, i=idx: self._select_page(i))
            self._nav_buttons.append(btn)
            lay.addWidget(btn)

        lay.addStretch(1)

        # Bottom compact status pill card
        status_card = QFrame()
        status_card.setStyleSheet(
            f"QFrame {{ background-color: {self.tokens.bg_cell}; "
            f"border: 1px solid {self.tokens.border_hairline}; border-radius: 10px; }}"
        )
        sc_lay = QVBoxLayout(status_card)
        sc_lay.setContentsMargins(12, 10, 12, 10)
        sc_lay.setSpacing(4)

        top_row = QHBoxLayout()
        top_row.setSpacing(7)
        self.status_dot = QLabel()
        self.status_dot.setFixedSize(8, 8)
        self.status_dot.setStyleSheet(f"background-color: {self.tokens.green}; border-radius: 4px; border: none;")
        top_row.addWidget(self.status_dot)
        self.badge_lbl = QLabel("右鍵選單已啟用")
        self.badge_lbl.setStyleSheet(f"font-size: 12.5px; font-weight: 600; color: {self.tokens.label}; border: none;")
        top_row.addWidget(self.badge_lbl, 1)
        sc_lay.addLayout(top_row)

        self.status_lbl = QLabel("正在偵測系統狀態...")
        self.status_lbl.setObjectName("RowSubtitle")
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setStyleSheet(f"font-size: 11.5px; color: {self.tokens.label_secondary}; border: none;")
        sc_lay.addWidget(self.status_lbl)

        lay.addWidget(status_card)
        return sb

    def _select_page(self, idx: int) -> None:
        self.stack.setCurrentIndex(idx)
        for i, btn in enumerate(self._nav_buttons):
            btn.set_selected(i == idx)

    def _wrap_scroll_page(self, title: str, subtitle: str) -> tuple[QWidget, QVBoxLayout]:
        outer = QWidget()
        outer_lay = QVBoxLayout(outer)
        outer_lay.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(14)

        hdr = QVBoxLayout()
        hdr.setSpacing(3)
        t_lbl = QLabel(title)
        t_lbl.setObjectName("PageTitle")
        s_lbl = QLabel(subtitle)
        s_lbl.setObjectName("PageSubtitle")
        hdr.addWidget(t_lbl)
        hdr.addWidget(s_lbl)
        lay.addLayout(hdr)

        scroll.setWidget(inner)
        outer_lay.addWidget(scroll)
        return outer, lay

    # -----------------------------------------------------------------------
    # Page 1: Context Menu & File Categories
    # -----------------------------------------------------------------------
    def _build_menu_page(self) -> QWidget:
        page, lay = self._wrap_scroll_page(
            "右鍵選單",
            "管理檔案總管右鍵樣式與各類檔案的快速轉換項目",
        )

        # 1. Quick drag-and-drop test zone at top
        lay.addWidget(DropTestZone(self.tokens, self._handle_dropped_files))

        # 2. Segmented control card (方案 1 on left, 方案 2 on right)
        mode_hdr = QLabel("選單呈現模式")
        mode_hdr.setObjectName("GroupHeader")
        lay.addWidget(mode_hdr)

        mode_card = AppleGroupedCard(self.tokens)
        mode_row = QWidget()
        mr_lay = QVBoxLayout(mode_row)
        mr_lay.setContentsMargins(16, 13, 16, 13)
        mr_lay.setSpacing(10)

        init_idx = 0 if self.settings.menu_style == "scheme1" else 1
        self.mode_segment = AppleSegmentedControl(
            ["方案 1：單一「快速轉檔 >」精簡展開", "方案 2：最常用直接單擊 ＋ 快速轉檔 >"],
            self.tokens,
            selected_index=init_idx,
        )
        mr_lay.addWidget(self.mode_segment)

        mode_note = QLabel("Windows 11 新版右鍵依系統規範統一以「快速轉檔 >」呈現，並將最常用轉換置於第一格。")
        mode_note.setObjectName("RowSubtitle")
        mode_note.setWordWrap(True)
        mr_lay.addWidget(mode_note)
        mode_card.add_row(mode_row)
        lay.addWidget(mode_card)

        # 3. Categories inset grouped list (individual feature toggles)
        cat_bar = QHBoxLayout()
        cat_bar.setContentsMargins(0, 4, 0, 0)
        cat_hdr = QLabel("支援檔案類型（依副檔名自動顯示對應選項）")
        cat_hdr.setObjectName("GroupHeader")
        cat_bar.addWidget(cat_hdr, 1)

        btn_all = QPushButton("全部開啟")
        btn_all.setObjectName("LinkBtn")
        btn_all.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_all.clicked.connect(lambda: self._set_all_categories(True))
        btn_none = QPushButton("全部關閉")
        btn_none.setObjectName("LinkBtn")
        btn_none.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_none.clicked.connect(lambda: self._set_all_categories(False))
        cat_bar.addWidget(btn_all)
        cat_bar.addWidget(btn_none)
        lay.addLayout(cat_bar)

        cat_card = AppleGroupedCard(self.tokens)
        enabled_set = set(self.settings.enabled_categories)
        for cat in CATEGORIES:
            row = QWidget()
            r_lay = QHBoxLayout(row)
            r_lay.setContentsMargins(14, 10, 16, 10)
            r_lay.setSpacing(12)

            badge_color = CATEGORY_BADGE_COLORS.get(cat.id, self.tokens.accent)
            r_lay.addWidget(AppleIconBadge(cat.icon_name, badge_color, size=28, icon_size=15))

            txt_col = QVBoxLayout()
            txt_col.setSpacing(1)
            t1 = QLabel(cat.name)
            t1.setObjectName("RowTitle")
            t2 = QLabel(cat.description)
            t2.setObjectName("RowSubtitle")
            t2.setWordWrap(True)
            txt_col.addWidget(t1)
            txt_col.addWidget(t2)
            r_lay.addLayout(txt_col, 1)

            toggle = AppleToggleSwitch(self.tokens, checked=(cat.id in enabled_set))
            self._cat_toggles[cat.id] = toggle
            r_lay.addWidget(toggle)

            cat_card.add_row(row, indent_divider=54)

        lay.addWidget(cat_card)
        lay.addStretch(1)
        return page

    # -----------------------------------------------------------------------
    # Page 2: Quality & Notifications
    # -----------------------------------------------------------------------
    def _build_quality_page(self) -> QWidget:
        page, lay = self._wrap_scroll_page(
            "轉檔品質",
            "調整圖片壓縮率、音訊位元率、PDF 轉圖清晰度與進度卡片行為",
        )

        img_hdr = QLabel("圖片與文件輸出")
        img_hdr.setObjectName("GroupHeader")
        lay.addWidget(img_hdr)

        q_card = AppleGroupedCard(self.tokens)

        # JPG slider row
        jpg_row = QWidget()
        jl = QHBoxLayout(jpg_row)
        jl.setContentsMargins(16, 12, 16, 12)
        jl.setSpacing(14)
        j_lbl = QLabel("JPG 輸出畫質")
        j_lbl.setObjectName("RowTitle")
        j_lbl.setFixedWidth(130)
        self.jpg_slider = QSlider(Qt.Orientation.Horizontal)
        self.jpg_slider.setRange(70, 100)
        self.jpg_slider.setValue(self.settings.jpg_quality)
        self.jpg_val_lbl = QLabel(f"{self.settings.jpg_quality}%")
        self.jpg_val_lbl.setObjectName("RowSubtitle")
        self.jpg_val_lbl.setFixedWidth(38)
        self.jpg_val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.jpg_slider.valueChanged.connect(lambda v: self.jpg_val_lbl.setText(f"{v}%"))
        jl.addWidget(j_lbl)
        jl.addWidget(self.jpg_slider, 1)
        jl.addWidget(self.jpg_val_lbl)
        q_card.add_row(jpg_row)

        # WebP slider row
        webp_row = QWidget()
        wl = QHBoxLayout(webp_row)
        wl.setContentsMargins(16, 12, 16, 12)
        wl.setSpacing(14)
        w_lbl = QLabel("WebP 輸出畫質")
        w_lbl.setObjectName("RowTitle")
        w_lbl.setFixedWidth(130)
        self.webp_slider = QSlider(Qt.Orientation.Horizontal)
        self.webp_slider.setRange(60, 100)
        self.webp_slider.setValue(self.settings.webp_quality)
        self.webp_val_lbl = QLabel(f"{self.settings.webp_quality}%")
        self.webp_val_lbl.setObjectName("RowSubtitle")
        self.webp_val_lbl.setFixedWidth(38)
        self.webp_val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.webp_slider.valueChanged.connect(lambda v: self.webp_val_lbl.setText(f"{v}%"))
        wl.addWidget(w_lbl)
        wl.addWidget(self.webp_slider, 1)
        wl.addWidget(self.webp_val_lbl)
        q_card.add_row(webp_row)

        # PDF DPI row
        dpi_row = QWidget()
        dl = QHBoxLayout(dpi_row)
        dl.setContentsMargins(16, 11, 16, 11)
        dl.setSpacing(14)
        d_col = QVBoxLayout()
        d_col.setSpacing(1)
        d_t = QLabel("PDF / 簡報轉圖解析度")
        d_t.setObjectName("RowTitle")
        d_s = QLabel("數值越高文字越銳利，檔案體積亦會略增")
        d_s.setObjectName("RowSubtitle")
        d_col.addWidget(d_t)
        d_col.addWidget(d_s)
        self.dpi_combo = QComboBox()
        self.dpi_combo.setFixedWidth(185)
        self.dpi_combo.addItems(["150 DPI（標準）", "200 DPI（高清推薦）", "300 DPI（印刷級）"])
        self.dpi_combo.setCurrentIndex({150: 0, 200: 1, 300: 2}.get(self.settings.pdf_dpi, 1))
        dl.addLayout(d_col, 1)
        dl.addWidget(self.dpi_combo)
        q_card.add_row(dpi_row)

        lay.addWidget(q_card)

        # Audio & Notification card
        aud_hdr = QLabel("影音與通知")
        aud_hdr.setObjectName("GroupHeader")
        lay.addWidget(aud_hdr)

        a_card = AppleGroupedCard(self.tokens)

        mp3_row = QWidget()
        ml = QHBoxLayout(mp3_row)
        ml.setContentsMargins(16, 11, 16, 11)
        ml.setSpacing(14)
        m_col = QVBoxLayout()
        m_col.setSpacing(1)
        m_t = QLabel("MP3 預設位元率")
        m_t.setObjectName("RowTitle")
        m_s = QLabel("套用於影片轉 MP3 與其他音訊轉 MP3")
        m_s.setObjectName("RowSubtitle")
        m_col.addWidget(m_t)
        m_col.addWidget(m_s)
        self.mp3_combo = QComboBox()
        self.mp3_combo.setFixedWidth(185)
        self.mp3_combo.addItems(["192k", "256k", "320k"])
        idx = self.mp3_combo.findText(self.settings.mp3_bitrate)
        self.mp3_combo.setCurrentIndex(idx if idx >= 0 else 2)
        ml.addLayout(m_col, 1)
        ml.addWidget(self.mp3_combo)
        a_card.add_row(mp3_row)

        toast_row = QWidget()
        tl = QHBoxLayout(toast_row)
        tl.setContentsMargins(16, 11, 16, 11)
        tl.setSpacing(14)
        t_col = QVBoxLayout()
        t_col.setSpacing(1)
        tt = QLabel("完成後自動收合進度卡片")
        tt.setObjectName("RowTitle")
        ts = QLabel("滑鼠移入卡片上方時會自動暫停倒數")
        ts.setObjectName("RowSubtitle")
        t_col.addWidget(tt)
        t_col.addWidget(ts)
        self.auto_close_toggle = AppleToggleSwitch(self.tokens, checked=self.settings.auto_close_toast)
        tl.addLayout(t_col, 1)
        tl.addWidget(self.auto_close_toggle)
        a_card.add_row(toast_row)

        lay.addWidget(a_card)
        lay.addStretch(1)
        return page

    # -----------------------------------------------------------------------
    # Page 3: Engines & GitHub Releases Updates
    # -----------------------------------------------------------------------
    def _build_engines_page(self) -> QWidget:
        page, lay = self._wrap_scroll_page(
            "引擎與更新",
            "三層離線轉檔引擎自動偵測狀態，以及 GitHub Releases 版本更新設定",
        )

        e_hdr = QLabel("本機轉檔引擎（免裝 Office / FFmpeg 亦可運作）")
        e_hdr.setObjectName("GroupHeader")
        lay.addWidget(e_hdr)

        e_card = AppleGroupedCard(self.tokens)

        ffmpeg_ok = find_ffmpeg() is not None
        office_ok = any(
            is_com_progid_installed(p)
            for p in ("Word.Application", "KWPS.Application", "Excel.Application", "PowerPoint.Application")
        )
        edge_ok = find_edge() is not None

        engines = [
            ("影音轉檔引擎（內建 FFmpeg）", "已內建就緒" if ffmpeg_ok else "未找到元件", ffmpeg_ok),
            ("原生 Office / WPS COM", "已偵測（優先使用 100% 原版排版）" if office_ok else "未安裝（自動改用內建保底引擎）", office_ok),
            ("內建免安裝 PDF 引擎（Edge）", "系統內建就緒（無 Office 裸機保底）" if edge_ok else "未偵測到 Edge", edge_ok),
        ]

        for name, detail, ok in engines:
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(16, 11, 16, 11)
            rl.setSpacing(12)

            dot = QLabel()
            dot.setFixedSize(9, 9)
            dot_col = self.tokens.green if ok else "#8E8E93"
            dot.setStyleSheet(f"background-color: {dot_col}; border-radius: 4px;")
            rl.addWidget(dot)

            col = QVBoxLayout()
            col.setSpacing(1)
            n_lbl = QLabel(name)
            n_lbl.setObjectName("RowTitle")
            d_lbl = QLabel(detail)
            d_lbl.setObjectName("RowSubtitle")
            d_lbl.setWordWrap(True)
            col.addWidget(n_lbl)
            col.addWidget(d_lbl)
            rl.addLayout(col, 1)
            e_card.add_row(row, indent_divider=37)

        # Dynamic LibreOffice Portable row
        lo_status_row = QWidget()
        ls_lay = QHBoxLayout(lo_status_row)
        ls_lay.setContentsMargins(16, 11, 16, 11)
        ls_lay.setSpacing(12)
        self.lo_dot = QLabel()
        self.lo_dot.setFixedSize(9, 9)
        ls_lay.addWidget(self.lo_dot)

        lo_txt_col = QVBoxLayout()
        lo_txt_col.setSpacing(1)
        lo_name = QLabel("LibreOffice 選配高還原引擎（免安裝版）")
        lo_name.setObjectName("RowTitle")
        self.lo_detail_lbl = QLabel("")
        self.lo_detail_lbl.setObjectName("RowSubtitle")
        self.lo_detail_lbl.setWordWrap(True)
        lo_txt_col.addWidget(lo_name)
        lo_txt_col.addWidget(self.lo_detail_lbl)
        ls_lay.addLayout(lo_txt_col, 1)

        self.lo_install_btn = QPushButton("一鍵安裝 (359 MB)")
        self.lo_install_btn.setObjectName("SecondaryBtn")
        self.lo_install_btn.setIcon(load_svg_icon("download", self.tokens.accent_text, 14))
        self.lo_install_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lo_install_btn.clicked.connect(self._on_install_libreoffice)
        ls_lay.addWidget(self.lo_install_btn)

        self.lo_uninstall_btn = QPushButton("卸載")
        self.lo_uninstall_btn.setObjectName("DestructiveGhostBtn")
        self.lo_uninstall_btn.setIcon(load_svg_icon("trash-2", self.tokens.red_text, 14))
        self.lo_uninstall_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lo_uninstall_btn.clicked.connect(self._on_uninstall_libreoffice)
        ls_lay.addWidget(self.lo_uninstall_btn)
        e_card.add_row(lo_status_row, indent_divider=37)

        # Inline download progress container (hidden when idle)
        self.lo_progress_wrap = QWidget()
        lp_lay = QVBoxLayout(self.lo_progress_wrap)
        lp_lay.setContentsMargins(37, 6, 16, 12)
        lp_lay.setSpacing(6)
        lp_top = QHBoxLayout()
        lp_top.setSpacing(8)
        self.lo_progress_lbl = QLabel("")
        self.lo_progress_lbl.setObjectName("RowSubtitle")
        self.lo_cancel_btn = QPushButton("取消")
        self.lo_cancel_btn.setObjectName("SecondaryBtn")
        self.lo_cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lo_cancel_btn.clicked.connect(self._on_cancel_libreoffice)
        lp_top.addWidget(self.lo_progress_lbl, 1)
        lp_top.addWidget(self.lo_cancel_btn)
        lp_lay.addLayout(lp_top)
        self.lo_progress_bar = QProgressBar()
        self.lo_progress_bar.setObjectName("InlineProgress")
        self.lo_progress_bar.setFixedHeight(6)
        self.lo_progress_bar.setTextVisible(False)
        lp_lay.addWidget(self.lo_progress_bar)
        self.lo_progress_wrap.hide()
        e_card.add_row(self.lo_progress_wrap, indent_divider=37)

        # Custom LibreOffice path row
        lo_row = QWidget()
        lo_lay = QHBoxLayout(lo_row)
        lo_lay.setContentsMargins(16, 11, 16, 11)
        lo_lay.setSpacing(8)
        self.lo_edit = QLineEdit(self.settings.libreoffice_path)
        self.lo_edit.setPlaceholderText("（選填）手動指定現有 soffice.exe 路徑，留空則自動偵測")
        lo_browse = QPushButton("瀏覽")
        lo_browse.setObjectName("SecondaryBtn")
        lo_browse.setCursor(Qt.CursorShape.PointingHandCursor)
        lo_browse.clicked.connect(self._browse_libreoffice)
        lo_lay.addWidget(self.lo_edit, 1)
        lo_lay.addWidget(lo_browse)
        e_card.add_row(lo_row, indent_divider=16)

        self._refresh_libreoffice_status()
        lay.addWidget(e_card)

        # Software Update card
        u_hdr = QLabel("軟體更新")
        u_hdr.setObjectName("GroupHeader")
        lay.addWidget(u_hdr)

        u_card = AppleGroupedCard(self.tokens)

        u_row1 = QWidget()
        ul1 = QHBoxLayout(u_row1)
        ul1.setContentsMargins(16, 11, 16, 11)
        ul1.setSpacing(12)
        u_col = QVBoxLayout()
        u_col.setSpacing(1)
        ut = QLabel("每次開啟時自動檢查更新")
        ut.setObjectName("RowTitle")
        us = QLabel("透過 GitHub Releases 檢查最新版本，絕不強制升級")
        us.setObjectName("RowSubtitle")
        u_col.addWidget(ut)
        u_col.addWidget(us)
        self.auto_update_toggle = AppleToggleSwitch(self.tokens, checked=self.settings.check_updates_on_launch)
        self.auto_update_toggle.toggled.connect(self._on_auto_update_toggled)
        ul1.addLayout(u_col, 1)
        ul1.addWidget(self.auto_update_toggle)
        u_card.add_row(u_row1)

        u_row2 = QWidget()
        ul2 = QHBoxLayout(u_row2)
        ul2.setContentsMargins(16, 11, 16, 11)
        ul2.setSpacing(12)
        v_col = QVBoxLayout()
        v_col.setSpacing(1)
        vt = QLabel(f"目前安裝版本：v{APP_VERSION}")
        vt.setObjectName("RowTitle")
        vs = QLabel("檢查 GitHub Releases 是否有新版安裝檔")
        vs.setObjectName("RowSubtitle")
        v_col.addWidget(vt)
        v_col.addWidget(vs)
        self.check_update_btn = QPushButton("手動檢查更新")
        self.check_update_btn.setObjectName("SecondaryBtn")
        self.check_update_btn.setIcon(load_svg_icon("refresh-cw", self.tokens.accent_text, 14))
        self.check_update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.check_update_btn.clicked.connect(lambda: self._start_update_check(manual=True))
        ul2.addLayout(v_col, 1)
        ul2.addWidget(self.check_update_btn)
        u_card.add_row(u_row2)

        lay.addWidget(u_card)
        lay.addStretch(1)
        return page

    # -----------------------------------------------------------------------
    # Bottom Action Bar (1 prominent accent button + subtle destructive ghost)
    # -----------------------------------------------------------------------
    def _build_bottom_bar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("BottomBar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(20, 12, 20, 12)
        lay.setSpacing(10)

        self.remove_btn = QPushButton("移除所有右鍵選單")
        self.remove_btn.setObjectName("DestructiveGhostBtn")
        self.remove_btn.setIcon(load_svg_icon("trash-2", self.tokens.red_text, 15))
        self.remove_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_btn.clicked.connect(self._on_unregister)
        lay.addWidget(self.remove_btn)

        lay.addStretch(1)

        self.apply_btn = QPushButton("儲存並套用右鍵選單")
        self.apply_btn.setObjectName("ProminentBtn")
        self.apply_btn.setIcon(load_svg_icon("shield-check", "#FFFFFF", 15))
        self.apply_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.apply_btn.clicked.connect(self._on_apply)
        lay.addWidget(self.apply_btn)
        return bar

    # -----------------------------------------------------------------------
    # Actions & State
    # -----------------------------------------------------------------------
    def _set_all_categories(self, checked: bool) -> None:
        for toggle in self._cat_toggles.values():
            toggle.setChecked(checked)

    def _browse_libreoffice(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "選擇 LibreOffice (soffice.exe)", "", "Executable (soffice.exe);;All Files (*.*)"
        )
        if path:
            self.lo_edit.setText(path)
            self._refresh_libreoffice_status()

    def _refresh_libreoffice_status(self) -> None:
        managed = find_managed_soffice()
        custom_or_sys = find_libreoffice(self.lo_edit.text().strip() if hasattr(self, "lo_edit") else self.settings.libreoffice_path)
        busy = self._lo_worker is not None and self._lo_worker.isRunning()

        if managed:
            mb = get_managed_libreoffice_size_mb()
            self.lo_dot.setStyleSheet(f"background-color: {self.tokens.green}; border-radius: 4px;")
            self.lo_detail_lbl.setText(f"已安裝免安裝版（約 {mb:.0f} MB，解除安裝本軟體時會自動一併移除）")
            self.lo_install_btn.setText("重新安裝")
            self.lo_install_btn.setEnabled(not busy)
            self.lo_uninstall_btn.setEnabled(not busy)
        elif custom_or_sys:
            self.lo_dot.setStyleSheet(f"background-color: {self.tokens.green}; border-radius: 4px;")
            self.lo_detail_lbl.setText(f"已偵測到本機版：{custom_or_sys}")
            self.lo_install_btn.setText("安裝免安裝版 (359 MB)")
            self.lo_install_btn.setEnabled(not busy)
            self.lo_uninstall_btn.setEnabled(False)
        else:
            self.lo_dot.setStyleSheet("background-color: #8E8E93; border-radius: 4px;")
            self.lo_detail_lbl.setText("未安裝（下載約 359 MB、解壓後約 1.5 GB，支援舊版 .doc / .xls / .ppt）")
            self.lo_install_btn.setText("一鍵安裝 (359 MB)")
            self.lo_install_btn.setEnabled(not busy)
            self.lo_uninstall_btn.setEnabled(False)

    def _on_install_libreoffice(self) -> None:
        if self._lo_worker is not None and self._lo_worker.isRunning():
            return
        reply = QMessageBox.question(
            self,
            APP_DISPLAY_NAME,
            "將從 LibreOffice 官方伺服器自動下載 64 位元免安裝引擎（下載約 359 MB，解壓後佔用約 1.5 GB）並安裝至本機使用者目錄：\n"
            "%LOCALAPPDATA%\\QuickConvert\\LibreOffice\n\n"
            "• 全程免開瀏覽器、強制背景靜默解壓、不影響系統登錄檔\n"
            "• 日後可在設定頁單獨卸載，解除安裝 QuickConvert 時也會自動一併刪除\n\n"
            "確定要開始下載安裝嗎？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Yes,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self.lo_progress_wrap.show()
        self.lo_progress_bar.setRange(0, 100)
        self.lo_progress_bar.setValue(0)
        self.lo_progress_lbl.setText("準備下載...")
        self.lo_cancel_btn.setEnabled(True)

        worker = LibreOfficeInstallWorker(parent=self)
        worker.progress_changed.connect(self._on_lo_progress)
        worker.finished_ok.connect(self._on_lo_finished)
        worker.failed.connect(self._on_lo_failed)
        self._lo_worker = worker
        self._refresh_libreoffice_status()
        worker.start()

    def _on_cancel_libreoffice(self) -> None:
        if self._lo_worker is not None and self._lo_worker.isRunning():
            self._lo_worker.cancel()
            self.lo_cancel_btn.setEnabled(False)
            self.lo_progress_lbl.setText("正在取消下載...")

    def _on_lo_progress(self, pct: int, msg: str) -> None:
        self.lo_progress_lbl.setText(msg)
        if pct < 0:
            self.lo_progress_bar.setRange(0, 0)  # Indeterminate extraction spinner
            self.lo_cancel_btn.setEnabled(False)
        else:
            self.lo_progress_bar.setRange(0, 100)
            self.lo_progress_bar.setValue(pct)

    def _on_lo_finished(self, soffice_path: str, disk_mb: float) -> None:
        self.lo_progress_wrap.hide()
        self._lo_worker = None
        self._refresh_libreoffice_status()
        QMessageBox.information(
            self,
            APP_DISPLAY_NAME,
            f"LibreOffice 免安裝版已安裝就緒（佔用約 {disk_mb:.0f} MB）！\n\n"
            f"程式將自動調用：\n{soffice_path}",
        )

    def _on_lo_failed(self, err_msg: str) -> None:
        self.lo_progress_wrap.hide()
        self._lo_worker = None
        self._refresh_libreoffice_status()
        if "已取消" not in err_msg:
            QMessageBox.warning(self, APP_DISPLAY_NAME, err_msg)

    def _on_uninstall_libreoffice(self) -> None:
        mb = get_managed_libreoffice_size_mb()
        reply = QMessageBox.question(
            self,
            APP_DISPLAY_NAME,
            f"確定要卸載免安裝版 LibreOffice 嗎？\n將刪除 %LOCALAPPDATA%\\QuickConvert\\LibreOffice 並釋放約 {mb:.0f} MB 磁碟空間。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        ok, _freed, msg = remove_managed_libreoffice()
        self._refresh_libreoffice_status()
        if ok:
            QMessageBox.information(self, APP_DISPLAY_NAME, msg)
        else:
            QMessageBox.warning(self, APP_DISPLAY_NAME, msg)

    def _collect_settings(self) -> AppSettings:
        dpi_values = [150, 200, 300]
        return AppSettings(
            enabled_categories=[cid for cid, tg in self._cat_toggles.items() if tg.isChecked()],
            menu_style="scheme1" if self.mode_segment.current_index() == 0 else "scheme2",
            jpg_quality=self.jpg_slider.value(),
            webp_quality=self.webp_slider.value(),
            mp3_bitrate=self.mp3_combo.currentText(),
            pdf_dpi=dpi_values[max(0, self.dpi_combo.currentIndex())],
            auto_close_toast=self.auto_close_toggle.isChecked(),
            libreoffice_path=self.lo_edit.text().strip(),
            check_updates_on_launch=self.auto_update_toggle.isChecked(),
            skipped_update_version=self.settings.skipped_update_version,
        )

    def _refresh_status(self) -> None:
        win_label = "Windows 11" if is_windows_11() else "Windows 10"
        classic_on = is_classic_menu_registered()
        modern_on = is_win11_modern_registered()
        forced_classic = is_classic_context_menu_forced()

        if is_windows_11():
            mode_txt = "傳統右鍵模式" if forced_classic else "新版右鍵模式"
            self.status_lbl.setText(
                f"{win_label}（{mode_txt}）\n傳統：{'已啟用' if classic_on else '未註冊'} · 新版：{'已啟用' if modern_on else '未註冊'}"
            )
        else:
            self.status_lbl.setText(f"{win_label}\n右鍵選單：{'已啟用' if classic_on else '未註冊'}")

        if classic_on or modern_on:
            self.badge_lbl.setText("右鍵選單已啟用")
            self.status_dot.setStyleSheet(f"background-color: {self.tokens.green}; border-radius: 4px; border: none;")
        else:
            self.badge_lbl.setText("尚未註冊右鍵")
            self.status_dot.setStyleSheet("background-color: #FF9F0A; border-radius: 4px; border: none;")

    def _on_apply(self) -> None:
        self.settings = self._collect_settings()
        self.settings.save()
        ext_count, modern_ok, modern_msg = register_all(self.settings)
        self._refresh_status()
        msg = f"已套用設定並註冊 {ext_count} 種檔案副檔名的右鍵選單。\n{modern_msg}"
        if modern_ok:
            QMessageBox.information(self, APP_DISPLAY_NAME, msg)
        else:
            QMessageBox.warning(
                self,
                APP_DISPLAY_NAME,
                msg + "\n\n提示：傳統右鍵選單已立即生效；若需啟用 Win11 新版第一層右鍵，請使用安裝程式重新安裝以匯入憑證。",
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
            self.auto_update_toggle.setChecked(False)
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
        reply = QMessageBox.question(
            self,
            APP_DISPLAY_NAME,
            "確定要移除檔案總管中的所有 QuickConvert 右鍵選單嗎？\n（可隨時再點擊「儲存並套用右鍵選單」恢復）",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        unregister_all()
        self._refresh_status()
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
