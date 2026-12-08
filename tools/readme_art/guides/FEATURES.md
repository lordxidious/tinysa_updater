# Features

What each part of the window does.

## The Side Panel

- **Connection:** the port the tinySA is on, its model and its hardware version. UPDATE MODE, with an orange dot, when a tinySA is in update mode; UPDATE FIRMWARE and BACKUP then still work.
- **Installed Firmware** and **Latest Firmware:** the newest release is read from the tinySA firmware page.
- **Battery:** the voltage and a bar for the charge level.
- **UPDATE FIRMWARE:** opens the install box: INSTALLED FIRMWARE, FIRMWARE FILE, USB DISK MODE, COPY TO SD CARD, FILE CHECK, INSTALL and CONFIRM VERSION. INSTALL downloads the newest firmware, checks it, copies it to the tinySA's SD card over USB and has the tinySA install it. Settings and calibration are kept.
- **The refresh button beside LATEST FIRMWARE:** looks up the newest firmware again.
- **RECONNECT:** connects to the tinySA again.
- **SET CLOCK:** sets the tinySA's clock to the PC's time and shows the time read back in the CLOCK SET box until CLOSE.
- **CALIBRATE TOUCH:** starts the touch calibration on the tinySA. Tap the upper left corner, then the lower right corner on its screen; the app then saves it.
- **PRESETS:** opens a box with the startup preset and presets 1 to 4. Fill in START, STOP, RBW, ATTEN and LNA, then press WRITE. Each preset is read back, and the app says if the tinySA lowered STOP because Ultra mode is off. SAVE FILE and LOAD FILE keep a set on the PC.
- **ULTRA MODE:** opens a box with the limits of Ultra mode from the tinySA documentation. Tick I ACCEPT THESE LIMITS, then press TURN ON; the app turns on Ultra mode and saves it. Turn it off on the tinySA itself.
- **BACKUP:** opens the back up box. BACKUP saves the tinySA's whole flash (firmware, settings and calibration) to the Save To folder as a .bin file named with its version, with a .sha256 file next to it; then turn the tinySA off and on. RESTORE picks a backup and writes it back; the version shown is read from inside the file. From update mode, a backup is only written to the tinySA it came from.
- **FACTORY RESET:** sets the tinySA back to its default settings and stores them as the startup preset, the same as the tinySA's own Factory Defaults. It can also reset presets 1 to 4 and delete every file on the SD card. Calibration and firmware are never touched.

## SD Card

- The table lists every file on the tinySA's SD card with its type and size.
- **COPY** copies the ticked files, and **COPY ALL** copies every file, to the Save To folder. A file is never overwritten: a second copy gets _1, _2 and so on.
- **DELETE** deletes the ticked files from the SD card, after asking.
- **REFRESH** reads the SD card again.
- **CHANGE FOLDER** picks the Save To folder, and **OPEN FOLDER** opens it.

## One-Time Update

Firmware older than v1.4-252 cannot update through the SD card. The app then runs a one-time update over USB DFU in seven steps: DOWNLOAD, TOOLS, INSTALLED FIRMWARE, UPDATE MODE (turn the tinySA off, hold the jog wheel in, turn it on), USB DRIVER (ONE TIME) with Zadig, INSTALL with dfu-util, and CONFIRM VERSION after the restart.

## Checklist Boxes

- Install, one-time update, back up and restore show their steps in one box, the same size for each.
- While data moves to or from the tinySA, its step shows the percentage and a KEEP PLUGGED IN bullet with a green dot.
- Unplugged: the dot turns red, and the percentage turns red with a return mark where it stopped. Once the tinySA is back, that step starts again from 0%.
- Failed with the tinySA still plugged in: the step gets a red cross, with the return mark and the red percentage.
- Back up and restore wait for TURN TINYSA OFF (DISCONNECTED) and TURN TINYSA ON (CONNECTED), then CONFIRM VERSION.

## Under Factory Reset

- **TINYSA UPDATER 1.0.13** opens this project's page on GitHub.
- **LICENSES** lists every part in the app with its version and license, and shows the full license text of the one picked.
