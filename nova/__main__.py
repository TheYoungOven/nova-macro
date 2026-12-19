import sys


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ("--version", "-V"):
        from . import __version__
        print("Nova Macro", __version__); return
    from .gui import main as gui_main
    gui_main()


if __name__ == "__main__":
    main()
