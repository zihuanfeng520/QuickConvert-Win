"""Unified entry point for QuickConvert CLI (context menu / installer hooks) and GUI."""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path
from typing import List

from .config import AppSettings
from .registrar import (
    install_local_certificate,
    register_all,
    uninstall_local_certificate,
    unregister_all,
)


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="QuickConvert", add_help=True)
    parser.add_argument("--convert", action="store_true", help="Run background conversion worker")
    parser.add_argument("--target", type=str, default="", help="Conversion target ID (e.g. aud_mp3, doc_pdf)")
    parser.add_argument("--register", action="store_true", help="Register context menu for current user")
    parser.add_argument("--unregister", action="store_true", help="Unregister context menu for current user")
    parser.add_argument("--install-cert", action="store_true", help="Install local MSIX cert (admin)")
    parser.add_argument("--uninstall-cert", action="store_true", help="Remove local MSIX cert (admin)")
    parser.add_argument("--purge-managed-engines", action="store_true", help="Remove app-managed LibreOffice Portable")
    parser.add_argument("--silent", action="store_true", help="Suppress GUI message boxes for installer hooks")
    parser.add_argument("files", nargs="*", help="Input file paths")

    args = parser.parse_args(argv)

    # Resolve all file paths BEFORE detaching working directory so Explorer's folder is NEVER locked!
    resolved_files = [str(Path(f).resolve()) for f in args.files]
    try:
        os.chdir(tempfile.gettempdir())
    except OSError:
        pass

    if args.install_cert:
        ok, msg = install_local_certificate()
        if not args.silent:
            print(msg)
        return 0 if ok else 1

    if args.uninstall_cert:
        ok, msg = uninstall_local_certificate()
        if not args.silent:
            print(msg)
        return 0 if ok else 1

    if args.purge_managed_engines:
        from .lo_manager import remove_managed_libreoffice

        ok, _mb, msg = remove_managed_libreoffice()
        if not args.silent:
            print(msg)
        return 0 if ok else 1

    if args.register:
        settings = AppSettings.load()
        settings.save()
        count, modern_ok, msg = register_all(settings)
        if not args.silent:
            print(f"Registered {count} extensions. Modern: {modern_ok} ({msg})")
        return 0

    if args.unregister:
        unregister_all()
        if not args.silent:
            print("Unregistered QuickConvert context menus.")
        return 0

    if args.convert:
        if not args.target or not resolved_files:
            return 2
        from .worker import run_convert_cli

        return run_convert_cli(args.target, resolved_files)

    from .gui import run_gui

    return run_gui()


if __name__ == "__main__":
    raise SystemExit(main())
