# Install

Download it, plug in the tinySA, and update.

## Download

Download `tinySA Updater 1.0.15.exe` from [GitHub Releases](https://github.com/lordxidious/tinysa_updater/releases). It is one file and needs no installer. If Windows Defender flags it, see [Troubleshooting](TROUBLESHOOTING.md). To build it yourself instead, see [Building](BUILDING.md).

## What It Needs

- Windows 10 or 11, 64-bit.
- The Microsoft Edge WebView2 Runtime, which Windows 11 already has.
- A tinySA Ultra ZS405, Ultra+ ZS406 or Ultra+ ZS407, and a USB-C data cable.
- Internet access the first time an update is downloaded.

## First Run

1. Turn the tinySA on and plug it in.
2. Open tinySA Updater. It finds the tinySA by itself and shows its model, firmware and battery.
3. If a newer firmware is out, press **UPDATE FIRMWARE** and keep the tinySA plugged in until the window says it is done.

## Older Firmware

The update through the SD card needs firmware v1.4-252 or newer. On older firmware the app runs a one-time update over USB DFU instead and shows each step as it goes. dfu-util and Zadig are built into the app, so there is nothing else to install. After that, every update goes through the SD card.
