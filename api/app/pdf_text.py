# _Lines, _as_before() and _own_letters() hold lines of pypdf 7.1.0, changed to fit:
#
# Copyright (c) 2006, Mathieu Fenniak
# Copyright (c) 2007, Ashish Kulkarni <kulkarni.ashish@gmail.com>
#
# All rights reserved.
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are
# met:
#
# * Redistributions of source code must retain the above copyright notice,
# this list of conditions and the following disclaimer.
# * Redistributions in binary form must reproduce the above copyright notice,
# this list of conditions and the following disclaimer in the documentation
# and/or other materials provided with the distribution.
# * The name of the author may not be used to endorse or promote products
# derived from this software without specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
# ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT OWNER OR CONTRIBUTORS BE
# LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
# CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
# SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
# INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
# CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
# ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
# POSSIBILITY OF SUCH DAMAGE.
"""A page's text as pypdf 7.1.0 gave it.

A document's stored page text is compared exactly with a fresh reading of the file. Since
7.1.0, pypdf compares a move of the text position only when text follows it, and measures
spaces and widths differently, so two cells of a row can run together: "12" and "5" read
as "125". `_Lines` works out each space and each line break by 7.1.0's own steps, inside
pypdf's own reading of a page, so pypdf still decides which forms are read and how often.

Keep every sum as it is written here. Numbers added in another order, or divided and
multiplied back, differ in the last binary digit, and a gap that is exactly at the limit
then loses its space.

It relies on names private to pypdf, whose version the lock files fix. An update of pypdf
is a change of its own: a name that is gone fails at once, and the stored-text tests fail
if one of them does something else.
"""

from types import FunctionType
from typing import Any

from pypdf import PageObject, _page
from pypdf._cmap import _glyph_name_to_unicode, _parse_encoding
from pypdf._codecs.core_font_metrics import CORE_FONT_METRICS
from pypdf._text_extraction import crlf_space_check, get_display_str
from pypdf._text_extraction._text_extractor import TextExtraction
from pypdf.generic import ArrayObject, DictionaryObject, NullObject, StreamObject
from pypdf.generic._font import Font


class _Lines(TextExtraction):
    """pypdf's builder of the text of one page or one form, with 7.1.0's own steps.

    Every orientation is read and nobody visits the text, so 7.1.0's lines for those two
    are left out.
    """

    def __init__(self) -> None:
        super().__init__()
        # Half the width of the current font's space, in thousandths of the font size. As
        # in 7.1.0, Q brings back the font and its size, but not this.
        self._space_width = 500.0
        # Right after a Tf, a word gap is a gap in either the previous or the new font.
        self._previous_font_space: float | None = None
        self._encodings: dict[int, str | dict[int, str]] = {}  # by the id of the font

    def initialize_extraction(self, *args: Any, **kwargs: Any) -> None:
        super().initialize_extraction(*args, **kwargs)
        # pypdf made these fonts for this page or form alone, so they can be changed.
        for name, font in list(self.fonts.items()):
            try:
                self._encodings[id(font)] = _as_before(font, self.font_resources[name])
            except TypeError:  # its flags are needed and are no number: left out, as before
                del self.fonts[name], self.font_resources[name]

    def process_operation(self, operator: bytes, operands: list[Any]) -> None:
        if operator in self.operation_handlers:
            str_widths = self.operation_handlers[operator](operands)
            # A move is compared at once, not only when text follows it.
            if operator in (b"Td", b"Tm", b"T*", b"Tj"):
                self._compare(str_widths or 0.0)

    def process_tj_offset(self, offset: float) -> None:
        str_widths = self._actual_str_size["str_widths"] - offset * self.font_size
        previous = self.text or self.output
        if -offset >= self._space_width * 0.95 and previous and previous[-1] not in " \n":
            self.process_operation(b"Tj", [" "])
        self._actual_str_size["str_widths"] = str_widths

    def _compare(self, str_widths: float) -> None:
        space_width = self.font_size * self._space_width
        if self._previous_font_space is not None:
            space_width = min(space_width, self._previous_font_space)
        self.text, self.output, self.cm_prev, self.tm_prev, self._line_span = crlf_space_check(
            self.text,
            (self.cm_prev, self.tm_prev),
            (self.cm_matrix, self.tm_matrix),
            (self.memo_cm, self.memo_tm),
            self.font_resource,
            self.orientations,
            self.output,
            self.font_size,
            None,
            str_widths,
            self.compute_str_widths(space_width),
            self._actual_str_size["str_height"],
            self._line_span,
        )

    def _handle_tf(self, operands: list[Any]) -> None:
        if self.text != "":
            self._previous_font_space = self.font_size * self._space_width
        super()._handle_tf(operands)
        self._space_width = self.font.space_width / 2

    def _handle_tj_operation(self, operands: list[Any]) -> float:
        if not operands or not isinstance(operands[0], str | bytes):
            return 0.0
        self._previous_font_space = None
        shown, font = operands[0], self.font
        if isinstance(shown, str):
            codes = letters = shown
            self.text += shown
        else:
            codes = letters = font.decode(shown)
            encoding = self._encodings.get(id(font), font.encoding)
            if isinstance(encoding, dict):
                letters = "".join(encoding.get(ord(code), code) for code in codes)
            self.text, self.rtl_dir, completed = get_display_str(
                self.text,
                self.cm_matrix,
                self.tm_matrix,
                self.font_resource,
                font,
                codes,
                self.font_size,
                self.rtl_dir,
                None,
            )
            self.output += completed
        glyphs, default = font.character_widths, font.character_widths["default"]
        widths = 0.0
        for code in codes:
            widths += font.space_width if code == font.space_char else glyphs.get(code, default)
        # Word spacing and horizontal scaling do not count, and letter spacing counts once
        # for each letter of the text: one code can give several.
        self._actual_str_size["str_widths"] += (
            widths * self.font_size + 1000 * self.char_spacing * len(letters)
        )
        self._actual_str_size["str_height"] = self.font_size
        return 0.0


