# tinySA Updater roadmap

## Built, needs real hardware to confirm

- **Ultra ZS405 and Ultra+ ZS406.** Known by their hardware version; no real one tried.
- **BACKUP and RESTORE.** The whole 256 KB flash read and written over USB DFU; proven against a simulated tinySA only.
- **OPEN ZADIG.** Seeing Zadig start and close needs Windows; Windows keeps the app from reading Zadig's own window, so PICK STM32 BOOTLOADER and WINUSB IN THE DRIVER BOX turn green with the driver; proven against a simulated Zadig only.
- **Unplug and start over.** A transfer that is unplugged waits for the tinySA, then starts that step again; proven against a simulated tinySA only.

## Done

- 1.0.15: The app is one exe again. Windows Defender can flag it as a Trojan; that is a false positive, explained with its proof in Troubleshooting. setup.bat removes the `_internal` folder 1.0.14 left in the install folder.
- 1.0.14: The app is built as one folder, the exe and its `_internal` folder, instead of one file that unpacks itself to a temp folder at every start, which Windows Defender flagged as a threat. setup.bat installs the whole folder in place of the old app.
- 1.0.13: Zadig opens only when OPEN ZADIG is pressed. USB DRIVER shows what to do in Zadig as five bullets, each turning green when the app sees it happen, and finishes only once Zadig has closed with the driver installed. No in the Windows prompt, or Zadig closed without the driver, fails the step.
- 1.0.12: One checklist box, the same size, for install, one-time update, back up and restore, with INSTALLED FIRMWARE first. Percentages, a KEEP PLUGGED IN bullet that turns red when unplugged, a return mark where a transfer stopped, and a red cross on a failed step. BACKUP saves the whole flash with its version in the name; RESTORE reads the version from inside the file. UPDATE MODE shows in the header when a tinySA is in update mode. SET CLOCK shows the time set in its own box. No success messages, only errors and progress. The window is 1200 x 690.
- 1.0.11: Shorter text everywhere. Popups fit their text: the install and delete boxes are just the question and two buttons, and the Ultra mode limits are a bullet list with GHz and dBm in their own case. Status lines that repeat what the window already shows are gone, and SAVE TO stays at the bottom. One spacing scale for every panel and popup.
- 1.0.10: The one-time update connects again as soon as the tinySA restarts, instead of waiting 30 seconds for a port that is already gone. A failed Windows device check no longer stops the driver step.
- 1.0.9: The CHECK AGAIN button is now a small refresh button beside LATEST FIRMWARE, the version it updates. ULTRA MODE proven on Windows 11 with a real tinySA Ultra+ ZS407.
- 1.0.8: ULTRA MODE turns on Ultra mode from the PC, with the limits from the tinySA documentation shown first. TURN ON stays off until they are accepted, and the setting is saved on the tinySA.
- 1.0.7: The window has one fixed size and cannot be resized or maximized. The bar at the top of the page is gone; the window title already names the app. A divider sets the firmware buttons apart from SET CLOCK, CALIBRATE TOUCH and PRESETS. An app icon for the program, its taskbar button and the desktop shortcut. SET CLOCK sets the tinySA's clock to the PC's time and reads it back. CALIBRATE TOUCH starts the tinySA's touch calibration and saves it. PRESETS writes the startup preset and presets 1 to 4 (start, stop, RBW, attenuation, LNA), reads each back, and says when the tinySA limited STOP because Ultra mode is off; Save File and Load File keep a set on the PC, and the set last written comes back next time. Under FACTORY RESET are a link to this project and a LICENSES window listing every part in the app with its version, license and full license text. Tested on Windows 11 with a real tinySA Ultra+ ZS407.
- 1.0.6: First version on GitHub. Firmware update through the SD card; the one-time update over USB DFU for firmware older than v1.4-252, with dfu-util and Zadig packed into the app and checked by SHA-256 (proven on a ZS407, v1.4-200 to v1.4-345); SD card copy and delete; factory reset; setup.bat and the builder menu. A new look: a glass top bar with the version, glass cards, buttons with no outline, a teal UPDATE FIRMWARE, a red DELETE and FACTORY RESET, and buttons in a group one width. Checked in the Linux workspace with the tests; the 1.0.6 look is not yet checked on Windows.

## Still to build

- Nothing at the moment.

## Considered, not planned

- **Screen capture.** The firmware can send its screen, but this app is for updating and first-use setup.
- **Backing up presets from the tinySA.** The firmware has no command that sends a preset back; PRESETS keeps the set
  it wrote in its own file instead.
- **Self test.** The firmware's test command is switched off in its build.
