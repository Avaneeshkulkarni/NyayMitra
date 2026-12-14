"""Generate a crisp terminal-style animated demo GIF (docs/demo/nyayamitra_demo.gif)."""

from __future__ import annotations

import io
import struct
from pathlib import Path

# Compact 5x7 ASCII bitmap rows (5 bits wide, 7 rows tall) for crisp terminal rendering
_FONT_5X7: dict[str, tuple[int, ...]] = {
    " ": (0, 0, 0, 0, 0, 0, 0),
    ".": (0, 0, 0, 0, 0, 12, 12),
    ",": (0, 0, 0, 0, 0, 6, 12),
    ":": (0, 12, 12, 0, 12, 12, 0),
    "-": (0, 0, 0, 31, 0, 0, 0),
    ">": (16, 8, 4, 2, 4, 8, 16),
    "/": (1, 2, 4, 8, 16, 0, 0),
    "(": (4, 8, 16, 16, 16, 8, 4),
    ")": (4, 2, 1, 1, 1, 2, 4),
    "[": (14, 8, 8, 8, 8, 8, 14),
    "]": (14, 2, 2, 2, 2, 2, 14),
    "|": (4, 4, 4, 4, 4, 4, 4),
    "0": (14, 17, 19, 21, 25, 17, 14),
    "1": (4, 12, 4, 4, 4, 4, 14),
    "2": (14, 17, 1, 6, 8, 16, 31),
    "3": (31, 2, 4, 6, 1, 17, 14),
    "4": (2, 6, 10, 18, 31, 2, 2),
    "5": (31, 16, 30, 1, 1, 17, 14),
    "6": (6, 8, 16, 30, 17, 17, 14),
    "7": (31, 1, 2, 4, 8, 8, 8),
    "8": (14, 17, 17, 14, 17, 17, 14),
    "9": (14, 17, 17, 15, 1, 2, 12),
    "A": (14, 17, 17, 31, 17, 17, 17),
    "B": (30, 17, 17, 30, 17, 17, 30),
    "C": (14, 17, 16, 16, 16, 17, 14),
    "D": (30, 17, 17, 17, 17, 17, 30),
    "E": (31, 16, 16, 30, 16, 16, 31),
    "F": (31, 16, 16, 30, 16, 16, 16),
    "G": (14, 17, 16, 23, 17, 17, 15),
    "H": (17, 17, 17, 31, 17, 17, 17),
    "I": (14, 4, 4, 4, 4, 4, 14),
    "J": (7, 2, 2, 2, 2, 18, 12),
    "K": (17, 18, 20, 24, 20, 18, 17),
    "L": (16, 16, 16, 16, 16, 16, 31),
    "M": (17, 27, 21, 21, 17, 17, 17),
    "N": (17, 25, 21, 19, 17, 17, 17),
    "O": (14, 17, 17, 17, 17, 17, 14),
    "P": (30, 17, 17, 30, 16, 16, 16),
    "Q": (14, 17, 17, 17, 21, 18, 13),
    "R": (30, 17, 17, 30, 20, 18, 17),
    "S": (15, 16, 16, 14, 1, 1, 30),
    "T": (31, 4, 4, 4, 4, 4, 4),
    "U": (17, 17, 17, 17, 17, 17, 14),
    "V": (17, 17, 17, 17, 17, 10, 4),
    "W": (17, 17, 17, 21, 21, 27, 17),
    "X": (17, 17, 10, 4, 10, 17, 17),
    "Y": (17, 17, 10, 4, 4, 4, 4),
    "Z": (31, 1, 2, 4, 8, 16, 31),
}


def _lzw_compress(indices: bytes, min_code_size: int = 2) -> bytes:
    """GIF LZW encoder (4-color palette -> min_code_size=2)."""
    clear_code = 1 << min_code_size
    eoi_code = clear_code + 1
    code_size = min_code_size + 1
    next_code = eoi_code + 1
    table: dict[bytes, int] = {bytes([i]): i for i in range(clear_code)}

    out = bytearray()
    bit_buf = 0
    bit_count = 0

    def emit(code: int) -> None:
        nonlocal bit_buf, bit_count
        bit_buf |= code << bit_count
        bit_count += code_size
        while bit_count >= 8:
            out.append(bit_buf & 0xFF)
            bit_buf >>= 8
            bit_count -= 8

    emit(clear_code)
    prefix = bytes([indices[0]])
    for b in indices[1:]:
        cand = prefix + bytes([b])
        if cand in table:
            prefix = cand
        else:
            emit(table[prefix])
            if next_code < 4096:
                table[cand] = next_code
                next_code += 1
                if next_code > (1 << code_size) and code_size < 12:
                    code_size += 1
            else:
                emit(clear_code)
                table = {bytes([i]): i for i in range(clear_code)}
                code_size = min_code_size + 1
                next_code = eoi_code + 1
            prefix = bytes([b])
    emit(table[prefix])
    emit(eoi_code)
    if bit_count > 0:
        out.append(bit_buf & 0xFF)
    return bytes(out)


