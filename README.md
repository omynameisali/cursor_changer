[README_cursor_changer.md](https://github.com/user-attachments/files/36842675/README_cursor_changer.md)
# Cursor Icon Manager

Change your Windows mouse cursor in one click, without digging through Settings.

## Where is the app?

After you start it, a white arrow icon appears in the system tray, next to the clock (it may be hidden under the **^** arrow). Right-click the icon and pick a cursor.

## Features

- Built-in color cursors: Blue, Pink, Green, Red, Gold and Purple
- Lists the cursor schemes already installed in Windows
- **Add file or zip...**: add a `.zip`, `.inf`, `.ini`, `.cur` or `.ani`
- **Add folder...**: add a whole cursor folder
- **My original**: go back to the cursor you had before

`.rar` files are not supported. Extract them first.

To remove an added cursor, choose **Open cursors folder**, delete its folder, then click **Reload**.

## Install

Download `CursorIconManager-Setup.exe` from **Releases**, run it, then search for **Cursor Icon Manager** in the Start menu.

## More cursors

Bibata cursors are not included. Download a **Windows** zip (not "Source code") and add it with **Add file or zip...**:

https://github.com/ful1e5/Bibata_Cursor/releases

Bibata is made by ful1e5 and licensed under GPL-3.0.

## Build from source

```
python -m pip install pillow pystray pyinstaller
python -m PyInstaller --onefile --noconsole --name CursorIconManager --hidden-import pystray._win32 cursor_manager.py
```

Then open `CursorIconManager.iss` in Inno Setup and press F9.

## Libraries

pystray (LGPL), Pillow (MIT-CMU)

## Credits

Made by **Ali Azizi** with help from Claude (Anthropic).
