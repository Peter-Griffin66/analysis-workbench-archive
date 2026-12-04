"""Portable application entry point and optional installation-free smoke check."""

import os, sys, traceback


def run():
    if "--package-check" in sys.argv:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        from package_check import check

        return check()
    if "--preview" in sys.argv:
        # optimized interface preview (ui_shell.py)
        from ui_shell import main as preview

        return preview()
    if "--legacy" in sys.argv:
        # the original 17-row interaction demo, kept for reference
        from demo_app import main

        return main()
    from main_window import main

    return main()


if __name__ == "__main__":
    try:
        sys.exit(run())
    except Exception:
        from app_paths import writable_dir

        try:
            log = writable_dir(".") / "启动错误.log"
        except OSError:
            log = None
        if log:
            log.write_text(traceback.format_exc(), encoding="utf-8")
        raise