def _render_frame(lines: list[tuple[int, str]], width: int = 560, height: int = 260) -> bytes:
    buf = bytearray([0] * (width * height))
    # Header bar (color index 3)
    for y in range(28):
        for x in range(width):
            buf[y * width + x] = 3
    _draw_text(buf, width, 12, 8, "NYAYAMITRA MCP + RAG DEMO (INFORMATIONAL ONLY)", color=1)

    y_pos = 42
    for color, text in lines:
        _draw_text(buf, width, 14, y_pos, text, color=color)
        y_pos += 18
    return bytes(buf)


def _draw_text(buf: bytearray, width: int, x0: int, y0: int, text: str, color: int) -> None:
    x = x0
    for ch in text.upper():
        glyph = _FONT_5X7.get(ch, _FONT_5X7[" "])
        for row_idx, bits in enumerate(glyph):
            py = y0 + row_idx * 2
            for col_idx in range(5):
                if bits & (1 << (4 - col_idx)):
                    px = x + col_idx * 2
                    for dy in (0, 1):
                        for dx in (0, 1):
                            if 0 <= px + dx < width and (py + dy) * width + px + dx < len(buf):
                                buf[(py + dy) * width + px + dx] = color
        x += 12


def generate_gif(output_path: Path) -> None:
    """Write animated GIF89a showcasing NyayaMitra workflows."""
    width, height = 560, 260
    frames_spec: list[list[tuple[int, str]]] = [
        [
            (2, "> UV RUN PYTHON -M DOCS.DEMO.WALKTHROUGH"),
            (1, "SEEDING INDIA CODE, SC JUDGMENTS, MYSCHEME..."),
            (2, "INDEXED: 9 STATUTES, 22 SC CASES, 10 SCHEMES"),
        ],
        [
            (2, "> SEARCH_STATUTES: RTI ACT SECTION 7"),
            (1, "[RTI ACT 2005, SECTION 7]"),
            (1, "STANDARD DISPOSAL: 30 DAYS | LIFE/LIBERTY: 48 HOURS"),
            (2, "CITATION VERIFIED: YES | NOT LEGAL ADVICE."),
        ],
        [
            (2, "> COMPARE_OLD_NEW_LAW: IPC 302 -> BNS 103"),
            (1, "IPC 302 -> BNS 2023 SECTION 103 (MODIFIED)"),
            (1, "ADDS BNS 103(2) MOB LYNCHING PROVISION"),
            (2, "SOURCE: INDIA CODE CONCORDANCE TABLE"),
        ],
        [
            (2, "> CHECK_SCHEME_ELIGIBILITY: AGE 28, MH, FEMALE"),
            (1, "MATCHED: MAJHI LADKI BAHIN YOJANA (RS 1500/MO)"),
            (1, "MATCHED: AYUSHMAN BHARAT PM-JAY (RS 5 LAKH)"),
            (1, "MATCHED: STAND-UP INDIA SCHEME"),
        ],
        [
            (2, "> ANALYZE_CONTRACT + VERIFY_CITATION"),
            (3, "HIGH RISK: POST-EXIT NON-COMPETE (ICA SEC 27)"),
            (1, "HIGH RISK: UNCAPPED INDEMNITY CLAUSE"),
            (2, "ALL CITATIONS VERIFIED. INFORMATIONAL ONLY."),
        ],
    ]

    # 4-color palette: 0=slate-900, 1=slate-100, 2=emerald-400, 3=blue-800/amber
    palette = bytes(
        [
            15, 23, 42,      # 0: dark bg
            241, 245, 249,   # 1: light text
            52, 211, 153,    # 2: emerald accent
            30, 64, 175,     # 3: header / highlight
        ]
    )

    out = io.BytesIO()
    out.write(b"GIF89a")
    # Logical screen descriptor: width, height, GCT flag (1), color res (1), sort (0), size of GCT (1 -> 4 colors)
    out.write(struct.pack("<HHBBB", width, height, 0x91, 0, 0))
    out.write(palette)
    # Netscape looping extension (loop forever)
    out.write(b"\x21\xFF\x0BNETSCAPE2.0\x03\x01\x00\x00\x00")

    for spec in frames_spec:
        pixels = _render_frame(spec, width=width, height=height)
        compressed = _lzw_compress(pixels, min_code_size=2)
        # Graphic Control Extension: delay 180 (1.8 seconds)
        out.write(b"\x21\xF9\x04\x00")
        out.write(struct.pack("<HB", 180, 0))
        out.write(b"\x00")
        # Image Descriptor
        out.write(struct.pack("<BHHHHB", 0x2C, 0, 0, width, height, 0))
        out.write(b"\x02")  # LZW minimum code size
        for i in range(0, len(compressed), 255):
            chunk = compressed[i : i + 255]
            out.write(bytes([len(chunk)]))
            out.write(chunk)
        out.write(b"\x00")

    out.write(b"\x3B")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(out.getvalue())


if __name__ == "__main__":
    generate_gif(Path(__file__).resolve().parent / "nyayamitra_demo.gif")