def _as_before(font: Font, resource: DictionaryObject) -> str | dict[int, str]:
    """Gives a font the widths 7.1.0 gave it and returns the encoding it counted letters by.

    The letters of the text stay pypdf's.
    """
    encoding, known = font.encoding, font.character_map
    descriptor = resource.get("/FontDescriptor", NullObject()).get_object()
    if not isinstance(descriptor, DictionaryObject):
        descriptor = DictionaryObject()
    program = descriptor.get("/FontFile", NullObject()).get_object()
    own_table = font.sub_type == "Type1" and isinstance(program, StreamObject)
    name = resource.get("/BaseFont", NullObject()).get_object()
    if own_table or name in ("/Symbol", "/ZapfDingbats"):
        # The program's own table of letters was a map of the font's codes, as /ToUnicode is.
        # pypdf now puts it into the encoding, or leaves it out. Its data is not kept in memory.
        if own_table and "/ToUnicode" not in resource:
            known = _own_letters(program._get_data_without_caching())
        plain = DictionaryObject(resource)
        plain.pop("/FontDescriptor", None)
        # The name of the font chose the table only without an /Encoding, not with an empty one.
        if "/Encoding" in plain:
            plain.pop("/BaseFont", None)
        encoding = _parse_encoding(plain)
        if isinstance(encoding, dict):
            encoding |= {code: chr(code) for code in range(256) if chr(code) in known}
        font.space_char = Font._get_space_char(encoding, known)

    widths: dict[str, Any] = {}
    default, flags = None, font.font_descriptor.flags
    if font.sub_type in ("Type1", "MMType1", "TrueType", "Type3"):
        if font.interpretable:
            if "/Widths" in resource:
                # Whole numbers, for a Type3 font too, and there not scaled by /FontMatrix.
                Font._collect_tt_t1_character_widths(resource, known, encoding, widths)
            elif font.name in CORE_FONT_METRICS and isinstance(encoding, dict):
                core = CORE_FONT_METRICS[font.name].character_widths
                widths = {chr(code): core[name] for code, name in encoding.items() if name in core}
            default = descriptor.get("/MissingWidth")
    else:
        widths = font.character_widths
        del widths["default"]
        descendants = resource.get("/DescendantFonts", NullObject()).get_object()
        if isinstance(descendants, ArrayObject) and descendants:
            first = descendants[0].get_object()
            default = first.get("/DW") if isinstance(first, DictionaryObject) else None
    # Also a default width that is written as a reference, or is below zero.
    default = default.get_object() if default is not None else 0
    if isinstance(default, int | float) and default != 0:
        widths["default"] = default
    else:
        Font._add_default_width(widths, flags, font.space_char)
    font.character_widths = widths
    # 200 for a font with no width for a space. 7.1.0 looked at the font's flags first.
    font.space_width = widths.get(font.space_char, 0) or flags & 0 or 200.0
    return encoding


def _own_letters(program: bytes) -> dict[str, str]:
    """The table of letters in the readable part of a Type 1 font program."""
    letters = {}
    _, _, table = program.partition(b"eexec\n")[0].partition(b"/Encoding")
    for line in table.partition(b"/Encoding")[0].replace(b"\r", b"\n").split(b"\n"):
        words = [word for word in line.split(b" ") if word]
        if not line.startswith(b"dup") or len(words) < 3 or words[3:4] not in ([], [b"put"]):
            continue
        try:
            code = chr(int(words[1]))
        except (ValueError, OverflowError):
            continue
        if letter := _glyph_name_to_unicode(words[2].decode("latin-1")):
            letters[code] = letter
    return letters


class _Font(Font):
    """pypdf's font, without the widths that `_as_before` sets.

    For them pypdf needs the flags of every font, and leaves out a font whose flags are no
    whole number. 7.1.0 needed them only if the font does not give the width of a space and
    the width of a letter that it does not list.
    """

    @staticmethod
    def _add_default_width(current_widths: dict[str, float], flags: int, space_char: str) -> None:
        current_widths["default"] = 0.0

    @staticmethod
    def _add_space_width(character_widths: dict[str, float], flags: int, space_char: str) -> float:
        return 0.0


def _create_fonts(resources: DictionaryObject) -> dict[str, Font]:
    names = vars(_page) | {"Font": _Font}
    fonts: dict[str, Font] = FunctionType(_page._create_fonts.__code__, names)(resources)
    return fonts


class _Reader(PageObject):
    """pypdf's reading of a page and of its forms, with `_Lines` building the text.

    pypdf's function is run with its own set of names, so nothing pypdf shares is changed:
    other code, and other threads, read as before.
    """

    _extract_text = FunctionType(
        PageObject._extract_text.__code__,
        vars(_page) | {"TextExtraction": _Lines, "_create_fonts": _create_fonts},
        argdefs=PageObject._extract_text.__defaults__,
        kwdefaults=PageObject._extract_text.__kwdefaults__,
    )


def page_text(page: PageObject) -> str:
    """The page's text. The page is not changed."""
    text: str = _Reader(page.pdf)._extract_text(page, page.pdf)
    return text
