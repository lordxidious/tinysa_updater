# Troubleshooting

What each message means, and what to do.

## Messages From the tinySA

| MESSAGE | WHAT TO DO |
|---|---|
| A keypad is open on the tinySA screen | Close the keypad on the tinySA, then try again. |
| The tinySA is in USB DISK mode | Touch the tinySA's screen to leave USB DISK mode, then try again. |
| The tinySA is installing firmware | Wait until it restarts. |
| The tinySA did not finish the command in time | Try again. |

## Messages During an Update

| MESSAGE | WHAT TO DO |
|---|---|
| The SD card did not show up as a drive | Check that a card is in the tinySA, then try again. |
| The file on the SD card does not match the download | The card may be failing. Try another card. |
| The tinySA did not leave USB DISK mode | Touch its screen, then try again. |
| The tinySA did not come back after the update | Unplug it, turn it off and on, then press RECONNECT. |
| Timed out. Nothing was installed. | Press UPDATE FIRMWARE to try again. |

## Windows Defender Flags the App

| WHAT YOU SEE | WHAT TO DO |
|---|---|
| Trojan, "executes commands from an attacker" | It is a false positive. In Windows Security, open Protection history, pick it and press Restore. |

Why it is a false positive:

- setup.bat builds the app on your PC from the source in this repo. Nothing prebuilt is downloaded.
- The app is one file made by PyInstaller. PyInstaller's own team says antivirus hits on such files are false positives and should be reported to the antivirus maker: [PyInstaller antivirus note](https://github.com/pyinstaller/pyinstaller/blob/develop/.github/ISSUE_TEMPLATE/antivirus.md).
- PyInstaller also says windowed apps like this one are flagged more often, only because malware built with PyInstaller uses that mode too.
- Report the file to Microsoft as "Incorrectly detected as malware" at [Microsoft file submission](https://www.microsoft.com/en-us/wdsi/filesubmission).
