"""Charge rapide de l'iPad sous Windows : la commande que Linux envoie avec apple-mfi-fastcharge (500 mA de base, 1600 de plus).
Il faut le pilote WinUSB de Microsoft sur l'interface photo de l'iPad : windows/charge-rapide.ps1. Sans lui, rien n'est envoyé."""
import ctypes as C, threading, time, winreg
from ctypes import wintypes as W
import usbmux

GUID = "{5e2c8f0a-7b1d-4c52-9a46-1f0d2b9c7e31}"       # posé par charge-rapide.ps1
AGAIN = 300                                           # renvoyée de temps en temps : l'iPad peut l'oublier après une veille du PC
speed = None                                          # "fast", "slow", ou None sans le pilote


class _Setup(C.Structure):
    _pack_ = 1
    _fields_ = [("type", C.c_ubyte), ("request", C.c_ubyte), ("value", C.c_ushort), ("index", C.c_ushort), ("length", C.c_ushort)]


_k, _u = C.WinDLL("kernel32"), C.WinDLL("winusb")
_k.CreateFileW.restype = W.HANDLE
_k.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, C.c_void_p, W.DWORD, W.DWORD, W.HANDLE]
_k.CloseHandle.argtypes = [W.HANDLE]
_u.WinUsb_Initialize.argtypes = [W.HANDLE, C.POINTER(C.c_void_p)]
_u.WinUsb_Free.argtypes = [C.c_void_p]
_u.WinUsb_ControlTransfer.argtypes = [C.c_void_p, _Setup, C.c_void_p, W.ULONG, C.POINTER(W.ULONG), C.c_void_p]


def _paths():
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\DeviceClasses" + "\\" + GUID) as k:
            return ["\\\\?\\" + winreg.EnumKey(k, i)[4:] for i in range(winreg.QueryInfoKey(k)[0])]
    except OSError: return []


def _send(path):
    h = _k.CreateFileW(path, 0xC0000000, 3, None, 3, 0x40000000, None)
    if h == W.HANDLE(-1).value: return False
    try:
        w, n = C.c_void_p(), W.ULONG()
        if not _u.WinUsb_Initialize(h, C.byref(w)): return False
        try: return bool(_u.WinUsb_ControlTransfer(w, _Setup(0x40, 0x40, 500, 1600, 0), None, 0, C.byref(n), None))
        finally: _u.WinUsb_Free(w)
    finally: _k.CloseHandle(h)


def ask():
    """Un essai : "fast", "slow" si l'iPad refuse, None sans le pilote."""
    p = _paths()
    return ("fast" if any([_send(x) for x in p]) else "slow") if p else None


def _watch(changed):
    global speed
    seen, at = None, 0
    while True:
        try: now = {d["DeviceID"] for d in usbmux.devices()}        # numéro différent à chaque branchement
        except Exception: now = set()
        if now != seen or speed == "slow" or time.monotonic() - at > AGAIN:
            new = ask() if now else None; seen, at = now, time.monotonic()
            if new != speed: speed = new; print("charge de l'iPad :", new or "normale"); changed()
        time.sleep(5)


def start(changed=lambda: None): threading.Thread(target=_watch, args=(changed,), daemon=True).start()
