# 快速轉檔 QuickConvert

Windows 10 / Windows 11 原生檔案總管右鍵快速轉檔工具——對檔案按右鍵即可一鍵完成 Word / PDF / Excel / PowerPoint / 圖片 / 影片 / 音訊格式轉換。**支援傳統右鍵與 Win11 最新版第一層右鍵選單，免裝 Office、免裝 FFmpeg、免裝 Python，小白雙擊安裝即可使用。**

[![Latest Release](https://img.shields.io/github/v/release/zihuanfeng520/QuickConvert-Win?label=Release&color=2563EB)](https://github.com/zihuanfeng520/QuickConvert-Win/releases/latest)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%7C%2011%20(x64)-0EA5E9)](#立即下載與安裝)
[![License](https://img.shields.io/badge/License-MIT-22C55E)](./LICENSE)

---

## 立即下載與安裝

前往 **[GitHub Releases 最新版本頁面](https://github.com/zihuanfeng520/QuickConvert-Win/releases/latest)** 下載安裝精靈：

| 版本 | 適用系統 | 安裝檔下載 | 說明 |
| :--- | :--- | :--- | :--- |
| **v1.2.2** | Windows 10 / 11 (64-bit) | [QuickConvert_Setup_v1.2.2.exe](https://github.com/zihuanfeng520/QuickConvert-Win/releases/download/v1.2.2/QuickConvert_Setup_v1.2.2.exe) | 傳統精靈安裝檔（Apple HIG 雙欄介面、App 內一鍵無介面解壓 64 位元 LibreOffice 免安裝引擎、內建 FFmpeg 與所有離線引擎） |

![QuickConvert 主介面預覽](./docs/media/hero.png)

---

## 核心特色

- **雙軌原生右鍵整合（Win10 / Win11 新舊右鍵全支援）**
  - **Windows 10 & Windows 11 傳統右鍵**：支援「**方案 2（預設）**」第一層顯示最常用一鍵轉換（如 `.mp4` 顯示「轉成 MP3」、`.docx` 顯示「轉成 PDF」）＋ 正下方「**快速轉檔 `>`**」滑鼠停頓展開其餘格式；亦可於設定介面隨時切換為「**方案 1**」單一展開項。
  - **Windows 11 最新版右鍵（第一層直接顯示）**：內建原生 C++ x64 靜態連結 COM Shell Extension（`IExplorerCommand` DLL）與 Sparse MSIX 套件，不藏在「顯示其他選項」，且自動偵測傳統右鍵模式以避免重複選單。
- **零外部環境依賴（無 Office / 無 FFmpeg 裸機也能跑）**
  - 內建靜態版 `FFmpeg`、`Pillow`、`pillow-heif`、`PyMuPDF`、`pdf2docx`。
  - **Office 轉 PDF 三層智慧降級引擎**：優先呼叫本機 Microsoft Office / WPS COM（100% 原版排版）→ 次之自動呼叫 LibreOffice（可在「引擎與更新」頁面**一鍵背景靜默下載免安裝版**至 `%LOCALAPPDATA%\QuickConvert\LibreOffice`，無需開瀏覽器；支援隨時單獨卸載，解除安裝主程式時亦自動一併刪除）→ 全無安裝的裸機自動改用內建純程式解析器搭配系統內建 Microsoft Edge 無頭渲染產出 PDF。
- **多選批次佇列 ＋ 右下角無黑窗進度小卡**
  - 同時框選多個檔案執行右鍵轉換時，透過 Windows Named Pipe 自動彙整進同一個右下角浮動進度卡片依序處理，不閃黑窗、不卡頓，絕不覆蓋原檔（同名自動遞增 `_1`、`_2`）。
- **Apple HIG 系統設定級介面（自動跟隨深／淺色模式）**
  - 採用 macOS System Settings 風格雙欄側邊導覽、內縮分組列表（1px 細線分隔）、滑順動畫膠囊開關與分段控制項、Windows 11 原生 DWM 深色標題列，全程採用開源 Lucide SVG 向量圖示（零 Emoji）。
- **乾淨移除 & 非侵入式更新提醒**
  - 透過 Windows「新增或移除程式」即可一次清除登錄檔、Win11 套件與憑證。
  - 內建 GitHub Releases 檢查更新功能，支援開關自動檢查、手動檢查、略過指定版本。

---

## 支援轉換清單

> 右鍵選單會**依檔案副檔名動態顯示**對應格式，並自動排除與來源相同的副檔名。

| 類別 | 支援來源副檔名 | 第一層預設快捷 | 「快速轉檔 `>`」滑鼠停頓展開格式 |
| :--- | :--- | :--- | :--- |
| **Word 文件** | `.docx`, `.doc`, `.rtf` | `轉成 PDF` | `純文字 (.txt)`、`網頁 (.html)` |
| **PDF 文件** | `.pdf` | `轉成 Word (.docx)` | `PNG 圖片 (每頁)`、`JPG 圖片 (每頁)`、`純文字 (.txt)` |
| **Excel 試算表** | `.xlsx`, `.xls`, `.csv` | `轉成 PDF`（CSV 為 `轉成 XLSX`） | `CSV (UTF-8 不亂碼)`、`Excel (.xlsx)`、`PDF` |
| **PowerPoint 簡報** | `.pptx`, `.ppt` | `轉成 PDF` | `PNG 圖片 (每頁)` |
| **圖片檔案** | `.jpg`, `.jpeg`, `.png`, `.webp`, `.heic`, `.bmp`, `.tiff`, `.gif`, `.ico` | `轉成 PNG`（PNG 為 `轉成 JPG`） | `PNG`、`JPG (高品質)`、`WebP`、`ICO (圖示)`、`BMP`、`轉存為 PDF` |
| **影片檔案** | `.mp4`, `.mkv`, `.mov`, `.avi`, `.webm`, `.flv`, `.ts`, `.wmv` | `轉成 MP3` | `WAV (無損)`、`FLAC`、`M4A (AAC)`、`OGG`、`MP4 (H.264)`、`壓縮體積 (小檔 MP4)`、`MKV`、`WebM`、`GIF 動圖` |
| **音訊檔案** | `.mp3`, `.wav`, `.flac`, `.m4a`, `.aac`, `.ogg`, `.opus`, `.wma` | `轉成 MP3`（MP3 為 `轉成 WAV`） | `MP3 (320k)`、`WAV (無損)`、`FLAC`、`M4A (AAC)`、`OGG`、`OPUS` |

---

## 畫面預覽

| 轉檔品質與通知設定 | 三層離線引擎狀態與自動更新 |
| :---: | :---: |
| ![轉檔品質設定](./docs/media/feature-quality.png) | ![三層引擎與軟體更新](./docs/media/feature-engines.png) |

### 右下角背景批次進度浮動卡片

![右下角轉檔進度卡片](./docs/media/feature-toast.png)

---

## 從原始碼建置（開發者）

### 環境需求
- Windows 10 / 11 (x64)
- Python 3.11+
- Visual Studio Build Tools（MSVC x64）與 Windows 10/11 SDK（含 `makeappx.exe`、`signtool.exe`）
- Inno Setup 6（用於編譯 `Setup.exe`）

### 開發執行
```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python run_app.py
```

### 完整打包發行版（含原生 Win11 DLL + Sparse MSIX + Inno Setup）
```powershell
powershell -ExecutionPolicy Bypass -File .\build_release.ps1
```
編譯完成後安裝檔會輸出至 `Release/QuickConvert_Setup_v1.2.2.exe`。

---

## 授權條款

本專案採用 [MIT License](./LICENSE) 開源釋出。介面圖示採用 [Lucide Icons](https://lucide.dev/)（ISC License），影音轉檔引擎採用 [FFmpeg](https://ffmpeg.org/)。
