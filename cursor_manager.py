"""Cursor Icon Manager - switch Windows cursors from the tray. By Ali Azizi."""
import ctypes
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import winreg
import zipfile
from pathlib import Path
from tkinter import Tk, filedialog, messagebox

import pystray
from PIL import Image, ImageDraw

BASE = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
CURSORS = BASE / "cursors"
BACKUP = BASE / "original.json"
CONFIG = BASE / "selected.txt"
REG = r"Control Panel\Cursors"
SCHEMES = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Control Panel\Cursors\Schemes"
# Same order that Windows uses inside a scheme
ROLES = ["Arrow", "Help", "AppStarting", "Wait", "Crosshair", "IBeam", "NWPen", "No",
         "SizeNS", "SizeWE", "SizeNWSE", "SizeNESW", "SizeAll", "UpArrow", "Hand"]
ALIASES = {"normal": "Arrow", "pointer": "Arrow", "link": "Hand", "text": "IBeam",
           "busy": "Wait", "working": "AppStarting", "precision": "Crosshair",
           "unavailable": "No", "move": "SizeAll", "handwriting": "NWPen",
           "vertical": "SizeNS", "horizontal": "SizeWE", "alternate": "UpArrow",
           "diagonal1": "SizeNWSE", "diagonal2": "SizeNESW"}
# Our own drawings, so they are safe to publish
COLORS = {"Blue": (40, 130, 255), "Pink": (255, 90, 170), "Green": (40, 200, 110),
          "Red": (235, 60, 60), "Gold": (255, 195, 30), "Purple": (150, 90, 230)}


ARROW = [(4, 4), (4, 96), (26, 76), (42, 112), (60, 104), (44, 70), (76, 70)]
HAND = [(44, 12), (50, 4), (58, 4), (64, 12), (64, 52), (74, 48), (84, 56), (94, 54),
        (102, 62), (110, 62), (116, 72), (116, 90), (104, 124), (56, 124), (18, 80),
        (20, 70), (32, 68), (44, 80)]
IBEAM = [(40, 8), (60, 8), (64, 14), (68, 8), (88, 8), (88, 22), (72, 22), (72, 106),
         (88, 106), (88, 120), (68, 120), (64, 114), (60, 120), (40, 120), (40, 106),
         (56, 106), (56, 22), (40, 22)]
HOURGLASS = [(28, 6), (100, 6), (100, 22), (74, 64), (100, 106), (100, 122), (28, 122),
             (28, 106), (54, 64), (28, 22)]
VERTICAL = [(64, 4), (92, 36), (74, 36), (74, 92), (92, 92), (64, 124), (36, 92),
            (54, 92), (54, 36), (36, 36)]
MOVE = [(64, 4), (86, 28), (72, 28), (72, 56), (100, 56), (100, 42), (124, 64),
        (100, 86), (100, 72), (72, 72), (72, 100), (86, 100), (64, 124), (42, 100),
        (56, 100), (56, 72), (28, 72), (28, 86), (4, 64), (28, 42), (28, 56),
        (56, 56), (56, 28), (42, 28)]
CROSS = [(58, 4), (70, 4), (70, 58), (124, 58), (124, 70), (70, 70), (70, 124),
         (58, 124), (58, 70), (4, 70), (4, 58), (58, 58)]
PEN = [(4, 124), (16, 86), (88, 14), (114, 40), (42, 112)]
UP = [(64, 4), (98, 46), (76, 46), (76, 124), (52, 124), (52, 46), (30, 46)]
DARK = (20, 20, 20)


def draw_role(role, fill, size=32):
    """Draw one cursor on a 128x128 grid, then shrink it."""
    big = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)

    def shape(points):
        d.polygon(points, fill=fill, outline=DARK, width=6)

    shapes = {"Arrow": ARROW, "Hand": HAND, "IBeam": IBEAM, "Wait": HOURGLASS,
              "SizeAll": MOVE, "Crosshair": CROSS, "NWPen": PEN, "UpArrow": UP}
    turns = {"SizeNS": 0, "SizeWE": 90, "SizeNWSE": 45, "SizeNESW": -45}
    if role in shapes:
        shape(shapes[role])
    elif role in turns:
        shape(VERTICAL)
        big = big.rotate(turns[role], resample=Image.BICUBIC)
    elif role == "No":
        for width, color in ((30, DARK), (18, fill)):
            inset = 6 if color == DARK else 12
            d.ellipse((inset, inset, 128 - inset, 128 - inset), outline=color, width=width)
            d.line((30, 30, 98, 98), fill=color, width=width)
    else:  # AppStarting and Help: an arrow with a small badge
        shape(ARROW)
        if role == "AppStarting":
            shape([(76, 72), (124, 72), (106, 98), (124, 124), (76, 124), (94, 98)])
        else:
            d.ellipse((66, 66, 126, 126), fill=fill, outline=DARK, width=5)
            d.arc((82, 76, 110, 100), 180, 90, fill=DARK, width=7)
            d.line((96, 97, 96, 106), fill=DARK, width=7)
            d.ellipse((92, 111, 100, 119), fill=DARK)
    return big.resize((size, size), Image.LANCZOS)


