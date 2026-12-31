"""Dual context menu registrar:
1. HKCU Classic Cascading Context Menu (Win10 + Win11 Classic + Win11 Show More Options)
2. Win11 Modern Top-Level Context Menu (Sparse MSIX + native IExplorerCommand COM DLL)
"""
from __future__ import annotations

import ctypes
import subprocess
import sys
import winreg
from pathlib import Path
from typing import List, Tuple

from .config import (
    AppSettings,
    get_app_dir,
    get_app_icon_path,
    get_menu_rules_ini_path,
)
from .converters.base import CREATE_NO_WINDOW
from .rules import (
    CATEGORIES,
    ConvertAction,
    export_menu_rules_ini,
    get_actions_for_extension,
)
from .version import MSIX_PACKAGE_NAME, MSIX_PUBLISHER, REG_PREFIX

SHCNE_ASSOCCHANGED = 0x08000000
SHCNF_IDLIST = 0x0000
ECF_SEPARATORBEFORE = 0x20


def is_windows_11() -> bool:
    try:
        return sys.getwindowsversion().build >= 22000
    except Exception:
        return False


def is_classic_context_menu_forced() -> bool:
    """Return True if user enabled Win10 classic menu override on Windows 11."""
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Classes\CLSID\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}\InprocServer32",
        ):
            return True
    except OSError:
        return False


def _notify_shell_change() -> None:
    try:
        ctypes.windll.shell32.SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, None, None)
    except Exception:
        pass


def _delete_reg_tree(root: int, subkey: str) -> None:
    try:
        with winreg.OpenKey(root, subkey, 0, winreg.KEY_ALL_ACCESS) as key:
            while True:
                try:
                    child = winreg.EnumKey(key, 0)
                    _delete_reg_tree(root, f"{subkey}\\{child}")
                except OSError:
                    break
        winreg.DeleteKey(root, subkey)
    except OSError:
        pass


def _resolve_launcher_command() -> tuple[str, str]:
    """Return (executable_or_prefix, icon_path_str) for registry command lines."""
    icon_str = str(get_app_icon_path())
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}"', icon_str

    # Dev mode fallback: run via pythonw.exe without console window
    py = Path(sys.executable).resolve()
    pyw = py.with_name("pythonw.exe")
    launcher = pyw if pyw.exists() else py
    main_script = get_app_dir() / "run_app.py"
    return f'"{launcher}" "{main_script}"', icon_str


def _resolve_exe_path_for_dll() -> str:
    if getattr(sys, "frozen", False):
        return str(Path(sys.executable).resolve())
    return str(get_app_dir() / "QuickConvert.exe")


def _write_sub_verb(
    parent_shell_key: str,
    verb_key_name: str,
    label: str,
    cmd_prefix: str,
    target_id: str,
    icon_str: str,
    separator_before: bool = False,
) -> None:
    verb_path = f"{parent_shell_key}\\{verb_key_name}"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, verb_path) as k:
        winreg.SetValueEx(k, "MUIVerb", 0, winreg.REG_SZ, label)
        if icon_str and Path(icon_str).exists():
            winreg.SetValueEx(k, "Icon", 0, winreg.REG_SZ, icon_str)
        if separator_before:
            winreg.SetValueEx(k, "CommandFlags", 0, winreg.REG_DWORD, ECF_SEPARATORBEFORE)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, f"{verb_path}\\command") as ck:
        winreg.SetValueEx(ck, "", 0, winreg.REG_SZ, f'{cmd_prefix} --convert --target {target_id} "%1"')


def unregister_classic_menu() -> None:
    """Cleanly remove all QuickConvert_* HKCU context menu entries."""
    for cat in CATEGORIES:
        for ext in cat.extensions:
            shell_base = f"Software\\Classes\\SystemFileAssociations\\{ext}\\shell"
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, shell_base, 0, winreg.KEY_READ) as k:
                    subkeys: List[str] = []
                    idx = 0
                    while True:
                        try:
                            name = winreg.EnumKey(k, idx)
                            if name.startswith(f"{REG_PREFIX}_"):
                                subkeys.append(name)
                            idx += 1
                        except OSError:
                            break
                for name in subkeys:
                    _delete_reg_tree(winreg.HKEY_CURRENT_USER, f"{shell_base}\\{name}")
            except OSError:
                continue
    _notify_shell_change()


