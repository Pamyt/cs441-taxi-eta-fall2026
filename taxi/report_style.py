"""Shared Times-family coursework typography; requires TeX font files."""
from pathlib import Path
import subprocess
import shutil

from reportlab.pdfbase import pdfmetrics

AUTHOR = "Jinwu Hu (jinwuhu2)"
MARGIN = 54
TEXT_WIDTH = 504
BODY_SIZE = 10
BODY_LEADING = 12
TITLE_SIZE = 14.4
SECTION_SIZE = 12
FONT = "CourseSerif"
BOLD = "CourseSerif-Bold"


def register_fonts():
    """Embed the same Times family used by the official NeurIPS template."""
    if FONT in pdfmetrics.getRegisteredFontNames():
        return
    aliases = [
        (FONT, "utmr8a"), (BOLD, "utmb8a"),
        ("CourseSerif-Italic", "utmri8a"), ("CourseSerif-BoldItalic", "utmbi8a"),
    ]
    for alias, stem in aliases:
        afm, pfb = subprocess.check_output(
            [(shutil.which("kpsewhich") or "/Library/TeX/texbin/kpsewhich"), stem + ".afm", stem + ".pfb"], text=True
        ).splitlines()
        face = pdfmetrics.EmbeddedType1Face(afm, pfb)
        pdfmetrics.registerTypeFace(face)
        pdfmetrics.registerFont(pdfmetrics.Font(alias, face.name, "WinAnsiEncoding"))
    pdfmetrics.registerFontFamily(FONT, normal=FONT, bold=BOLD,
                                  italic="CourseSerif-Italic",
                                  boldItalic="CourseSerif-BoldItalic")

