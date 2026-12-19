"""Pick the Linux or Windows versions of screen capture, input and hotkeys."""
import sys

IS_WINDOWS = sys.platform == "win32"
GAME_APP = "Roblox" if IS_WINDOWS else "Sober"


class ScreenError(RuntimeError):
    pass


if IS_WINDOWS:
    from .win import Screen as _Screen, Inputs, Hotkeys, watch_keys  # noqa: F401

    def Screen(remote=True):
        try:
            return _Screen(remote)
        except Exception as ex:
            raise ScreenError(str(ex))
else:
    from .screen import Screen, ScreenError  # noqa: F401,F811
    from .inputs import Inputs, Hotkeys, watch_keys  # noqa: F401
