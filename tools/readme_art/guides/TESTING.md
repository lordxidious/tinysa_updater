# Testing

What has been proven, and on what hardware.

## At a Glance

- 47 tests: 29 unit tests, 9 end-to-end tests of the update and copy steps, and 9 end-to-end tests of the page, all against a simulated tinySA.
- The page tests drive the real page in Edge on Windows and Chrome on Linux, and check that nothing is cut off and every button fits.
- Ruff checks the code before the tests run.

## On Real Hardware

- **Proven:** a tinySA Ultra+ ZS407 on firmware v1.4-200 was brought to v1.4-345 with the one-time update on Windows 11.
- **Still to confirm:** an update through the SD card, a file copy and delete, a factory reset, SET CLOCK, CALIBRATE TOUCH and PRESETS on a real tinySA.
- **Not tested:** the Ultra ZS405 and Ultra+ ZS406.

## Running the Tests

Open `build.bat` and pick **[3] RUN TESTS**, or run `py -3.15 -m pytest -q` in this folder.
