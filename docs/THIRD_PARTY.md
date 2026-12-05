# Third-party files

These prebuilt Windows (x86-64) files are committed in `tinysa_updater/bundled`. The app and the PyInstaller recipe in
tools/build.py look for them there. They are not built from this repository. Both are used only for the one-time
update of firmware older than v1.4-252, and both are unmodified.

Status: size and SHA-256 were computed from the committed files, and the app checks each SHA-256 before it runs the
file. tinySA Updater itself is GPL-3.0-or-later, and every bundled file's license is compatible with that.

| File | Size (bytes) | SHA-256 | Upstream project | Expected license | Upstream version | Origin (where downloaded or how built) |
|---|---:|---|---|---|---|---|
| dfu-util-static.exe | 799602 | `1f4687d0f11f0eede72d582fb5174537d5820de515862a8041ac9506b4a6fa1e` | dfu-util, statically linked with libusb | GPL-2.0-or-later; libusb LGPL-2.1-or-later | 0.9 | The tinySA firmware page, http://athome.kaashoek.com/tinySA4/DFU/ |
| zadig-2.9.exe | 5334088 | `4ecaa95df3da3621486a043aef8b3050b8bafe7c901402871e816229ef82039b` | Zadig (libwdi) by Pete Batard | GPL-3.0 | 2.9 | github.com/pbatard/libwdi release v1.5.1 |

## Notes

- Their license texts are in `tinysa_updater/bundled/licenses`, with NOTICE.txt naming each file, its source code and
  its SHA-256. The builder installs them next to the app.
- The firmware is not bundled. The app reads the newest release from the tinySA firmware page, downloads it and checks
  its header and end marker before it is installed. The tinySA firmware is GPL-3.0-or-later.

## Packed into the Windows app

PyInstaller packs these Python packages into the app, at the versions pinned in `constraints.txt`:

| Package | Version | License |
|---|---|---|
| Python | 3.15.2 | PSF-2.0 |
| pywebview | 6.2.1 | BSD-3-Clause |
| pyserial | 3.5 | BSD-3-Clause |
| bottle | 0.13.5 | MIT |
| proxy-tools | 0.1.0 | MIT |
| typing-extensions | 4.16.0 | PSF-2.0 |
| pythonnet | 3.2.1 | MIT |
| clr-loader | 0.3.1 | MIT |
| cffi | 2.1.1 | MIT |
| pycparser | 3.12 | BSD-3-Clause |

PyInstaller 6.22.3 (GPL-2.0-or-later WITH Bootloader-exception), pytest 9.2.0 (MIT), Playwright 1.65.3 (Apache-2.0)
and Ruff 0.17.6 (MIT) only build and test it; none of them is in the app except the PyInstaller bootloader.

## License texts shipped with the app (LICENSES, under FACTORY RESET)

The LICENSES window lists every part inside the app, with its version and license, from ui/licenses/parts.json. The
texts below are packed into the app (tools/build.py, LICENSES). A part used on only one system is listed only there:
pythonnet, clr_loader, cffi, pycparser and the WebView2 SDK on Windows.

