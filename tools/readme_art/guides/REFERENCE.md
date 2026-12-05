# Reference

Where files go, and where everything lives in this repository.

## Where Files Go

| WHAT | WHERE |
|---|---|
| Copied SD card files | `Documents\tinySA`, or the folder picked with CHANGE FOLDER |
| Downloaded firmware and update tools | `%LOCALAPPDATA%\tinySA Updater\cache` |
| The installed app | `%LOCALAPPDATA%\Programs\tinySA Updater` |
| The presets last written | `%LOCALAPPDATA%\tinySA Updater\presets.json` |
| Builds and builder logs | `dist` in this repository |

## tinySA Commands

The app uses the tinySA's own USB serial commands: `version`, `vbat`, `sd_list`, `sd_read`, `sd_delete`, `usbdisk`, `fwupdate`, `recall`, `save`, `time`, `touchcal`, `saveconfig`, `sweep`, `rbw`, `attenuate` and `lna`. It never sends `clearconfig`, which erases the calibration.
