"""Pure-Python zero-dependency %PDF-1.4 document builder."""

from __future__ import annotations

import textwrap

_PAGE_WIDTH = 612
_PAGE_HEIGHT = 792
_MARGIN_X = 50
_TOP_Y = 742
_BOTTOM_Y = 54
_TITLE_FONT_SIZE = 14
_BODY_FONT_SIZE = 10
_LINE_HEIGHT = 14
_MAX_CHARS_PER_LINE = 90


def _sanitize_pdf_text(text: str) -> str:
    """Normalize text for Helvetica WinAnsiEncoding and escape PDF string literals."""
    normalized = text.replace("\r", " ").replace("\n", " ").replace("\t", "    ")
    latin1_safe = normalized.encode("latin-1", errors="replace").decode("latin-1")
    return (
        latin1_safe.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
    )


def _wrap_lines(lines: list[str], width: int = _MAX_CHARS_PER_LINE) -> list[str]:
    """Wrap long lines to fit within page margins while preserving blank lines."""
    wrapped: list[str] = []
    for raw_line in lines:
        if not raw_line.strip():
            wrapped.append("")
            continue
        chunks = textwrap.wrap(
            raw_line,
            width=width,
            break_long_words=True,
            break_on_hyphens=False,
        )
        wrapped.extend(chunks or [""])
    return wrapped


def _paginate_lines(wrapped_lines: list[str]) -> list[list[str]]:
    """Split wrapped lines into pages, reserving header space on the first page."""
    first_page_capacity = max(1, (_TOP_Y - 28 - _BOTTOM_Y) // _LINE_HEIGHT)
    other_page_capacity = max(1, (_TOP_Y - _BOTTOM_Y) // _LINE_HEIGHT)

    if not wrapped_lines:
        return [[]]

    pages: list[list[str]] = [wrapped_lines[:first_page_capacity]]
    idx = first_page_capacity
    while idx < len(wrapped_lines):
        pages.append(wrapped_lines[idx : idx + other_page_capacity])
        idx += other_page_capacity
    return pages


def _build_page_stream(
    title: str,
    page_lines: list[str],
    page_number: int,
    total_pages: int,
) -> bytes:
    """Build a PDF content stream for a single page."""
    commands: list[str] = ["BT"]
    y = _TOP_Y

    if page_number == 1:
        commands.append(f"/F2 {_TITLE_FONT_SIZE} Tf")
        commands.append(f"1 0 0 1 {_MARGIN_X} {y} Tm")
        commands.append(f"({_sanitize_pdf_text(title)}) Tj")
        y -= 28

    commands.append(f"/F1 {_BODY_FONT_SIZE} Tf")
    for line in page_lines:
        if line:
            commands.append(f"1 0 0 1 {_MARGIN_X} {y} Tm")
            commands.append(f"({_sanitize_pdf_text(line)}) Tj")
        y -= _LINE_HEIGHT

    footer = f"Page {page_number} of {total_pages}"
    commands.append("/F1 9 Tf")
    commands.append(f"1 0 0 1 {_MARGIN_X} 32 Tm")
    commands.append(f"({_sanitize_pdf_text(footer)}) Tj")
    commands.append("ET")

    return ("\n".join(commands) + "\n").encode("latin-1")


def build_simple_pdf(title: str, lines: list[str]) -> bytes:
    """Generate a valid multi-page %PDF-1.4 document with Helvetica text."""
    wrapped = _wrap_lines(lines)
    pages = _paginate_lines(wrapped)
    total_pages = len(pages)

    # Objects:
    # 1: Catalog, 2: Pages, 3: Helvetica (/F1), 4: Helvetica-Bold (/F2)
    # 5..: Alternating Page and Content objects for each page
    objects: dict[int, bytes] = {}
    page_obj_ids: list[int] = []

    next_id = 5
    for page_idx, page_lines in enumerate(pages, start=1):
        page_id = next_id
        content_id = next_id + 1
        next_id += 2
        page_obj_ids.append(page_id)

        stream_bytes = _build_page_stream(title, page_lines, page_idx, total_pages)
        objects[page_id] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {_PAGE_WIDTH} {_PAGE_HEIGHT}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")
        objects[content_id] = (
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"endstream"
        )

    kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[2] = f"<< /Type /Pages /Kids [{kids_str}] /Count {total_pages} >>".encode("ascii")
    objects[3] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    objects[4] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>"

    total_objects = len(objects)
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: dict[int, int] = {}

    for obj_id in range(1, total_objects + 1):
        offsets[obj_id] = len(out)
        out.extend(f"{obj_id} 0 obj\n".encode("ascii"))
        out.extend(objects[obj_id])
        out.extend(b"\nendobj\n")

    xref_offset = len(out)
    out.extend(f"xref\n0 {total_objects + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for obj_id in range(1, total_objects + 1):
        out.extend(f"{offsets[obj_id]:010d} 00000 n \n".encode("ascii"))

    out.extend(
        (
            f"trailer\n<< /Size {total_objects + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(out)