def register_classic_menu(settings: AppSettings) -> int:
    """Register HKCU classic context menu for all enabled categories. Returns extension count."""
    unregister_classic_menu()
    cmd_prefix, icon_str = _resolve_launcher_command()
    enabled = set(settings.enabled_categories)
    count = 0

    for cat in CATEGORIES:
        if cat.id not in enabled:
            continue
        for ext in cat.extensions:
            primary, submenu = get_actions_for_extension(ext)
            if not primary:
                continue
            shell_base = f"Software\\Classes\\SystemFileAssociations\\{ext}\\shell"

            if settings.menu_style == "scheme1":
                # Single hover submenu containing primary at top + separator + rest
                menu_key = f"{shell_base}\\{REG_PREFIX}_01_Menu"
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, menu_key) as mk:
                    winreg.SetValueEx(mk, "MUIVerb", 0, winreg.REG_SZ, "快速轉檔")
                    winreg.SetValueEx(mk, "SubCommands", 0, winreg.REG_SZ, "")
                    if icon_str and Path(icon_str).exists():
                        winreg.SetValueEx(mk, "Icon", 0, winreg.REG_SZ, icon_str)
                sub_shell = f"{menu_key}\\shell"
                _write_sub_verb(
                    sub_shell,
                    f"00_{primary.target_id}",
                    f"{primary.direct_label} (常用)",
                    cmd_prefix,
                    primary.target_id,
                    icon_str,
                    separator_before=False,
                )
                for idx, act in enumerate(submenu, start=1):
                    label = act.label if act.label.startswith(("壓縮", "轉存")) else f"轉成 {act.label}"
                    _write_sub_verb(
                        sub_shell,
                        f"{idx:02d}_{act.target_id}",
                        label,
                        cmd_prefix,
                        act.target_id,
                        icon_str,
                        separator_before=(idx == 1 or act.separator_before),
                    )
            else:
                # Scheme 2 (User default):
                # 1) Direct 1-click favorite (e.g. 轉成 MP3 / 轉成 PDF)
                _write_sub_verb(
                    shell_base,
                    f"{REG_PREFIX}_01_Primary",
                    primary.direct_label,
                    cmd_prefix,
                    primary.target_id,
                    icon_str,
                    separator_before=False,
                )
                # 2) Cascading hover submenu directly below ("快速轉檔 >")
                if submenu:
                    more_key = f"{shell_base}\\{REG_PREFIX}_02_More"
                    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, more_key) as mk:
                        winreg.SetValueEx(mk, "MUIVerb", 0, winreg.REG_SZ, "快速轉檔")
                        winreg.SetValueEx(mk, "SubCommands", 0, winreg.REG_SZ, "")
                        if icon_str and Path(icon_str).exists():
                            winreg.SetValueEx(mk, "Icon", 0, winreg.REG_SZ, icon_str)
                    sub_shell = f"{more_key}\\shell"
                    for idx, act in enumerate(submenu, start=1):
                        label = act.label if act.label.startswith(("壓縮", "轉存")) else f"轉成 {act.label}"
                        _write_sub_verb(
                            sub_shell,
                            f"{idx:02d}_{act.target_id}",
                            label,
                            cmd_prefix,
                            act.target_id,
                            icon_str,
                            separator_before=act.separator_before,
                        )
            count += 1

    # Sync menu_rules.ini for Win11 Modern Context Menu DLL
    sync_dll_rules(settings)
    _notify_shell_change()
    return count


def sync_dll_rules(settings: AppSettings) -> None:
    exe_str = _resolve_exe_path_for_dll()
    icon_str = str(get_app_icon_path())
    export_menu_rules_ini(get_menu_rules_ini_path(), settings.enabled_categories, exe_str, icon_str)
    # Also try mirroring next to app_dir if writable (e.g., portable mode)
    try:
        app_ini = get_app_dir() / "menu_rules.ini"
        export_menu_rules_ini(app_ini, settings.enabled_categories, exe_str, icon_str)
    except OSError:
        pass


def is_classic_menu_registered() -> bool:
    for ext in (".mp4", ".jpg", ".pdf", ".docx", ".mp3"):
        for key in (f"{REG_PREFIX}_01_Primary", f"{REG_PREFIX}_01_Menu"):
            try:
                with winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER,
                    f"Software\\Classes\\SystemFileAssociations\\{ext}\\shell\\{key}",
                ):
                    return True
            except OSError:
                pass
    return False


