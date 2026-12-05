# Third-party components

tinySA Updater bundles the files below. Each is listed with its size, its SHA-256, its upstream project and its license. tinySA Updater itself is GPL-3.0-or-later, and every bundled component's license is compatible with that. Their license texts are in `tinysa_updater/bundled/licenses/` and are installed next to the app. The app's LICENSES window, from the link in its top bar, lists every part with its version, license and full text, from `tinysa_updater/ui/licenses/`.

## Bundled programs

Both are used only for the one-time update of firmware older than v1.4-252, and both are unmodified.

| File | Size | SHA-256 | Upstream | License |
|---|---|---|---|---|
| `tinysa_updater/bundled/dfu-util-static.exe` | 799,602 B | `1f4687d0f11f0eede72d582fb5174537d5820de515862a8041ac9506b4a6fa1e` | [dfu-util](https://dfu-util.sourceforge.net/) 0.9, statically linked with [libusb](https://github.com/libusb/libusb); this copy from the [tinySA firmware page](http://athome.kaashoek.com/tinySA4/DFU/) | GPL-2.0-or-later; libusb LGPL-2.1-or-later |
| `tinysa_updater/bundled/zadig-2.9.exe` | 5,334,088 B | `4ecaa95df3da3621486a043aef8b3050b8bafe7c901402871e816229ef82039b` | [Zadig](https://github.com/pbatard/libwdi) 2.9, from the libwdi v1.5.1 release | GPL-3.0 |

The app checks each file's SHA-256 before it runs it.

## Downloaded at run time

The firmware itself is not bundled. The app reads the newest release from the [tinySA firmware page](http://athome.kaashoek.com/tinySA4/DFU/), downloads it and checks its header and end marker before it is installed. The tinySA firmware is GPL-3.0-or-later.

## Packed into the Windows app

PyInstaller packs these Python packages into the app, at the versions pinned in `constraints.txt`:

| Package | Version | License |
|---|---|---|
| Python | 3.15.2 | PSF-2.0 |
| pywebview | 6.2.1 | BSD-3-Clause |
| pyserial | 3.5 | BSD-3-Clause |
| bottle | 0.13.5 | MIT |
| proxy-tools | 0.1.0 | BSD-3-Clause |
| pythonnet | 3.2.1 | MIT |
| clr-loader | 0.3.1 | MIT |
| cffi | 2.1.1 | MIT-0 |
| pycparser | 3.12 | BSD-3-Clause |
| typing-extensions | 4.16.0 | PSF-2.0 |

## Used only to build and test

PyInstaller 6.22.3 (GPL-2.0 with the bootloader exception), pytest 9.2.0 (MIT), Playwright 1.65.3 (Apache-2.0) and Ruff 0.17.6 (MIT). None of them is in the app.

## README art

The fonts in `tools/readme_art/fonts/` are Inter and JetBrains Mono, both under the SIL Open Font License 1.1 (their texts are next to them). They are used only to draw the README and guide pictures.
