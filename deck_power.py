"""Windows power actions. Called only after a paired client's one-use confirmation."""
import ctypes
from ctypes import wintypes
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess

POWER_ACTIONS = {
    'lock': ('Lock PC', 'Lock the Windows session?'),
    'sleep': ('Sleep PC', 'Put the PC to sleep? The deck reconnects after you wake it.'),
    'restart': ('Restart PC', 'Restart the PC now? Save your work first.'),
    'shutdown': ('Shut down PC', 'Shut down the PC now? Save your work first.'),
}


@contextmanager
def shutdown_privilege():
    """Temporarily enable the Windows privilege required by SetSuspendState.

    https://learn.microsoft.com/windows/win32/api/powrprof/nf-powrprof-setsuspendstate
    """
    class LUID(ctypes.Structure):
        _fields_ = [('LowPart', wintypes.DWORD), ('HighPart', wintypes.LONG)]

    class LUID_ATTRIBUTES(ctypes.Structure):
        _fields_ = [('Luid', LUID), ('Attributes', wintypes.DWORD)]

    class TOKEN_PRIVILEGES(ctypes.Structure):
        _fields_ = [('PrivilegeCount', wintypes.DWORD), ('Privileges', LUID_ATTRIBUTES * 1)]

    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    advapi = ctypes.WinDLL('advapi32', use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    advapi.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    advapi.LookupPrivilegeValueW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.POINTER(LUID)]
    advapi.AdjustTokenPrivileges.argtypes = [wintypes.HANDLE, wintypes.BOOL,
        ctypes.POINTER(TOKEN_PRIVILEGES), wintypes.DWORD,
        ctypes.POINTER(TOKEN_PRIVILEGES), ctypes.POINTER(wintypes.DWORD)]
    token = wintypes.HANDLE()
    if not advapi.OpenProcessToken(kernel.GetCurrentProcess(), 0x20 | 0x8, ctypes.byref(token)):
        raise ctypes.WinError(ctypes.get_last_error())
    previous = TOKEN_PRIVILEGES()
    enabled = False
    try:
        privileges = TOKEN_PRIVILEGES()
        privileges.PrivilegeCount = 1
        if not advapi.LookupPrivilegeValueW(None, 'SeShutdownPrivilege', ctypes.byref(privileges.Privileges[0].Luid)):
            raise ctypes.WinError(ctypes.get_last_error())
        privileges.Privileges[0].Attributes = 2  # SE_PRIVILEGE_ENABLED
        size = wintypes.DWORD()
        ctypes.set_last_error(0)
        if not advapi.AdjustTokenPrivileges(token, False, ctypes.byref(privileges), ctypes.sizeof(previous), ctypes.byref(previous), ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        if ctypes.get_last_error():
            raise ctypes.WinError(ctypes.get_last_error())
        enabled = True
        yield
    finally:
        if enabled:
            advapi.AdjustTokenPrivileges(token, False, ctypes.byref(previous), 0, None, None)
        kernel.CloseHandle(token)


def execute_power(operation):
    if operation == 'lock':
        if not ctypes.windll.user32.LockWorkStation():
            raise ctypes.WinError()
    elif operation == 'sleep':
        with shutdown_privilege():
            suspend = ctypes.WinDLL('powrprof', use_last_error=True).SetSuspendState
            suspend.argtypes = [ctypes.c_ubyte, ctypes.c_ubyte, ctypes.c_ubyte]
            suspend.restype = ctypes.c_ubyte
            if not suspend(False, False, False):
                raise ctypes.WinError(ctypes.get_last_error())
    elif operation in ('restart', 'shutdown'):
        executable = Path(os.environ['WINDIR']) / 'System32/shutdown.exe'
        subprocess.run([str(executable), '/r' if operation == 'restart' else '/s', '/t', '0'],
                       check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        raise ValueError('Unknown power action.')
