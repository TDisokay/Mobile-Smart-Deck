"""Windowless login launcher with logging and one instance per Windows session."""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import runpy
import sys
import traceback


def main():
    project = Path(__file__).resolve().parent
    os.chdir(project)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    ctypes.set_last_error(0)
    mutex = kernel.CreateMutexW(None, False, r'Local\MobileSmartDeck')
    if not mutex:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        kernel.CloseHandle(mutex)
        return
    try:
        with (project / 'deck.log').open('a', encoding='utf-8', buffering=1) as output, \
             (project / 'deck-error.log').open('a', encoding='utf-8', buffering=1) as errors:
            sys.stdout, sys.stderr = output, errors
            try:
                runpy.run_path(str(project / 'app.py'), run_name='__main__')
            except BaseException:
                traceback.print_exc(file=errors)
                raise
    finally:
        kernel.CloseHandle(mutex)


if __name__ == '__main__':
    main()
