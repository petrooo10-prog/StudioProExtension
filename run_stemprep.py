import sys
import traceback


def _fail(msg):
    try:
        import tkinter as tk
        from tkinter import messagebox
        r = tk.Tk(); r.withdraw()
        messagebox.showerror("StemPrep", msg)
    except Exception:
        pass
    print(msg)
    input("Press Enter to close...")
    sys.exit(1)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        from stemprep.selftest import main as _st
        sys.exit(_st(sys.argv[2:]))
    try:
        from stemprep.gui import main
    except Exception:
        _fail("StemPrep could not start:\n\n" + traceback.format_exc())
    try:
        main()
    except Exception:
        _fail("StemPrep crashed:\n\n" + traceback.format_exc())
