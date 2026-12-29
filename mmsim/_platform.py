"""Platform-specific process settings.

Windows 11 power-throttles processes it considers background work ("EcoQoS"):
after about a second of sustained load they are confined to efficiency cores at
reduced frequency. Worker processes of a pool have no window and are classified
that way, which on a hybrid laptop CPU was measured to slow a sweep roughly
five-fold. A process may opt itself out through a documented API; that is all
this module does. It changes nothing outside the calling process and is a no-op on
other platforms or if the call is unavailable.
"""

from __future__ import annotations

import sys

__all__ = ["disable_power_throttling"]

_PROCESS_POWER_THROTTLING = 4  # PROCESS_INFORMATION_CLASS.ProcessPowerThrottling
_CURRENT_VERSION = 1
_EXECUTION_SPEED = 0x1


def disable_power_throttling() -> bool:
    """Ask Windows not to throttle this process's execution speed.

    Returns whether the request was accepted. Never raises.
    """
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        class PowerThrottlingState(ctypes.Structure):
            _fields_ = [
                ("Version", wintypes.ULONG),
                ("ControlMask", wintypes.ULONG),
                ("StateMask", wintypes.ULONG),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.SetProcessInformation.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        kernel32.SetProcessInformation.restype = wintypes.BOOL
        # ControlMask selects the policy this call governs; a zero StateMask turns it off.
        state = PowerThrottlingState(_CURRENT_VERSION, _EXECUTION_SPEED, 0)
        return bool(
            kernel32.SetProcessInformation(
                kernel32.GetCurrentProcess(),
                _PROCESS_POWER_THROTTLING,
                ctypes.byref(state),
                ctypes.sizeof(state),
            )
        )
    except (AttributeError, OSError, ImportError):
        return False