def hotspot(role):
    """The exact pixel that clicks."""
    tips = {"Arrow": (1, 1), "AppStarting": (1, 1), "Help": (1, 1),
            "Hand": (13, 1), "NWPen": (1, 30), "UpArrow": (16, 1)}
    return tips.get(role, (16, 16))


def write_cur(path, img, spot):
    """Save a 32x32 RGBA image as a .cur file."""
    pixels = img.transpose(Image.FLIP_TOP_BOTTOM).tobytes("raw", "BGRA")
    header = struct.pack("<IiiHHIIiiII", 40, 32, 64, 1, 32, 0, 0, 0, 0, 0, 0)
    data = header + pixels + bytes(4 * 32)
    entry = struct.pack("<BBBBHHII", 32, 32, 0, 0, spot[0], spot[1], len(data), 22)
    path.write_bytes(struct.pack("<HHH", 0, 2, 1) + entry + data)


def read_current():
    values = {}
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG) as key:
        for role in ROLES:
            try:
                values[role] = winreg.QueryValueEx(key, role)[0]
            except OSError:
                values[role] = ""
    return values


def apply(values):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG, 0, winreg.KEY_SET_VALUE) as key:
        for role in ROLES:
            winreg.SetValueEx(key, role, 0, winreg.REG_EXPAND_SZ, values.get(role, ""))
    ctypes.windll.user32.SystemParametersInfoW(0x0057, 0, None, 3)  # reload cursors


