# Building

Build and install the app on Windows with one double-click.

## setup.bat

Double-click `setup.bat`. It installs Python 3.15 with winget if it is missing, then installs the requirements, runs the lint check and the tests, builds the app, installs it in `%LOCALAPPDATA%\Programs\tinySA Updater` and puts a shortcut on the desktop. Each step writes a log in `dist`.

## build.bat

Double-click `build.bat` to open the builder menu:

- **[1] BUILD APP:** builds `dist\tinySA Updater 1.0.14\tinySA Updater 1.0.14.exe` with PyInstaller, one folder with its `_internal` folder.
- **[2] RUN FROM SOURCE:** runs the app without building it.
- **[3] RUN TESTS:** runs the lint check, the unit tests, then the end-to-end tests.
- **[4] CHECK AND INSTALL REQUIREMENTS:** shows everything missing at once and installs it with one yes.
- **[5] OPEN OUTPUT FOLDER** and **[6] CLEAN OLD BUILDS.**

## What It Needs

- Windows 10 or 11, 64-bit.
- Python 3.15. Every package is pinned to an exact version in `constraints.txt`.
- The Microsoft Edge WebView2 Runtime, for the window and the page tests.