# ---------------------------------------------------------------------------
# Win11 Modern Context Menu (Sparse MSIX + Self-Signed Cert)
# ---------------------------------------------------------------------------
def _run_powershell(script: str) -> Tuple[bool, str]:
    res = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=CREATE_NO_WINDOW,
    )
    out = (res.stdout + "\n" + res.stderr).strip()
    return res.returncode == 0, out


def install_local_certificate() -> Tuple[bool, str]:
    """Admin step: import bundled self-signed cert so Sparse MSIX installs without Developer Mode."""
    cert_path = get_app_dir() / "shell_ext" / "QuickConvertCert.cer"
    if not cert_path.is_file():
        return False, f"找不到憑證檔案：{cert_path}"
    ps = (
        f"$p = '{cert_path}'; "
        "Import-Certificate -FilePath $p -CertStoreLocation 'Cert:\\LocalMachine\\TrustedPeople' | Out-Null; "
        "Import-Certificate -FilePath $p -CertStoreLocation 'Cert:\\LocalMachine\\Root' | Out-Null"
    )
    return _run_powershell(ps)


def uninstall_local_certificate() -> Tuple[bool, str]:
    """Admin step: cleanly remove our local self-signed cert on uninstall."""
    ps = (
        f"$subj = '{MSIX_PUBLISHER}'; "
        "foreach ($store in @('Cert:\\LocalMachine\\TrustedPeople','Cert:\\LocalMachine\\Root')) { "
        "  Get-ChildItem $store | Where-Object { $_.Subject -eq $subj } | Remove-Item -Force -ErrorAction SilentlyContinue "
        "}"
    )
    return _run_powershell(ps)


def is_win11_modern_registered() -> bool:
    if not is_windows_11():
        return False
    ok, out = _run_powershell(f"(Get-AppxPackage -Name '{MSIX_PACKAGE_NAME}' -ErrorAction SilentlyContinue) -ne $null")
    return ok and "True" in out


def register_win11_modern_menu() -> Tuple[bool, str]:
    """Register the signed Sparse MSIX package for Win11 first-level modern context menu."""
    if not is_windows_11():
        return True, "Windows 10 不需額外註冊 Win11 新版選單（傳統右鍵已生效）"

    app_dir = get_app_dir()
    msix_path = app_dir / "shell_ext" / "QuickConvertShellExt.msix"
    if not msix_path.is_file():
        return False, "找不到 Win11 原生選單套件 (QuickConvertShellExt.msix)"

    # ExternalLocation points to the folder containing QuickConvertShellExt.dll & QuickConvert.exe
    ps = (
        f"Get-AppxPackage -Name '{MSIX_PACKAGE_NAME}' -ErrorAction SilentlyContinue | Remove-AppxPackage -ErrorAction SilentlyContinue; "
        f"Add-AppxPackage -Path '{msix_path}' -ExternalLocation '{app_dir}'"
    )
    ok, out = _run_powershell(ps)
    if ok:
        _notify_shell_change()
        return True, "已註冊 Windows 11 新版第一層右鍵選單"
    return False, f"Win11 新版選單註冊失敗：{out[:280]}"


def unregister_win11_modern_menu() -> Tuple[bool, str]:
    if not is_windows_11():
        return True, "OK"
    ps = f"Get-AppxPackage -Name '{MSIX_PACKAGE_NAME}' -ErrorAction SilentlyContinue | Remove-AppxPackage -ErrorAction SilentlyContinue"
    ok, out = _run_powershell(ps)
    _notify_shell_change()
    return ok, out


def register_all(settings: AppSettings) -> Tuple[int, bool, str]:
    """Register both Classic Menu and (on Win11) Modern Context Menu."""
    ext_count = register_classic_menu(settings)
    if is_windows_11():
        modern_ok, modern_msg = register_win11_modern_menu()
    else:
        modern_ok, modern_msg = True, "Windows 10 原生右鍵已就緒"
    return ext_count, modern_ok, modern_msg


def unregister_all() -> Tuple[bool, str]:
    unregister_classic_menu()
    return unregister_win11_modern_menu()