def original():
    try:
        return json.loads(BACKUP.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        values = read_current()
        BACKUP.write_text(json.dumps(values), encoding="utf-8")
        return values


def role_of(path):
    name = path.stem.lower().replace(" ", "").replace("_", "").replace("-", "")
    for role in ROLES:
        if name == role.lower():
            return role
    return ALIASES.get(name)


def themes():
    """All choices: Windows schemes on this PC, then the cursors folder."""
    result = {"My original": original()}
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        path = SCHEMES if hive == winreg.HKEY_LOCAL_MACHINE else REG + r"\Schemes"
        try:
            with winreg.OpenKey(hive, path) as key:
                for i in range(winreg.QueryInfoKey(key)[1]):
                    name, value, _ = winreg.EnumValue(key, i)
                    result[name] = dict(zip(ROLES, value.split(",")))
        except OSError:
            pass
    for folder in sorted(p for p in CURSORS.iterdir() if p.is_dir()):
        files = sorted(f for f in folder.iterdir() if f.suffix.lower() in (".cur", ".ani"))
        if not files:
            continue
        found = {role_of(f): str(f) for f in files if role_of(f)}
        if not found:
            found = {"Arrow": str(files[0])}
        result[folder.name] = {**original(), **found}
    return result


def selected():
    try:
        return CONFIG.read_text(encoding="utf-8")
    except OSError:
        return "My original"


def theme_entry(name, values):
    def choose(icon, item):
        apply(values)
        CONFIG.write_text(name, encoding="utf-8")
        icon.update_menu()
    return pystray.MenuItem(name, choose, radio=True, checked=lambda item: selected() == name)


# Names used inside the install.inf file of downloaded cursor packs
INF_KEYS = {"pointer": "Arrow", "help": "Help", "work": "AppStarting", "busy": "Wait",
            "cross": "Crosshair", "text": "IBeam", "hand": "NWPen", "unavailiable": "No",
            "unavailable": "No", "vert": "SizeNS", "horz": "SizeWE", "dgn1": "SizeNWSE",
            "dgn2": "SizeNESW", "move": "SizeAll", "alternate": "UpArrow", "link": "Hand"}
TYPES = (".cur", ".ani")


def read_inf(folder):
    """Return {file name: role} from any .inf or .ini file in the folder."""
    found = {}
    for info in folder.iterdir():
        if info.suffix.lower() not in (".inf", ".ini"):
            continue
        raw = info.read_bytes()
        encoding = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "latin-1"
        for line in raw.decode(encoding, errors="ignore").splitlines():
            key, _, value = line.partition("=")
            role = INF_KEYS.get(key.strip().lower())
            file_name = value.strip().strip('"').lower()
            if role and file_name.endswith(TYPES):
                found[file_name] = role
    return found


def import_folder(source, name, files=None):
    """Copy one set of cursors into the app, renamed to the Windows roles."""
    if files is None:
        files = sorted(f for f in source.iterdir() if f.suffix.lower() in TYPES)
    if not files:
        return 0
    names = read_inf(source) if len(files) > 1 else {}
    chosen = {}
    for f in files:
        role = names.get(f.name.lower()) or role_of(f)
        if role:
            chosen.setdefault(role, f)
    if not chosen:
        chosen = {"Arrow": files[0]}
    if name in COLORS or name == "My original":
        name += " (added)"
    target = CURSORS / name
    target.mkdir(exist_ok=True)
    for role, f in chosen.items():
        for old in (target / (role.lower() + ext) for ext in TYPES):
            old.unlink(missing_ok=True)
        shutil.copy(f, target / (role.lower() + f.suffix.lower()))
    return 1


def import_zip(path):
    added = 0
    with tempfile.TemporaryDirectory() as temp, zipfile.ZipFile(path) as archive:
        folders = {}
        for item in archive.infolist():
            inner = Path(item.filename)
            if item.is_dir() or inner.suffix.lower() not in TYPES + (".inf", ".ini"):
                continue
            number = folders.setdefault(inner.parent, len(folders))
            folder = Path(temp) / str(number)
            folder.mkdir(exist_ok=True)
            (folder / inner.name).write_bytes(archive.read(item))
        for parent, number in folders.items():
            name = path.stem if len(folders) == 1 else f"{path.stem} - {parent.name or number}"
            added += import_folder(Path(temp) / str(number), name)
    return added


def add_dialog():
    """Runs in its own process, so the tray icon can never freeze."""
    root = Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    files = filedialog.askopenfilenames(
        parent=root, title="Choose a zip, inf or cursor files",
        filetypes=[("Cursor packs", "*.zip *.inf *.ini *.cur *.ani")])
    if files:
        paths = [Path(f) for f in files]
        first = paths[0]
        try:
            if first.suffix.lower() == ".zip":
                added = sum(import_zip(p) for p in paths if p.suffix.lower() == ".zip")
            elif first.suffix.lower() in (".inf", ".ini"):
                added = import_folder(first.parent, first.parent.name)
            elif len(paths) == 1:
                siblings = [f for f in first.parent.iterdir() if f.suffix.lower() in TYPES]
                if len({role_of(f) for f in siblings} - {None}) >= 3:  # a full pack
                    added = import_folder(first.parent, first.parent.name)
                else:
                    added = import_folder(first.parent, first.stem, [first])
            else:
                added = import_folder(first.parent, first.parent.name, paths)
        except (OSError, zipfile.BadZipFile, RuntimeError):
            added = 0
        if not added:
            messagebox.showwarning("Cursor Icon Manager", "No cursor was found.", parent=root)
    root.destroy()


def add_folder_dialog():
    """Pick a folder; every subfolder that has cursors becomes one choice."""
    root = Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    picked = filedialog.askdirectory(parent=root, title="Choose a cursor folder")
    if picked:
        top = Path(picked)
        added = 0
        try:
            for folder in [top] + sorted(p for p in top.rglob("*") if p.is_dir()):
                name = top.name if folder == top else f"{top.name} - {folder.name}"
                added += import_folder(folder, name)
        except OSError:
            pass
        if not added:
            messagebox.showwarning("Cursor Icon Manager", "No cursor was found.", parent=root)
    root.destroy()


def open_dialog(icon, flag):
    command = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, __file__]

    def wait():
        subprocess.run(command + [flag])
        icon.update_menu()

    threading.Thread(target=wait, daemon=True).start()


def add_cursor(icon, item):
    open_dialog(icon, "--add")


def add_folder(icon, item):
    open_dialog(icon, "--add-folder")


def menu_items():
    for name, values in themes().items():
        yield theme_entry(name, values)
    yield pystray.Menu.SEPARATOR
    yield pystray.MenuItem("Add file or zip...", add_cursor)
    yield pystray.MenuItem("Add folder...", add_folder)
    yield pystray.MenuItem("Open cursors folder", lambda icon, item: os.startfile(CURSORS))
    yield pystray.MenuItem("Reload", lambda icon, item: icon.update_menu())
    yield pystray.MenuItem("Quit", lambda icon, item: icon.stop())


def main():
    if "--restore" in sys.argv:  # used by the uninstaller
        if BACKUP.exists():
            apply(original())
        return
    if "--add" in sys.argv:
        add_dialog()
        return
    if "--add-folder" in sys.argv:
        add_folder_dialog()
        return
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "CursorIconManagerMutex")
    if ctypes.windll.kernel32.GetLastError() == 183:  # already running
        return
    CURSORS.mkdir(exist_ok=True)
    original()  # back up before the first change
    for name, color in COLORS.items():
        folder = CURSORS / name
        folder.mkdir(exist_ok=True)
        for role in ROLES:
            write_cur(folder / f"{role.lower()}.cur", draw_role(role, color), hotspot(role))
    if selected() in COLORS:  # refresh the cursor that is already chosen
        apply(themes()[selected()])
    pystray.Icon("cursor_manager", draw_role("Arrow", (255, 255, 255), 64),
                 "Cursor Icon Manager", pystray.Menu(menu_items)).run()


if __name__ == "__main__":
    main()
