"""Turn the HTML from agrilink/reports.py into a PDF file with Qt's own printing support
(no extra library needed)."""
from __future__ import annotations

from PyQt6.QtCore import QMarginsF
from PyQt6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument

from agrilink.errors import RepositoryError


def write_pdf(html: str, path: str) -> None:
    """Save the HTML as an A4 PDF at ``path``."""
    if not path.lower().endswith(".pdf"):
        path += ".pdf"
    try:
        writer = QPdfWriter(path)
        writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        writer.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Unit.Millimeter)
        document = QTextDocument()
        document.setHtml(html)
        printer = getattr(document, "print", None) or document.print_     # name differs between Qt bindings
        printer(writer)
        del writer, document                         # closing the writer is what finishes the PDF file
    except OSError as exc:                       # folder not writable, file open in another program ...
        raise RepositoryError(f"Could not save the PDF: {exc}") from exc
