"""Builds the How-To PDF from the screenshots of the window test run (TSA_SHOTS folder)."""

import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image,
    KeepTogether,
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Table,
    TableStyle,
)

SHOTS = Path(sys.argv[1])
OUT = Path(sys.argv[2])
INK = colors.HexColor("#1f1f1d")
MUTED = colors.HexColor("#6b6a64")
ACCENT = colors.HexColor("#185fa5")

h1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=INK,
                    spaceAfter=4)
sub = ParagraphStyle("sub", fontName="Helvetica", fontSize=10.5, leading=14, textColor=MUTED,
                     spaceAfter=14)
h2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=14, leading=18, textColor=ACCENT,
                    spaceBefore=12, spaceAfter=6)
body = ParagraphStyle("body", fontName="Helvetica", fontSize=10.5, leading=14.5, textColor=INK,
                      alignment=TA_LEFT, spaceAfter=6)
small = ParagraphStyle("small", parent=body, fontSize=9, leading=12, textColor=MUTED)
cap = ParagraphStyle("cap", parent=small, spaceBefore=3, spaceAfter=10)


def steps(items):
    return ListFlowable([ListItem(Paragraph(t, body), leftIndent=14) for t in items],
                        bulletType="1", leftIndent=16, bulletFontName="Helvetica-Bold",
                        bulletFontSize=10.5)


def shot(name, caption, width=4.3 * inch):
    p = SHOTS / name
    from PIL import Image as PImage
    w, h = PImage.open(p).size
    return KeepTogether([Image(str(p), width=width, height=width * h / w),
                         Paragraph(caption, cap)])


def table(rows, widths):
    t = Table(rows, colWidths=widths, hAlign="LEFT")
    t.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9.5),
        ("FONT", (0, 1), (-1, -1), "Helvetica", 9.5),
        ("TEXTCOLOR", (0, 0), (-1, 0), MUTED),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
    ]))
    return t


def P(t):
    return Paragraph(t, body)


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(0.9 * inch, 0.55 * inch, "tinySA Updater 1.0.9 - How-To")
    canvas.drawRightString(letter[0] - 0.9 * inch, 0.55 * inch, f"Page {doc.page}")
    canvas.restoreState()


