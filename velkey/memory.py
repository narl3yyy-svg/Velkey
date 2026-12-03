"""Give memory back after a database is closed or locked.

Python frees a locked database's objects only when the cyclic garbage
collector next runs, and glibc keeps freed heap memory for reuse instead of
returning it to the system. release() does both straight away: the decrypted
database leaves memory as soon as it is locked, and the process shrinks.
"""
import ctypes
import ctypes.util
import gc
import sys

_trim = None


def _malloc_trim():
    global _trim
    if _trim is None:
        _trim = False
        if sys.platform.startswith("linux"):
            try:
                libc = ctypes.CDLL(ctypes.util.find_library("c") or "libc.so.6")
                fn = libc.malloc_trim  # glibc only; musl and others have none
                fn.argtypes = [ctypes.c_size_t]
                fn.restype = ctypes.c_int
                _trim = fn
            except (OSError, AttributeError):
                _trim = False
    return _trim


def release():
    """Collect garbage now and return free heap memory to the system (glibc).
    Safe to call anywhere; does nothing more than gc.collect() elsewhere."""
    gc.collect()
    fn = _malloc_trim()
    if fn:
        try:
            fn(0)
        except Exception:
            pass
