"""Writes small PDF files, so that every test shows exactly what is on the page."""

from pathlib import Path

LEFT = 60
LINE = 16  # from one line to the next
TABLE_ROW = 20
TABLE_COLUMN = 120


class PdfPage:
    """A page that is written from top to bottom."""

    def __init__(self) -> None:
        self.commands: list[str] = []
        self.crop = ""  # shows only a part of the page, such as "0 0 300 842"
        self.settings = ""  # others, such as "/Rotate 90"
        self._y = 720.0

    def write(self, *lines: str, size: int = 11, space: float = 0) -> "PdfPage":
        """Write lines below each other. "space" is extra room before the first one."""
        self._y -= space
        for line in lines:
            self._text(LEFT, self._y, size, line)
            self._y -= max(LINE, size * 1.4)
        return self

    def space(self, points: float) -> "PdfPage":
        """Move down, or up with a negative number."""
        self._y -= points
        return self

    def footer(self, text: str) -> "PdfPage":
        self._text(LEFT, 30, 9, text)
        return self

    def table(self, *rows: tuple[str, ...]) -> "PdfPage":
        """Draw a table with lines around every cell."""
        self._y -= TABLE_ROW
        for row in rows:
            for column, text in enumerate(row):
                x = LEFT + column * TABLE_COLUMN
                self.commands.append(f"{x} {self._y} {TABLE_COLUMN} {TABLE_ROW} re S")
                self._text(x + 5, self._y + 6, 11, text)
            self._y -= TABLE_ROW
        return self

    def beside(self, text: str) -> "PdfPage":
        """Write to the right of the last table row."""
        self._text(LEFT + 3 * TABLE_COLUMN, self._y + TABLE_ROW + 6, 11, text)
        return self

    def at(self, x: float, y: float, text: str, size: int = 11) -> "PdfPage":
        """Write at any place, also beside the page."""
        self._text(x, y, size, text)
        return self

    def _text(self, x: float, y: float, size: int, text: str) -> None:
        self.commands.append(f"BT /F1 {size} Tf {x} {y} Td ({text}) Tj ET")


def save_pdf(path: Path, *pages: PdfPage, password: bool = False) -> Path:
    """Write the pages to a PDF file."""
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", ""]
    objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    kids = []
    for page in pages:
        content = "\n".join(page.commands)
        objects.append(f"<< /Length {len(content)} >>\nstream\n{content}\nendstream")
        objects.append(
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"{f'/CropBox [{page.crop}] ' if page.crop else ''}"
            f"{page.settings} "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {len(objects)} 0 R >>"
        )
        kids.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"

    text = "%PDF-1.4\n"
    places = []
    for number, content in enumerate(objects, 1):
        places.append(len(text))
        text += f"{number} 0 obj\n{content}\nendobj\n"
    table = len(text)
    text += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"
    text += "".join(f"{place:010} 00000 n \n" for place in places)
    secret = "<" + "00" * 32 + ">"
    lock = f"/Encrypt << /Filter /Standard /V 1 /R 2 /O {secret} /U {secret} /P -4 >>"
    lock += " /ID [<00> <00>]"
    text += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R {lock if password else ''} >>\n"
    text += f"startxref\n{table}\n%%EOF"
    path.write_text(text, encoding="latin-1", newline="\n")
    return path
