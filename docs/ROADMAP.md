# tinySA Updater roadmap

## Next

- **SET CLOCK:** sets the tinySA's clock to the PC's time, with the tinySA's own `time` command.
- **CALIBRATE TOUCH:** starts the tinySA's touch screen calibration, then stores it with `saveconfig`.
- **PRESETS:** a box to fill in the startup preset and presets 1 to 4 (start, stop, RBW, attenuation, LNA) and write them to the tinySA with `sweep`, `rbw`, `attenuate`, `lna` and `save`, with Save File and Load File to keep a set on the PC.

## Built, needs hardware to confirm

- **Update through the SD card** on firmware v1.4-252 or newer.
- **Copy and delete SD card files.**
- **Factory reset.**
- **Ultra ZS405 and Ultra+ ZS406.**

## Done

- 1.0.6: First version on GitHub. Firmware update through the SD card; the one-time update over USB DFU for firmware older than v1.4-252, with dfu-util and Zadig packed into the app and checked by SHA-256 (proven on a ZS407, v1.4-200 to v1.4-345); SD card copy and delete; factory reset; setup.bat and the builder menu. The RXVANE look: a glass top bar with the version, glass cards, buttons with no outline, a teal UPDATE FIRMWARE, a red DELETE and FACTORY RESET, and buttons in a group one width. Checked in the Linux workspace with the tests; the 1.0.6 look is not yet checked on Windows.