| File | Size (bytes) | SHA-256 | Source |
|---|---:|---|---|
| tinysa_updater/ui/licenses/GPL-2.0.txt | 17962 | 49b60a6288f90f49074228cc1fae0fb16871ba36b756013abdf7c2fc92f01fad | github.com/greatscottgadgets/hackrf COPYING |
| tinysa_updater/ui/licenses/GPL-3.0.txt | 34674 | fb981668c18a279e285fc4d83fba1e836cc84dd4daa73c9697d3cfd2d8aca6e0 | SPDX license list, GPL-3.0-or-later |
| tinysa_updater/ui/licenses/LGPL-2.1.txt | 26434 | 36b6d3fa47916943fd5fec313c584784946047ec1337a78b440e5992cb595f89 | github.com/libusb/libusb COPYING |
| tinysa_updater/ui/licenses/Python.txt | 13804 | b0e25a78cffb43f4d92de8b61ccfa1f1f98ecbc22330b54b5251e7b6ba010231 | CPython 3.15.2 LICENSE (python.org Python-3.15.2.tar.xz) |
| tinysa_updater/ui/licenses/bottle.txt | 1066 | 43afd5c761e9359d3111aaecf4b85a72558d5c9be035c097f8f243f4ee725c2f | github.com/bottlepy/bottle LICENSE |
| tinysa_updater/ui/licenses/cffi.txt | 1123 | 5ba24ddc57067f9249add644c3afc41a5d6dc37e23433ef759d95df370b0af63 | github.com/python-cffi/cffi LICENSE |
| tinysa_updater/ui/licenses/clr_loader.txt | 1079 | dd6bdca10cdc3b24c6b0b6cef5fd611b7feb6917f127833283ddcdb310d3b453 | github.com/pythonnet/clr-loader LICENSE |
| tinysa_updater/ui/licenses/libffi.txt | 1132 | 2c9c2acb9743e6b007b91350475308aee44691d96aa20eacef8e199988c8c388 | libffi 3.4.4 license |
| tinysa_updater/ui/licenses/openssl.txt | 10175 | 7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a | OpenSSL license, the same in OpenSSL 3.0.18 and 3.5.9 |
| tinysa_updater/ui/licenses/proxy_tools.txt | 1243 | 5fa7d492a281e320f117e5740c1e67919f24522d12b9a49df376b7e9920745cf | proxy_tools 0.1.0 package metadata (MIT) |
| tinysa_updater/ui/licenses/pycparser.txt | 1543 | 0a9e78156ae8b96caf1b4f11ac2df424b83de29736f9e757630548a6272fdf90 | github.com/eliben/pycparser LICENSE |
| tinysa_updater/ui/licenses/pyinstaller.txt | 32604 | 0598064c7d2718e38d7914a7d08343b2fa008e3bea9ebba2aa7a6ffa5900dd64 | PyInstaller 6.22.3 license, with the Bootloader Exception |
| tinysa_updater/ui/licenses/pyserial.txt | 1885 | f91cb9813de6a5b142b8f7f2dede630b5134160aedaeaf55f4d6a7e2593ca3f3 | pyserial 3.5 package metadata (BSD-3-Clause text) |
| tinysa_updater/ui/licenses/pythonnet.txt | 1104 | e1dc3a6ff017a6800dc27a7220500f512b95fbcd996d38ebbbff85c693245369 | github.com/pythonnet/pythonnet LICENSE |
| tinysa_updater/ui/licenses/pywebview.txt | 1518 | 4a988dd3598832cd3653de20dc33cb677d0fb53ab5551c879ca31280ae653675 | pywebview 6.2.1 wheel, dist-info/licenses/LICENSE |
| tinysa_updater/ui/licenses/typing_extensions.txt | 13936 | 3b2f81fe21d181c499c59a256c8e1968455d6689d269aa85373bfb6af41da3bf | github.com/python/typing_extensions LICENSE |
| tinysa_updater/ui/licenses/webview2.txt | 1489 | f5a110d977ddaee6fc28bd06f7335a59d5224590f81f9fd33361fd408fd9c365 | SPDX BSD-3-Clause, with Microsoft Corporation's copyright line (the Microsoft.Web.WebView2 NuGet license is BSD-style) |
| tinysa_updater/ui/licenses/zlib-ng.txt | 867 | 6c9f0d975b41afaa34d22f55bb8986ce69e5cb7ad327cb2b28820cd425edf5ee | github.com/zlib-ng/zlib-ng LICENSE.md at 2.2.4 |
| tinysa_updater/ui/licenses/zlib.txt | 1002 | 845efc77857d485d91fb3e0b884aaa929368c717ae8186b66fe1ed2495753243 | zlib 1.3.1 license |

## App icon

`tools/icon.ico` (30736 bytes, SHA-256 `e1f4390463272024b0ab1a232b53205c34cc22a26bffb647a13ab682de401d34`) is drawn for this app from `tools/icon.svg`. The icon on the README and guide pages is `docs/assets/icon.svg`.

## README graphics

The pictures in `docs/assets` (the README panels, buttons and guide pages) are drawn by `tools/readme_art/build.py` and
`tools/readme_art/guides.py`, and the release-notes panels in `docs/assets/release` by `tools/readme_art/release.py`, with their text drawn as outlines of the [Inter](https://github.com/rsms/inter) typeface
by Rasmus Andersson. Latin subsets of the Inter files it uses are committed in `tools/readme_art/fonts`, with their
license in `OFL.txt` (SIL Open Font License 1.1). Code in the guides is drawn with a Latin subset of
[JetBrains Mono](https://github.com/JetBrains/JetBrainsMono), committed beside them with its license in
`JetBrainsMono-OFL.txt` (SIL Open Font License 1.1).

The Windows logo on the README's system button is in `tools/readme_art/icons/os`, drawn as a shape in the README's
own colors. It names the system tinySA Updater runs on and is the mark of its owner, Microsoft.