story = [
    Paragraph("tinySA Updater", h1),
    Paragraph("How-To, version 1.0.9. For the tinySA Ultra and Ultra+ (ZS405, ZS406, ZS407) on Windows.", sub),

    Paragraph("1. What It Does", h2),
    P("<b>Update Firmware.</b> Finds the newest tinySA Ultra firmware on the official firmware page, downloads "
      "and checks it, puts it on the tinySA's SD card, lets the tinySA check it, installs it, waits for the "
      "restart and confirms the new version. Settings and calibration are kept. The refresh button beside "
      "LATEST FIRMWARE looks up the newest firmware again."),
    P("<b>One-Time Update.</b> Firmware older than v1.4-252 cannot update from the SD card. For it, UPDATE "
      "FIRMWARE runs a one-time update over USB instead (section 4). After that, every update uses the SD card."),
    P("<b>SD Card.</b> Lists the files on the tinySA's SD card and copies the ones you tick to a folder on the "
      "PC. An older copy is never overwritten: a second copy gets _1, _2 and so on. DELETE removes "
      "ticked files from the card after you confirm."),
    P("<b>First-Use Setup.</b> SET CLOCK, CALIBRATE TOUCH, PRESETS and ULTRA MODE get a new tinySA ready, and FACTORY RESET "
      "puts it back to how it shipped."),

    Paragraph("2. Install Or Rebuild", h2),
    steps([
        "Open Documents\\tinySA\\tinySA Updater and double-click <b>setup.bat</b>.",
        "It installs Python 3.15.2 and the pinned packages if they are missing, runs lint and every test, builds "
        "the app, installs it and puts the <b>tinySA Updater</b> shortcut on the Desktop.",
        "A red FAILED line names what stopped it. Send me that window.",
    ]),
    P("<b>build.bat</b> opens the builder menu: BUILD APP, RUN FROM SOURCE, RUN TESTS, CHECK AND INSTALL "
      "REQUIREMENTS, OPEN OUTPUT FOLDER, CLEAN OLD BUILDS."),

    Paragraph("3. Use It", h2),
    steps([
        "Plug the tinySA in with USB and turn it on. Close tinySA-App if it is open.",
        "Open <b>tinySA Updater</b> from the Desktop. It connects by itself.",
    ]),
    shot("1_connected.png", "Connected. LATEST FIRMWARE turns amber when a newer version exists. (Pictures are "
         "from a test run against a simulated tinySA; on your Dell, SAVE TO shows Documents\\tinySA.)"),
    KeepTogether([Paragraph("Copy Files", h2),
                  steps(["Click a file's row to tick it.", "Press <b>COPY</b>, or <b>COPY ALL</b>.",
                         "CHANGE FOLDER picks where they go; OPEN FOLDER shows them."])]),
    shot("2_files_copied.png", "Two files ticked and copied."),
    KeepTogether([Paragraph("Delete Files", h2),
                  steps(["Tick the files to delete.", "Press <b>DELETE</b>.",
                         "Check the names in the box, then press <b>DELETE</b>. Deleted files can't be recovered."])]),
    shot("10_delete_confirm.png", "The box names every file before anything is deleted."),
    Paragraph("Update The Firmware", h2),
    steps(["Press <b>UPDATE FIRMWARE</b>, then <b>INSTALL</b>.",
           "Keep the tinySA plugged in. It shows USB DISK MODE for a moment, installs and restarts.",
           "Wait until the window says <b>DONE: THE TINYSA RUNS V1.4-...</b>."]),
    shot("4_update_done.png", "Update finished and confirmed."),

    KeepTogether([Paragraph("Reset To Factory Defaults", h2),
                  steps(["Press <b>FACTORY RESET</b> at the bottom of the left panel.",
                         "Tick <b>ALSO RESET STORED PRESETS 1-4</b> and/or <b>ALSO DELETE EVERY FILE ON THE SD CARD</b> "
                         "if you want those too, then press <b>RESET</b>.",
                         "Settings and the startup preset go back to how the tinySA shipped (the same as the tinySA's own "
                         "STORE > FACTORY DEFAULTS). Factory calibration and firmware are never touched."])]),
    shot("12_reset_box.png", "The reset box. Nothing happens until RESET is pressed."),

    KeepTogether([Paragraph("Set The Clock", h2),
                  steps(["Press <b>SET CLOCK</b>. The tinySA's clock is set to the PC's time.",
                         "The window shows the time the tinySA reports back."])]),
    KeepTogether([Paragraph("Calibrate The Touch Screen", h2),
                  steps(["Press <b>CALIBRATE TOUCH</b>.",
                         "On the tinySA, tap the upper left corner, then the lower right corner.",
                         "The window says <b>TOUCH CALIBRATION SAVED ON THE TINYSA</b>."])]),
    KeepTogether([Paragraph("Presets", h2),
                  steps(["Press <b>PRESETS</b>.",
                         "Fill in START, STOP, RBW, ATTEN and LNA for the startup preset and presets 1 to 4. "
                         "Frequencies take Hz, kHz, MHz or GHz. RBW is AUTO or 0.2 to 850 kHz. ATTEN is AUTO or 0 to 31 dB.",
                         "Press <b>WRITE</b>. SAVE FILE and LOAD FILE keep a set on the PC.",
                         "If the window says <b>STOP LIMITED TO 900 MHZ</b>, press <b>ULTRA MODE</b>, "
                         "then write again."])]),
    shot("15_presets_box.png", "The presets box. Nothing is sent until WRITE is pressed."),
    KeepTogether([Paragraph("Ultra Mode", h2),
                  steps(["Press <b>ULTRA MODE</b>.",
                         "Read the limits. Tick <b>I UNDERSTAND AND ACCEPT THESE LIMITS</b>, then press <b>TURN ON</b>.",
                         "The window says <b>ULTRA MODE IS ON AND SAVED ON THE TINYSA</b>. "
                         "A firmware update can turn it off again; press ULTRA MODE again after one."])]),
    shot("18_ultra_box.png", "The Ultra mode box. TURN ON stays off until the limits are accepted."),

    Paragraph("4. One-Time Update (Firmware Older Than v1.4-252)", h2),
    steps([
        "Press <b>UPDATE FIRMWARE</b>, then <b>START</b>. The app downloads the firmware and checks it. The update "
        "tools (dfu-util and Zadig) are packed inside the app and checked against their fingerprints.",
        "When it says <b>WAITING FOR UPDATE MODE</b>: turn the tinySA off, hold the jog wheel in and turn it on. "
        "The screen stays black. Keep USB plugged in.",
        "The first time only, Zadig opens: make sure <b>STM32 BOOTLOADER</b> is picked, press <b>Install Driver</b>, "
        "then <b>Yes</b> in the Windows box.",
        "The app installs the firmware, waits for the restart and confirms the new version.",
    ]),
    P("Licenses of the packed tools: the licenses folder next to the app (LOCALAPPDATA\\Programs\\tinySA Updater)."),
    shot("8_one_time_waiting.png", "Waiting for the jog wheel step. CANCEL works until the install starts."),
    shot("7_one_time_done.png", "One-time update finished."),

    KeepTogether([Paragraph("5. If Something Goes Wrong", h2), table([
        ["What You See", "What To Do"],
        [Paragraph("COMx is in use by another program", small),
         Paragraph("Close tinySA-App or any other program using the tinySA, then press CONNECT.", small)],
        [Paragraph("The SD card did not show up as a drive", small),
         Paragraph("Check a card is in the tinySA, then press UPDATE FIRMWARE again.", small)],
        [Paragraph("A keypad is open on the tinySA screen", small),
         Paragraph("Close the keypad on the tinySA, then try again.", small)],
        [Paragraph("Battery is at ... mV", small),
         Paragraph("Charge the tinySA (it needs 3.5 V or more to update).", small)],
        [Paragraph("Timed out / The install did not finish", small),
         Paragraph("Press UPDATE FIRMWARE again. Update mode (jog wheel held at power on) always works.", small)],
        [Paragraph("The tinySA was unplugged", small),
         Paragraph("Plug it in again; the app reconnects by itself.", small)],
    ], [2.4 * inch, 4.2 * inch])]),

    KeepTogether([Paragraph("6. What Was Proven Where", h2),
    P("<b>Windows 11 with a real tinySA Ultra+ ZS407:</b> setup, lint, the unit and e2e tests, the build, the "
      "install and shortcut, the one-time update from v1.4-200 to v1.4-345, the SD card update, copy, delete, "
      "factory reset, SET CLOCK, CALIBRATE TOUCH, PRESETS and ULTRA MODE."),
    P("<b>Linux workspace only:</b> the refresh button beside LATEST FIRMWARE, new in 1.0.9."),
    P("<b>Ultra ZS405 and Ultra+ ZS406:</b> not tried on a real one yet.")]),
]

doc = SimpleDocTemplate(str(OUT), pagesize=letter, leftMargin=0.9 * inch, rightMargin=0.9 * inch,
                        topMargin=0.8 * inch, bottomMargin=0.85 * inch,
                        title="tinySA Updater How-To", author="David Fisk")
doc.build(story, onFirstPage=footer, onLaterPages=footer)
print(OUT)
