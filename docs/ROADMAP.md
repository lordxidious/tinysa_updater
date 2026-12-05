# tinySA Updater roadmap

## Built, needs real hardware to confirm

Implemented and passing their tests here against a simulated tinySA, but not yet run on a real one. Nothing here
counts as working until it has been.

- **Update through the SD card** on firmware v1.4-252 or newer.
- **Copy and delete SD card files.**
- **Factory reset.**
- **SET CLOCK, CALIBRATE TOUCH and PRESETS.**
- **Ultra ZS405 and Ultra+ ZS406.** Known by their hardware version; no real one tried.

## Done

- 1.0.7: The window has one fixed size and cannot be resized or maximized. The bar at the top of the page is gone; the window title already names the app. A divider sets the firmware buttons apart from SET CLOCK, CALIBRATE TOUCH and PRESETS. An app icon for the program, its taskbar button and the desktop shortcut. SET CLOCK sets the tinySA's clock to the PC's time and reads it back. CALIBRATE TOUCH starts the tinySA's touch calibration and saves it. PRESETS writes the startup preset and presets 1 to 4 (start, stop, RBW, attenuation, LNA), reads each back, and says when the tinySA limited STOP because Ultra mode is off; Save File and Load File keep a set on the PC, and the set last written comes back next time. Under FACTORY RESET are a link to this project and a LICENSES window listing every part in the app with its version, license and full license text. Built, tested and run on Windows 11; the clock, touch calibration and presets are not yet checked on a real tinySA.
- 1.0.6: First version on GitHub. Firmware update through the SD card; the one-time update over USB DFU for firmware older than v1.4-252, with dfu-util and Zadig packed into the app and checked by SHA-256 (proven on a ZS407, v1.4-200 to v1.4-345); SD card copy and delete; factory reset; setup.bat and the builder menu. A new look: a glass top bar with the version, glass cards, buttons with no outline, a teal UPDATE FIRMWARE, a red DELETE and FACTORY RESET, and buttons in a group one width. Checked in the Linux workspace with the tests; the 1.0.6 look is not yet checked on Windows.

## Still to build

- Nothing at the moment.

## Considered, not planned

- **Screen capture.** The firmware can send its screen, but this app is for updating and first-use setup.
- **Backing up presets from the tinySA.** The firmware has no command that sends a preset back; PRESETS keeps the set
  it wrote in its own file instead.
- **Self test.** The firmware's test command is switched off in its build.
