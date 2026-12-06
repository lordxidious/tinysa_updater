# Testing

What has been proven, and on what hardware.

## At a Glance

- 50 tests: 31 unit tests, 9 end-to-end tests of the update and copy steps, and 10 end-to-end tests of the page, all against a simulated tinySA.
- The page tests drive the real page in Edge on Windows and Chrome on Linux, and check that nothing is cut off and every button fits.
- Ruff checks the code before the tests run.

## On Real Hardware

- **Proven:** a tinySA Ultra+ ZS407 on Windows 11: the one-time update from v1.4-200 to v1.4-345, an update through the SD card, a file copy and delete, a factory reset, SET CLOCK, CALIBRATE TOUCH, PRESETS and ULTRA MODE.
- **Still to confirm:** on Windows, the refresh button beside LATEST FIRMWARE (1.0.9) and the shorter text, simpler popups and spacing (1.0.11).
- **Not tested:** the Ultra ZS405 and Ultra+ ZS406.

## Running the Tests

Open `build.bat` and pick **[3] RUN TESTS**, or run `py -3.15 -m pytest -q` in this folder.
