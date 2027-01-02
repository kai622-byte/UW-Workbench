"""Page text stays as pypdf 7.1.0 gave it, so that the text stored with a document still
matches it and the cells of a row are not run together."""

from __future__ import annotations

import io
import itertools
import json
import math
import re
import subprocess
import sys
import tracemalloc
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from app import pdf_text, storage
from app.agent import pdf as agent_pdf
from app.guide import passages
from app.intake import coverage, isolation, text
from app.pdf_text import page_text
from pypdf import PageObject, PdfReader, PdfWriter
from pypdf import _page as pypdf_page
from pypdf._text_extraction._text_extractor import TextExtraction
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    FloatObject,
    IndirectObject,
    NameObject,
    NullObject,
    NumberObject,
    StreamObject,
    TextStringObject,
)
from reportlab.pdfbase.pdfmetrics import stringWidth
from uw_synth.documents.pdf import PdfWriter as Sheet

# Each page's text as pypdf 7.1.0 itself read it: copied from a run of that version, not typed.
STORED: dict[str, str] = {
    "a_move_with_no_text_after_it": "12\n5\n",
    "a_larger_font_after_tm": "12 5",
    "a_larger_font_and_a_smaller_gap": "125",
    "a_smaller_font": "12 5",
    "a_larger_font_after_td": "12 5",
    "a_gap_of_0_49_of_a_space": "125",
    "a_gap_in_a_tj": "125 6",
    "two_gaps_in_a_row_in_a_tj": "12 5 6",
    "a_gap_before_any_font_is_set": "12",
    "a_move_before_any_font_is_set": "125",
    "word_spacing": "1 2 5",
    "horizontal_scaling": "12 5",
    "letter_spacing_and_one_code_as_three_letters": "/g15",
    "a_font_with_no_width_for_a_space": "12 5",
    "a_space_shown_in_a_font_with_no_width_for_it": "1 2 5",
    "a_default_width_below_zero": "55 5",
    "type3_widths": "12 5 7",
    "type3_widths_with_fractions": "12121212121212121212 5",
    "a_referenced_default_width": "125",
    "a_type1_font_with_its_own_table": "125 7",
    "a_type1_font_with_its_own_table_and_letter_spacing": "125 7",
    "a_code_with_zeros_in_the_fonts_own_table": "125 7",
    "a_code_with_a_sign_in_the_fonts_own_table": "125 7",
    "a_rule_in_a_form": "12\n5\n",
    "a_default_in_a_type3_font_that_gives_no_letters": "/q1/q1 /q1/q1",
    "a_default_beside_no_descendant": "AA AA",
    "a_default_in_a_descendant_of_a_simple_font": "abcd",
    "flags_that_are_null": "12 5",
    "flags_that_are_null_and_needed_for_a_letter": "\ufffd\ufffd\ufffd",
    "flags_that_are_null_and_needed_for_a_space": "\ufffd\ufffd \ufffd",
    "a_limit_that_outlives_q": "x\n125",
    "a_limit_forgotten_at_the_next_text": "12345",
    "two_font_changes_in_a_row": "125",
    "letter_spacing_on_a_second_text": "12345",
    "a_font_of_size_zero_after_a_text": "12 5 ",
    "right_to_left": "\u05d0\n\u05d1",
    "touching_amount": "Claim\nDescription\nPaid\nC-1\nSlip and fall at the loading dock\n12,500\n",
    "ruled_cells": "Drivers\nUnits\n12\n5\n",
    "two_columns": "Property\n- No frame buildings\nAuto\n- No delivery vehicles\n",
    "rotated": "Upright\n12\n5\nSideways\n34\n6\nUpside\n",
    "two_fonts": "Total\n1,250\n",
    "own_transformation": "Units\n12\n",
    "form": "Drivers\n12\n5\nEnd\n",
    "nested_forms": "Drivers\n12\n5\n7\n8\n3\n4\n",
    "self_drawing_form": "Drivers\n12\n5\n3\n4\n",
    "self_drawing_form_sharing_the_pages_resources": "Drivers\n12\n5\n3\n4\n",
    "broken_form": "Drivers\n12\n5\n",
    "broken_form_inside_a_good_one": "Drivers\n12\n5\n3\n4\n",
    "form_with_inherited_resources": "Drivers\n12\n5\n",
    "word_spacing_and_scaling": "a b c d e\nf g h i j",
    "moves_with_no_text_after": "12\n5\n34\n6\n78\n9\n",
}


# -- Pages as the sample writer draws them: a text object for each value ----------------------


def _width(words: str, font: str = "Helvetica") -> float:
    return float(stringWidth(words, font, 9))


def _touching_amount() -> bytes:
    sheet = Sheet("Loss run")
    sheet.put(46, "Claim")
    sheet.put(120, "Description")
    sheet.put(420, "Paid")
    sheet.down()
    words = "Slip and fall at the loading dock"
    sheet.put(46, "C-1")
    sheet.put(120, words)
    sheet.put(120 + _width(words), "12,500")
    return sheet.finish()


def _ruled_cells() -> bytes:
    sheet = Sheet("Table")
    sheet.put(46, "Drivers")
    sheet.put(120, "Units")
    sheet.down()
    sheet.put(110, "12", right=True)
    sheet.put(111, "5")
    sheet.canvas.setLineWidth(0.3)
    sheet.canvas.line(110.5, sheet.y - 2, 110.5, sheet.y + 23)
    return sheet.finish()


def _two_columns(mark: str = "") -> bytes:
    sheet = Sheet("Guide")
    sheet.put(46, "Property")
    sheet.put(226, "- No frame buildings")
    sheet.down()
    sheet.put(46, "Auto")
    sheet.put(226, "- No delivery vehicles" + mark)
    return sheet.finish()


def _rotated() -> bytes:
    sheet = Sheet("Rotated")
    sheet.put(46, "Upright")
    sheet.canvas.translate(300, 300)
    # Turned a quarter, then a half.
    for words in (("12", "5", "Sideways"), ("34", "6", "Upside")):
        sheet.canvas.rotate(90)
        sheet.canvas.setFont("Helvetica", 9)
        for x, word in zip((0, 10, 40), words, strict=True):
            sheet.canvas.drawString(x, 0, word)
    return sheet.finish()


def _two_fonts() -> bytes:
    sheet = Sheet("Fonts")
    sheet.put(46, "Total", bold=True)
    sheet.put(46 + _width("Total", "Helvetica-Bold"), "1,250")
    return sheet.finish()


def _own_transformation() -> bytes:
    sheet = Sheet("Scaled")
    sheet.canvas.translate(40, 60)
    sheet.canvas.scale(0.5, 0.5)
    sheet.put(46, "Units")
    sheet.put(46 + _width("Units"), "12")
    return sheet.finish()


# -- Pages put together object by object: what the sample writer does not draw ----------------


def _cells(*words: str, y: int = 700) -> bytes:
    """Cells ten points apart, each a text object ending in T* as ReportLab writes them."""
    return b"".join(
        b"BT /F1 9 Tf 10.8 TL 1 0 0 1 %d %d Tm (%s) Tj T* ET\n" % (50 + 10 * n, y, word.encode())
        for n, word in enumerate(words)
    )


class _Built:
    def __init__(self) -> None:
        self.writer = PdfWriter()
        self.page = self.writer.add_blank_page(612, 792)
        self.font = self.writer._add_object(
            DictionaryObject(
                {
                    NameObject("/Type"): NameObject("/Font"),
                    NameObject("/Subtype"): NameObject("/Type1"),
                    NameObject("/BaseFont"): NameObject("/Helvetica"),
                }
            )
        )
        self.more_fonts: dict[str, IndirectObject] = {}

    def resources(self, forms: dict[str, IndirectObject] | None = None) -> DictionaryObject:
        fonts = {"F1": self.font, **self.more_fonts}
        entries: dict[Any, Any] = {
            NameObject("/Font"): DictionaryObject(
                {NameObject(f"/{name}"): font for name, font in fonts.items()}
            )
        }
        if forms:
            entries[NameObject("/XObject")] = DictionaryObject(
                {NameObject(f"/{name}"): form for name, form in forms.items()}
            )
        return DictionaryObject(entries)

    def _add_form(self, stream: StreamObject) -> IndirectObject:
        stream[NameObject("/Type")] = NameObject("/XObject")
        stream[NameObject("/Subtype")] = NameObject("/Form")
        stream[NameObject("/BBox")] = ArrayObject(NumberObject(n) for n in (0, 0, 612, 792))
        return self.writer._add_object(stream)

    def form(
        self,
        content: bytes,
        forms: dict[str, IndirectObject] | None = None,
        *,
        resources: bool = True,
    ) -> IndirectObject:
        stream = DecodedStreamObject()
        stream.set_data(content)
        if resources:
            stream[NameObject("/Resources")] = self.resources(forms)
        return self._add_form(stream)

    def unreadable_stream(self) -> StreamObject:
        stream = StreamObject()
        stream._data = b"not a stream"
        stream[NameObject("/Filter")] = NameObject("/NoSuchDecode")
        return stream

    def broken_form(self) -> IndirectObject:
        stream = self.unreadable_stream()
        stream[NameObject("/Resources")] = self.resources()
        return self._add_form(stream)

    def file(
        self,
        content: bytes | StreamObject | NullObject | None,
        forms: dict[str, IndirectObject] | None = None,
        *,
        resources: bool | IndirectObject = True,
    ) -> bytes:
        if isinstance(content, bytes):
            stream = DecodedStreamObject()
            stream.set_data(content)
            content = stream
        if isinstance(content, StreamObject):
            self.page[NameObject("/Contents")] = self.writer._add_object(content)
        elif content is not None:
            self.page[NameObject("/Contents")] = content
        if resources is False:
            del self.page["/Resources"]
        else:
            self.page[NameObject("/Resources")] = (
                self.resources(forms) if resources is True else resources
            )
        data = io.BytesIO()
        self.writer.write(data)
        return data.getvalue()


def _form() -> bytes:
    built = _Built()
    form = built.form(_cells("12", "5", y=600))
    return built.file(_cells("Drivers") + b"/Fm0 Do\n" + _cells("End", y=500), {"Fm0": form})


def _nested_forms() -> bytes:
    built = _Built()
    inner = built.form(_cells("7", "8", y=550))
    outer = built.form(
        _cells("12", "5", y=600) + b"/Fm1 Do\n" + _cells("3", "4", y=500), {"Fm1": inner}
    )
    return built.file(_cells("Drivers") + b"/Fm0 Do\n", {"Fm0": outer})


def _self_drawing_form() -> bytes:
    built = _Built()
    form = built.form(_cells("12", "5", y=600) + b"/Fm0 Do\n" + _cells("3", "4", y=500))
    # Its own list of forms, not the page's, names it again.
    drawn: Any = form.get_object()
    drawn[NameObject("/Resources")] = built.resources({"Fm0": form})
    return built.file(_cells("Drivers") + b"/Fm0 Do\n", {"Fm0": form})


def _self_drawing_form_sharing_the_pages_resources() -> bytes:
    built = _Built()
    form = built.form(_cells("12", "5", y=600) + b"/Fm0 Do\n" + _cells("3", "4", y=500))
    shared = built.writer._add_object(built.resources({"Fm0": form}))
    drawn: Any = form.get_object()
    drawn[NameObject("/Resources")] = shared
    return built.file(_cells("Drivers") + b"/Fm0 Do\n", resources=shared)


def _broken_form() -> bytes:
    built = _Built()
    return built.file(
        _cells("Drivers") + b"/Fm0 Do\n" + _cells("12", "5", y=500), {"Fm0": built.broken_form()}
    )


def _broken_form_inside_a_good_one() -> bytes:
    built = _Built()
    outer = built.form(
        _cells("12", "5", y=600) + b"/Fm1 Do\n" + _cells("3", "4", y=500),
        {"Fm1": built.broken_form()},
    )
    return built.file(_cells("Drivers") + b"/Fm0 Do\n", {"Fm0": outer})


def _form_with_inherited_resources() -> bytes:
    built = _Built()
    form = built.form(_cells("12", "5", y=600), resources=False)
    parent = DictionaryObject({NameObject("/Resources"): built.resources()})
    drawn: Any = form.get_object()
    drawn[NameObject("/Parent")] = built.writer._add_object(parent)
    return built.file(_cells("Drivers") + b"/Fm0 Do\n", {"Fm0": form})


def _moves_with_no_text_after() -> bytes:
    """Tm, Td and TD to another line and back, the last with no step after it."""
    return _Built().file(
        b"BT /F1 9 Tf 1 0 0 1 50 700 Tm (12) Tj 1 0 0 1 50 680 Tm ET\n"
        b"BT /F1 9 Tf 1 0 0 1 60 700 Tm (5) Tj ET\n"
        b"BT /F1 9 Tf 50 650 Td (34) Tj 0 -12 Td ET\nBT /F1 9 Tf 60 650 Td (6) Tj ET\n"
        b"BT /F1 9 Tf 50 600 Td (78) Tj 0 -12 TD ET\nBT /F1 9 Tf 60 600 Td (9) Tj 0 -12 Td"
    )


def _word_spacing_and_scaling() -> bytes:
    built = _Built()
    return built.file(
        b"BT /F1 9 Tf 10.8 TL 5 Tw 150 Tz 1 0 0 1 50 700 Tm (a b c d) Tj "
        b"1 0 0 1 90 700 Tm (e) Tj ET\n"
        b'BT /F1 9 Tf 10.8 TL 1 0 0 1 50 650 Tm 5 1 (f g h i) " 1 0 0 1 90 639 Tm (j) Tj ET\n'
    )


def _chain_of_400_forms() -> bytes:
    built = _Built()
    form = built.form(_cells("bottom", y=400))
    for _ in range(399):
        form = built.form(_cells("a", "b", y=600) + b"/Fm Do\n", {"Fm": form})
    return built.file(_cells("Drivers") + b"/Fm Do\n", {"Fm": form})


# -- One page for each rule of 7.1.0 that the reader keeps -------------------------------------

WINANSI = NameObject("/WinAnsiEncoding")


def _number(value: float) -> FloatObject | NumberObject:
    return FloatObject(value) if isinstance(value, float) else NumberObject(value)


def _numbers(*values: float) -> ArrayObject:
    return ArrayObject(_number(value) for value in values)


def _dictionary(**entries: Any) -> DictionaryObject:
    return DictionaryObject({NameObject(f"/{key}"): value for key, value in entries.items()})


def _stream(content: bytes) -> StreamObject:
    stream = DecodedStreamObject()
    stream.set_data(content)
    return stream


def _font(subtype: str, **entries: Any) -> DictionaryObject:
    return _dictionary(Type=NameObject("/Font"), Subtype=NameObject(f"/{subtype}"), **entries)


def _differences(first: int, *names: str) -> DictionaryObject:
    return _dictionary(
        Type=NameObject("/Encoding"),
        BaseEncoding=WINANSI,
        Differences=ArrayObject([_number(first), *(NameObject(f"/{name}") for name in names)]),
    )


def _character_map(writer: PdfWriter, characters: dict[int, str], digits: int) -> IndirectObject:
    pairs = b"".join(
        b"<%0*X> <%s>\n" % (digits, code, words.encode("utf-16-be").hex().encode())
        for code, words in characters.items()
    )
    content = b"1 begincodespacerange <%s> <%s> endcodespacerange\n%d beginbfchar\n%sendbfchar" % (
        b"0" * digits,
        b"F" * digits,
        len(characters),
        pairs,
    )
    return writer._add_object(_stream(content))


def _helvetica(_: PdfWriter) -> DictionaryObject:
    return _font("Type1", BaseFont=NameObject("/Helvetica"), Encoding=WINANSI)


def _truetype(
    first: int, widths: list[int], encoding: Any = WINANSI, **entries: Any
) -> DictionaryObject:
    return _font(
        "TrueType",
        BaseFont=NameObject("/ABC+X"),
        Encoding=encoding,
        FirstChar=_number(first),
        LastChar=_number(first + len(widths) - 1),
        Widths=_numbers(*widths),
        **entries,
    )


def _one_code_three_letters(_: PdfWriter) -> DictionaryObject:
    # No standard glyph is named g1, so the code reads as the three letters "/g1".
    return _truetype(32, [250, *[500] * 58], _differences(65, "g1"))


def _no_width_for_a_space(_: PdfWriter) -> DictionaryObject:
    return _truetype(33, [500] * 90)


def _type3(writer: PdfWriter) -> DictionaryObject:
    return _font(
        "Type3",
        FontMatrix=_numbers(0.01, 0, 0, 0.01, 0, 0),
        FontBBox=_numbers(0, 0, 1, 1),
        CharProcs=DictionaryObject(),
        Encoding=_differences(65),
        FirstChar=_number(32),
        LastChar=_number(57),
        Widths=_numbers(25, *[50] * 25),
    )


def _type3_with_fractions(writer: PdfWriter) -> DictionaryObject:
    font = _type3(writer)
    font[NameObject("/Widths")] = _numbers(25, *[50.9] * 25)
    return font


def _descendant(writer: PdfWriter, default_width: Any) -> IndirectObject:
    return writer._add_object(
        _font(
            "CIDFontType2",
            BaseFont=NameObject("/Y"),
            DW=default_width,
            W=ArrayObject([_number(3), _numbers(250)]),
        )
    )


def _referenced_default_width(writer: PdfWriter) -> DictionaryObject:
    return _font(
        "Type0",
        BaseFont=NameObject("/Y"),
        Encoding=NameObject("/Identity-H"),
        ToUnicode=_character_map(writer, {3: " ", **{19 + n: str(n) for n in range(10)}}, 4),
        DescendantFonts=ArrayObject([_descendant(writer, writer._add_object(_number(1000)))]),
    )


def _flags_that_are_null(
    writer: PdfWriter, missing_width: int | None = 500, first: int = 32
) -> DictionaryObject:
    """7.1.0 left such a font out, unless it gave the width of a space and of the letters it
    does not list."""
    descriptor = _dictionary(Type=NameObject("/FontDescriptor"), Flags=NullObject())
    if missing_width:
        descriptor[NameObject("/MissingWidth")] = _number(missing_width)
    return _truetype(first, [250] + [556] * 90, FontDescriptor=writer._add_object(descriptor))


def _a_default_width_below_zero(writer: PdfWriter) -> DictionaryObject:
    descriptor = _descriptor(writer, _number(-100))
    return _truetype(32, [250] + [556] * 18, FontDescriptor=descriptor)


def _own_table(writer: PdfWriter, more: bytes = b"", code: bytes = b"33") -> DictionaryObject:
    """A Type 1 font with its own program, whose table of letters has the space at another code
    than the file says: 7.1.0 took the width of a space from there."""
    program = _stream(
        b"%%!PS-AdobeFont-1.0: X\n/Encoding 256 array\ndup %s /space put\n" % code
        + more
        + b"readonly def\ncurrentfile eexec\n"
    )
    font = _truetype(32, [278, 420, *[556] * 90])
    font[NameObject("/Subtype")] = NameObject("/Type1")
    font[NameObject("/FontDescriptor")] = writer._add_object(
        _dictionary(
            Type=NameObject("/FontDescriptor"),
            FontName=NameObject("/ABC+X"),
            Flags=_number(4),
            FontFile=writer._add_object(program.flate_encode()),
        )
    )
    return font


def _in_font(make: Callable[[PdfWriter], DictionaryObject], content: bytes) -> bytes:
    built = _Built()
    built.font = built.writer._add_object(make(built.writer))
    return built.file(content)


def _line(shown: bytes) -> bytes:
    return b"BT /F1 10 Tf 50 700 Td " + shown + b" ET"


# A cell that ends in T*, then its neighbour in a text object of its own.
_NEIGHBOURS = b"BT /F1 10 Tf 12 TL 50 700 Td (12) Tj T* ET BT 61.5 700 Td (5) Tj T* ET"


def _a_rule_in_a_form() -> bytes:
    built = _Built()
    built.font = built.writer._add_object(_helvetica(built.writer))
    return built.file(b"/Fm0 Do", {"Fm0": built.form(_NEIGHBOURS)})


RULE_PAGES: dict[str, Callable[[], bytes]] = {
    "a_move_with_no_text_after_it": partial(_in_font, _helvetica, _NEIGHBOURS),
    "a_larger_font_after_tm": partial(
        _in_font,
        _helvetica,
        b"BT /F1 9 Tf 1 0 0 1 50 700 Tm (12) Tj /F1 20 Tf 1 0 0 1 62 700 Tm (5) Tj ET",
    ),
    "a_larger_font_and_a_smaller_gap": partial(
        _in_font, _helvetica, b"BT /F1 9 Tf 50 700 Td (12) Tj /F1 20 Tf 11.1 0 Td (5) Tj ET"
    ),
    "a_smaller_font": partial(
        _in_font, _helvetica, b"BT /F1 20 Tf 50 700 Td (12) Tj /F1 9 Tf 23.9 0 Td (5) Tj ET"
    ),
    "a_larger_font_after_td": partial(
        _in_font, _helvetica, b"BT /F1 9 Tf 50 700 Td (12) Tj /F1 20 Tf 12 0 Td (5) Tj ET"
    ),
    "a_gap_of_0_49_of_a_space": partial(_in_font, _helvetica, _line(b"(12) Tj 12.48 0 Td (5) Tj")),
    "a_gap_in_a_tj": partial(_in_font, _helvetica, _line(b"[(12) -131 (5) -134 (6)] TJ")),
    "two_gaps_in_a_row_in_a_tj": partial(
        _in_font, _helvetica, _line(b"[(12) -300 -300 (5)] TJ 24.5 0 Td (6) Tj")
    ),
    "a_gap_before_any_font_is_set": partial(
        _in_font, _helvetica, b"BT 50 700 Td [(1) -300 (2)] TJ ET"
    ),
    "a_move_before_any_font_is_set": partial(
        _in_font, _helvetica, b"BT 50 700 Td (12) Tj 16 0 Td (5) Tj ET"
    ),
    "word_spacing": partial(_in_font, _helvetica, _line(b"5 Tw (1 2) Tj 18.4 0 Td (5) Tj")),
    "horizontal_scaling": partial(_in_font, _helvetica, _line(b"150 Tz (12) Tj 16 0 Td (5) Tj")),
    "letter_spacing_and_one_code_as_three_letters": partial(
        _in_font, _one_code_three_letters, _line(b"2 Tc (A) Tj 9 0 Td (5) Tj")
    ),
    "a_font_with_no_width_for_a_space": partial(
        _in_font, _no_width_for_a_space, _line(b"(12) Tj 11.1 0 Td (5) Tj")
    ),
    "a_space_shown_in_a_font_with_no_width_for_it": partial(
        _in_font, _no_width_for_a_space, _line(b"(1 2) Tj 14 0 Td (5) Tj")
    ),
    "a_default_width_below_zero": partial(
        _in_font, _a_default_width_below_zero, _line(b"(55) Tj 1 0 Td (5) Tj")
    ),
    "type3_widths": partial(_in_font, _type3, _line(b"[(12) -60 (5)] TJ 13 0 Td (7) Tj")),
    # The gap is over the limit only where the twenty figures are 50 wide each, not 50.9.
    "type3_widths_with_fractions": partial(
        _in_font,
        _type3_with_fractions,
        b"BT /F1 100 Tf 50 700 Td (12121212121212121212) Tj 102.15 0 Td (5) Tj ET",
    ),
    "a_referenced_default_width": partial(
        _in_font, _referenced_default_width, _line(b"<00140015> Tj 21 0 Td <0018> Tj")
    ),
    # The space in the font's own table is 420 wide, and the one in the file's encoding 278.
    "a_type1_font_with_its_own_table": partial(
        _in_font, _own_table, _line(b"(12) Tj 13 0 Td (5) Tj 7.7 0 Td (7) Tj")
    ),
    "a_type1_font_with_its_own_table_and_letter_spacing": partial(
        _in_font, _own_table, _line(b"2 Tc (12) Tj 17 0 Td (5) Tj 9.7 0 Td (7) Tj")
    ),
    "a_code_with_zeros_in_the_fonts_own_table": partial(
        _in_font,
        partial(_own_table, code=b"0033"),
        _line(b"(12) Tj 13 0 Td (5) Tj 7.7 0 Td (7) Tj"),
    ),
    "a_code_with_a_sign_in_the_fonts_own_table": partial(
        _in_font,
        partial(_own_table, code=b"+33"),
        _line(b"(12) Tj 13 0 Td (5) Tj 7.7 0 Td (7) Tj"),
    ),
    "a_rule_in_a_form": _a_rule_in_a_form,
}


# -- Damaged fonts: a default width where 7.1.0 did not look for one, and flags of no number ----


def _descriptor(writer: PdfWriter, missing_width: Any) -> IndirectObject:
    return writer._add_object(
        _dictionary(
            Type=NameObject("/FontDescriptor"),
            FontName=NameObject("/ABC+X"),
            Flags=_number(32),
            MissingWidth=missing_width,
        )
    )


def _type3_that_gives_no_letters(writer: PdfWriter) -> DictionaryObject:
    # Its glyph has no standard name and it has no /ToUnicode.
    glyph = writer._add_object(_stream(b"500 0 0 0 500 500 d1 0 0 500 500 re f"))
    return _font(
        "Type3",
        FontMatrix=_numbers(0.001, 0, 0, 0.001, 0, 0),
        FontBBox=_numbers(0, 0, 1000, 1000),
        CharProcs=_dictionary(q1=glyph),
        Encoding=_differences(65, "q1"),
        FirstChar=_number(65),
        LastChar=_number(65),
        Widths=_numbers(600),
        FontDescriptor=_descriptor(writer, writer._add_object(_number(1000))),
    )


def _composite_with_a_descriptor_and_no_descendant(writer: PdfWriter) -> DictionaryObject:
    return _font(
        "Type0",
        BaseFont=NameObject("/Y"),
        Encoding=NameObject("/Identity-H"),
        FontDescriptor=_descriptor(writer, writer._add_object(_number(1000))),
    )


def _simple_font_with_a_descendant(writer: PdfWriter) -> DictionaryObject:
    font = _truetype(32, [278, *[556] * 90])
    del font["/Widths"]
    font[NameObject("/FontDescriptor")] = _descriptor(writer, _number(1000))
    stray = _dictionary(DW=writer._add_object(_number(100)))
    font[NameObject("/DescendantFonts")] = ArrayObject([writer._add_object(stray)])
    return font


ODD_DEFAULT_PAGES: dict[str, Callable[[], bytes]] = {
    "a_default_in_a_type3_font_that_gives_no_letters": partial(
        _in_font,
        _type3_that_gives_no_letters,
        b"BT /F1 10 Tf 1 0 0 1 50 700 Tm (AA) Tj 1 0 0 1 66 700 Tm (AA) Tj ET",
    ),
    "a_default_beside_no_descendant": partial(
        _in_font,
        _composite_with_a_descriptor_and_no_descendant,
        b"BT /F1 10 Tf 1 0 0 1 50 700 Tm <00410041> Tj 1 0 0 1 66 700 Tm <00410041> Tj ET",
    ),
    "a_default_in_a_descendant_of_a_simple_font": partial(
        _in_font,
        _simple_font_with_a_descendant,
        b"BT /F1 10 Tf 1 0 0 1 50 700 Tm (ab) Tj 1 0 0 1 61 700 Tm (cd) Tj ET",
    ),
    "flags_that_are_null": partial(
        _in_font, _flags_that_are_null, _line(b"(12) Tj 12.4 0 Td (5) Tj")
    ),
    "flags_that_are_null_and_needed_for_a_letter": partial(
        _in_font,
        partial(_flags_that_are_null, missing_width=None),
        _line(b"(12) Tj 11.2 0 Td (5) Tj"),
    ),
    "flags_that_are_null_and_needed_for_a_space": partial(
        _in_font,
        partial(_flags_that_are_null, first=33),
        _line(b"(12) Tj 11.9 0 Td (5) Tj"),
    ),
}


# -- A value set at one step and used, or forgotten, at a later one ----------------------------


def _a_limit_that_outlives_q() -> bytes:
    """Q brings back the first font but not the second font's limit for a space, as in 7.1.0."""
    built = _Built()
    courier = _font("Type1", BaseFont=NameObject("/Courier"), Encoding=WINANSI)
    built.more_fonts["F2"] = built.writer._add_object(courier)
    return built.file(
        b"BT /F1 10 Tf ET q BT /F2 10 Tf 50 600 Td (x) Tj ET Q "
        b"BT 50 700 Td (12) Tj 13.1 0 Td (5) Tj ET"
    )


CARRIED_PAGES: dict[str, Callable[[], bytes]] = {
    "a_limit_that_outlives_q": _a_limit_that_outlives_q,
    # The next text makes the smaller limit from before a font change no longer apply.
    "a_limit_forgotten_at_the_next_text": partial(
        _in_font,
        _helvetica,
        b"BT /F1 6 Tf 50 700 Td (12) Tj /F1 20 Tf (34) Tj 30.7 0 Td (5) Tj ET",
    ),
    # A second font change with no text before it keeps the limit from before the first.
    "two_font_changes_in_a_row": partial(
        _in_font,
        _helvetica,
        b"BT /F1 20 Tf 50 700 Td (12) Tj /F1 6 Tf /F1 20 Tf 24 0 Td (5) Tj ET",
    ),
    "letter_spacing_on_a_second_text": partial(
        _in_font, _helvetica, _line(b"2 Tc (12) Tj (34) Tj 30.7 0 Td (5) Tj")
    ),
    # A move in a font of no size is compared without dividing by that size.
    "a_font_of_size_zero_after_a_text": partial(
        _in_font, _helvetica, _line(b"(12) Tj /F1 0 Tf 20 0 Td (5) Tj")
    ),
}


# The fonts of the rows in fixtures/pdf-limits.json, by the name a row gives them.
ROW_FONTS: dict[str, Callable[[PdfWriter], DictionaryObject]] = {
    "F1": _helvetica,
    "F2": lambda _: _font("Type1", BaseFont=NameObject("/Times-Bold"), Encoding=WINANSI),
    "F3": lambda _: _font("Type1", BaseFont=NameObject("/Courier"), Encoding=WINANSI),
    "F4": lambda _: _truetype(32, [226, *[507] * 90]),
    "F5": _no_width_for_a_space,
    "F6": _type3_with_fractions,
    "F7": _own_table,
    "F8": _one_code_three_letters,
    "F9": lambda _: _truetype(32, [300, *[1] * 90]),
}


def row_page(row: str) -> bytes:
    built = _Built()
    for name, make in ROW_FONTS.items():
        if f"/{name} " in row:
            built.more_fonts[name] = built.writer._add_object(make(built.writer))
    return built.file(row.encode())


def parted(read: Callable[[PageObject], str], row: str, number: float, kind: str) -> bool:
    """Whether the row's last text stands apart from the one before it."""
    words = read(_page(row_page(row.replace("N", repr(number))))).rstrip("\n")
    assert words.endswith("5")
    return words[-2] == ("\n" if kind == "a new line" else " ")


LIMITS = Path(__file__).parent / "fixtures" / "pdf-limits.json"


def _right_to_left() -> bytes:
    """Two Hebrew letters in one text object. 7.1.0 reads them in the order they are drawn,
    and plain 7.4.2 the other way round."""
    built = _Built()
    font: Any = built.font.get_object()
    letters = {0x41: "\u05d0", 0x42: "\u05d1"}
    font[NameObject("/ToUnicode")] = _character_map(built.writer, letters, 2)
    return built.file(b"BT /F1 9 Tf 10.8 TL 50 700 Td (A) Tj T* 1 0 0 1 55 700 Tm (B) Tj ET")


PAGES: dict[str, Callable[[], bytes]] = {
    **RULE_PAGES,
    **ODD_DEFAULT_PAGES,
    **CARRIED_PAGES,
    "right_to_left": _right_to_left,
    "touching_amount": _touching_amount,
    "ruled_cells": _ruled_cells,
    "two_columns": _two_columns,
    "rotated": _rotated,
    "two_fonts": _two_fonts,
    "own_transformation": _own_transformation,
    "form": _form,
    "nested_forms": _nested_forms,
    "self_drawing_form": _self_drawing_form,
    "self_drawing_form_sharing_the_pages_resources": _self_drawing_form_sharing_the_pages_resources,
    "broken_form": _broken_form,
    "broken_form_inside_a_good_one": _broken_form_inside_a_good_one,
    "form_with_inherited_resources": _form_with_inherited_resources,
    "word_spacing_and_scaling": _word_spacing_and_scaling,
    "moves_with_no_text_after": _moves_with_no_text_after,
}


def _page(data: bytes) -> PageObject:
    (page,) = PdfReader(io.BytesIO(data)).pages
    return page


def _entries(page: PageObject) -> list[Any]:
    """The page's own entries, and every entry of every list of forms it reaches, as stored:
    the objects themselves, not what they point to."""
    found: list[Any] = list(dict.values(page))
    seen: set[int] = set()

    def walk(resources: Any) -> None:
        forms = resources.get_object().get("/XObject", DictionaryObject()).get_object()
        for entry in dict.values(forms):
            found.append(entry)
            form = entry.get_object()
            if id(form) not in seen:
                seen.add(id(form))
                walk(form.get("/Resources", DictionaryObject()))

    walk(page.get("/Resources", DictionaryObject()))
    return found


def _are_the_same_objects(now: list[Any], before: list[Any]) -> bool:
    return len(now) == len(before) and all(a is b for a, b in zip(now, before, strict=True))


def _characters(words: str) -> str:
    return "".join(words.split())


def _statuses(data: bytes) -> list[object]:
    portions = coverage.inspect_source("page.pdf", "application/pdf", data)
    return [portion["status"] for portion in portions]


def _intake_reads(data: bytes) -> list[str]:
    return text.extract_pages("page.pdf", "application/pdf", data)


# -- The text ----------------------------------------------------------------------------------


@pytest.mark.parametrize("name", list(PAGES))
def test_a_page_reads_as_pypdf_7_1_0_read_it(name: str) -> None:
    assert page_text(_page(PAGES[name]())) == STORED[name]


def test_letter_spacing_is_counted_by_the_table_in_the_font() -> None:
    """The letters of this page are not 7.1.0's. That read "A 5", with one letter and one
    letter spacing from the font's own table. The file's name for the letter, which pypdf now
    gives, has three letters and would leave no room for the space."""

    def font(writer: PdfWriter) -> DictionaryObject:
        made = _own_table(writer, b"dup 65 /A put\n")
        made[NameObject("/Encoding")] = _differences(65, "g1")
        return made

    assert page_text(_page(_in_font(font, _line(b"2 Tc (A) Tj 9.7 0 Td (5) Tj")))) == "/g1 5"


def _symbols(name: str, encoding: Any, gap: bytes) -> bytes:
    font = _font("Type1", BaseFont=NameObject(f"/{name}"), Encoding=encoding)
    return _in_font(lambda _: font, _line(b"(A) Tj %s 0 Td (5) Tj" % gap))


@pytest.mark.parametrize("encoding", [NullObject(), DictionaryObject()], ids=["null", "empty"])
@pytest.mark.parametrize(
    ("name", "gap", "text"),
    [("Symbol", b"7.1", "\u0391 5"), ("ZapfDingbats", b"15", "\u2721 \u2715")],
    ids=["Symbol", "ZapfDingbats"],
)
def test_symbols_are_spaced_by_the_usual_table_of_letters(
    name: str, gap: bytes, text: str, encoding: Any
) -> None:
    """7.1.0 read "A 5" on each page: it took the usual table for an /Encoding that says
    nothing. pypdf now takes the font's own table, whose letter is wider and fills the gap."""
    assert page_text(_page(_symbols(name, encoding, gap))) == text


@pytest.mark.parametrize(
    "kind", ["a space", "a space after another font", "a space in a TJ", "a new line"]
)
def test_a_gap_gets_its_space_or_its_line_at_the_very_number_where_7_1_0_gave_it(kind: str) -> None:
    """Each row has a number N, and 7.1.0 joined the texts on both sides of N up to one
    number and parted them from the next one on. Sums that give another last digit anywhere
    move that place."""
    limits: dict[str, float] = json.loads(LIMITS.read_text())[kind]
    assert len(limits) == 100
    moved = [
        f"{row}  N = {limit!r}"
        for row, limit in limits.items()
        if not parted(page_text, row, limit, kind)
        or parted(page_text, row, math.nextafter(limit, 0), kind)
    ]
    assert moved == []


@pytest.mark.parametrize("mark", ["", "."])
def test_a_guide_in_two_columns_keeps_both_statements_under_their_headings(mark: str) -> None:
    split = passages.split("guide.pdf", "application/pdf", _two_columns(mark))
    assert [(found.path, found.text) for found in split.passages] == [
        (["Property"], "No frame buildings"),
        (["Auto"], "No delivery vehicles" + mark),
    ]


@pytest.mark.parametrize("name", [*PAGES, "chain_of_400_forms"])
def test_only_spacing_differs_from_plain_pypdf_and_the_page_is_left_as_found(name: str) -> None:
    data = PAGES[name]() if name in PAGES else _chain_of_400_forms()
    page = _page(data)
    before = _entries(page)
    first = page_text(page)
    assert page_text(page) == first
    assert _are_the_same_objects(_entries(page), before)
    # Called from here, plain pypdf is as deep in the stack as page_text's call of it, which
    # matters for the chain: it is read down to Python's recursion limit.
    plain = page.extract_text()
    assert plain == _page(data).extract_text()
    # 7.4.2 orders the letters of the first in another way, and drops the font of the second.
    if name not in ("right_to_left", "flags_that_are_null"):
        assert _characters(first) == _characters(plain)


@pytest.mark.parametrize(
    "name",
    [
        "form",
        "nested_forms",
        "self_drawing_form",
        "self_drawing_form_sharing_the_pages_resources",
        "broken_form",
        "broken_form_inside_a_good_one",
        "form_with_inherited_resources",
        "chain_of_400_forms",
    ],
)
def test_a_page_that_draws_a_form_is_never_reported_as_read(name: str) -> None:
    data = PAGES[name]() if name in PAGES else _chain_of_400_forms()
    assert _statuses(data) == ["partial"]
    (read,) = _intake_reads(data)
    assert "Drivers" in read


# -- When it cannot read -----------------------------------------------------------------------


def _fail(monkeypatch: pytest.MonkeyPatch, error: Exception, shows: bytes) -> None:
    """Make `_Lines` raise `error` at the step that shows `shows`."""
    process = pdf_text._Lines.process_operation

    def failing(self: Any, operator: bytes, operands: list[Any]) -> None:
        if operator == b"Tj" and shows in operands:
            raise error
        process(self, operator, operands)

    monkeypatch.setattr(pdf_text._Lines, "process_operation", failing)


def _agent_reads(monkeypatch: pytest.MonkeyPatch, data: bytes) -> tuple[str, list[str]]:
    """What the agent reader's child sends back, run here so that a forced error reaches it."""
    monkeypatch.setattr(agent_pdf, "_limit", lambda *_: None)
    sent: list[tuple[str, list[str]]] = []
    sending: Any = SimpleNamespace(send=sent.append, close=lambda: None)
    agent_pdf._read(data, 10, 10_000, 0, 0, sending)
    return sent[0]


@pytest.mark.parametrize(
    ("name", "status"),
    [
        ("no_contents", "empty"),
        ("null_contents", "empty"),
        ("no_resources", "empty"),
        ("no_resources_and_broken_contents", "failed"),
    ],
)
def test_a_page_that_can_show_no_text_gives_none_without_being_parsed(
    monkeypatch: pytest.MonkeyPatch, name: str, status: str
) -> None:
    built = _Built()
    if name == "no_contents":
        data = built.file(None)
    elif name == "null_contents":
        data = built.file(NullObject())
    elif name == "no_resources":
        data = built.file(_cells("Drivers"), resources=False)
    else:
        data = built.file(built.unreadable_stream(), resources=False)

    def refuse(self: Any) -> None:
        raise AssertionError("the page's text was built")

    monkeypatch.setattr(pdf_text._Lines, "__init__", refuse)
    assert page_text(_page(data)) == ""
    assert _statuses(data) == [status]


def _two_pages_one_with_resources_that_lead_nowhere(damaged_first: bool) -> bytes:
    built = _Built()
    second = built.writer.add_blank_page(612, 792)
    damaged, good = (built.page, second) if damaged_first else (second, built.page)
    for page, words in ((good, "- Valid statement."), (damaged, "- Other item.")):
        page[NameObject("/Contents")] = built.writer._add_object(_stream(_cells(words)))
    good[NameObject("/Resources")] = built.resources()
    gone = built.writer._add_object(built.resources())
    damaged[NameObject("/Resources")] = gone
    data = io.BytesIO()
    built.writer.write(data)
    # The same length, so that the file's table of offsets still holds.
    return data.getvalue().replace(b"/Resources %d 0 R" % gone.idnum, b"/Resources 0 0 R")


@pytest.mark.parametrize("damaged_first", [False, True], ids=["damaged_last", "damaged_first"])
def test_resources_that_lead_nowhere_empty_their_own_page_alone(damaged_first: bool) -> None:
    data = _two_pages_one_with_resources_that_lead_nowhere(damaged_first)
    pages, statuses = ["- Valid statement.\n", ""], ["read", "failed"]
    if damaged_first:
        pages, statuses = pages[::-1], statuses[::-1]
    assert [page_text(page) for page in PdfReader(io.BytesIO(data)).pages] == pages
    assert _intake_reads(data) == pages
    assert _statuses(data) == statuses
    split = passages.split("guide.pdf", "application/pdf", data)
    assert [found.text for found in split.passages] == ["Valid statement."]


def _coverage_of(monkeypatch: pytest.MonkeyPatch, data: bytes, stored: str) -> list[str]:
    """What the coverage report says of a one-page file whose stored text is `stored`."""
    monkeypatch.setattr(storage, "verified", lambda *_: data)
    monkeypatch.setattr(
        isolation,
        "_invoke",
        lambda _, raw, name, media: coverage.inspect_source(name, media, raw),
    )
    document: Any = SimpleNamespace(
        id=uuid.uuid4(),
        storage_key="private",
        sha256="digest",
        page_count=1,
        pages=[SimpleNamespace(page_number=1, text=stored)],
        filename="page.pdf",
        content_type="application/pdf",
    )
    return [portion.status for portion in coverage.report(document).portions]


@pytest.mark.parametrize("name", ["a_larger_font_after_tm", "a_larger_font_after_td"])
def test_a_larger_figure_is_not_joined_to_the_one_before_it(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    data = PAGES[name]()
    assert page_text(_page(data)) == "12 5"
    assert _coverage_of(monkeypatch, data, "12 5") == ["read"]
    assert _coverage_of(monkeypatch, data, "125") == ["partial"]


def _peak_memory(read: Callable[[], object]) -> int:
    """The most memory `read` held at once, over what was in use before it."""
    already = tracemalloc.is_tracing()
    if not already:
        tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        before = tracemalloc.get_traced_memory()[0]
        read()
        return tracemalloc.get_traced_memory()[1] - before
    finally:
        if not already:
            tracemalloc.stop()


def _page_with_a_form_pypdf_skips(past_the_limit: bool) -> bytes:
    """A form of 25,000 steps drawn twice, which pypdf skips: it has no resources, or the
    page has drawn 5,000 forms before it."""
    built = _Built()
    form = _stream(b"q Q\n" * 25_000 + _cells("a")).flate_encode()
    forms, before = {}, _cells("start")
    if past_the_limit:
        form[NameObject("/Resources")] = built.resources()
        forms["Empty"] = built.form(b"")
        before += b"/Empty Do\n" * 5_000
    forms["Skipped"] = built._add_form(form)
    return built.file(before + b"/Skipped Do\n" * 2 + _cells("end"), forms)


@pytest.mark.parametrize(
    "past_the_limit", [False, True], ids=["without_resources", "past_the_limit"]
)
def test_a_form_pypdf_skips_is_never_read_and_costs_no_memory(
    monkeypatch: pytest.MonkeyPatch, past_the_limit: bool
) -> None:
    data = _page_with_a_form_pypdf_skips(past_the_limit)
    page_text(_page(data))  # whatever is imported on first use
    plain = _peak_memory(lambda: _page(data).extract_text())
    assert _peak_memory(lambda: page_text(_page(data))) - plain < 2**20
    page = _page(data)
    skipped: Any = page["/Resources"]
    skipped = skipped["/XObject"]["/Skipped"]
    read, asked = skipped.get_data, []

    def counting() -> bytes:
        asked.append(True)
        return bytes(read())

    monkeypatch.setattr(skipped, "get_data", counting)
    assert page_text(page) == "start\nend\n"
    assert asked == []
    assert _statuses(data) == ["partial"]


def test_the_program_of_a_font_is_not_kept_in_memory() -> None:
    page = _page(PAGES["a_type1_font_with_its_own_table"]())
    page_text(page)
    font: Any = page["/Resources"]
    font = font["/Font"]["/F1"]
    program = font["/FontDescriptor"]["/FontFile"]
    assert b"/space" in program._get_data_without_caching()
    assert program.decoded_self is None


@pytest.mark.parametrize("count", [90_000, 100_001], ids=["many", "past_pypdfs_limit"])
def test_widths_pypdf_leaves_unread_are_left_unread_here(count: int) -> None:
    """A Type3 font that gives no letters: neither 7.1.0 nor 7.4.2 opens its /Widths."""

    def font(writer: PdfWriter) -> DictionaryObject:
        made = _type3_that_gives_no_letters(writer)
        made[NameObject("/Widths")] = writer._add_object(_numbers(*[0.5] * count))
        return made

    data = _in_font(font, _line(b"(A) Tj"))
    plain = _peak_memory(lambda: _page(data).extract_text())
    assert page_text(_page(data)) == _page(data).extract_text()
    assert _peak_memory(lambda: page_text(_page(data))) - plain < 2**20


def test_an_entry_of_widths_pypdf_never_follows_is_not_followed_here() -> None:
    """Codes end at 255, so pypdf stops after the first entry. The second refers to more
    numbers than it accepts in one array."""

    def font(writer: PdfWriter) -> DictionaryObject:
        made = _type3(writer)
        never = writer._add_object(_numbers(*[0.5] * 100_001))
        made[NameObject("/FirstChar")] = _number(255)
        made[NameObject("/Widths")] = ArrayObject([_number(50), never])
        return made

    data = _in_font(font, _line(b"(A) Tj"))
    assert page_text(_page(data)) == _page(data).extract_text() == "A"


def test_threads_reading_here_and_reading_plainly_each_get_their_own_answer() -> None:
    files = [build() for build in PAGES.values()]
    ours = [STORED[name] for name in PAGES]
    plain = [_page(data).extract_text() for data in files]
    assert ours != plain

    def plainly(page: PageObject) -> str:
        return page.extract_text()

    def wrong(read: Callable[[PageObject], str], expected: list[str]) -> list[str]:
        return [
            words
            for _ in range(5)
            for data, words in zip(files, expected, strict=True)
            if read(_page(data)) != words
        ]

    interval = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)  # change threads as often as the interpreter can
    try:
        with ThreadPoolExecutor(4) as pool:
            reads = [(page_text, ours), (plainly, plain)] * 2
            jobs = [pool.submit(wrong, read, expected) for read, expected in reads]
            assert [job.result() for job in jobs] == [[]] * 4
    finally:
        sys.setswitchinterval(interval)
    assert vars(pypdf_page)["TextExtraction"] is TextExtraction


def test_content_is_read_whichever_step_shows_its_text() -> None:
    for show in (b"(a b) Tj", b"[(a) -400 (b)] TJ", b"(a b) '", b'0 0 (a b) "'):
        data = _Built().file(b"BT /F1 9 Tf 10.8 TL 1 0 0 1 50 700 Tm " + show + b" ET")
        assert _characters(page_text(_page(data))) == "ab", show
    built = _Built()
    data = built.file(b"/Fm0 Do", {"Fm0": built.form(_cells("ab"))})  # shown by the form alone
    assert _characters(page_text(_page(data))) == "ab"


def test_drawing_that_cannot_be_parsed_and_shows_no_text_is_left_unread() -> None:
    data = _Built().file(b"q BI /W 1 /H 1 /BPC 8 /CS /G ID x")  # an image that never ends
    assert page_text(_page(data)) == ""
    assert _intake_reads(data) == [""]


@pytest.mark.parametrize("error", [ValueError, KeyError, TypeError, OverflowError, RecursionError])
def test_an_error_on_the_page_is_raised_and_no_reader_reads_it_another_way(
    monkeypatch: pytest.MonkeyPatch, error: type[Exception]
) -> None:
    data = _ruled_cells()
    _fail(monkeypatch, error("forced"), b"Drivers")
    with pytest.raises(error):
        page_text(_page(data))
    assert _intake_reads(data) == []
    assert _statuses(data) == ["failed"]
    assert _agent_reads(monkeypatch, data) == (agent_pdf._UNREAD, [])
    with pytest.raises(passages.Unreadable):
        passages.split("guide.pdf", "application/pdf", data)


@pytest.mark.parametrize("width", ["50.5", "1e999"])
@pytest.mark.parametrize("make", [_type3, _no_width_for_a_space], ids=["type3", "truetype"])
def test_a_width_written_as_text_leaves_the_page_unread_in_every_reader(
    monkeypatch: pytest.MonkeyPatch,
    make: Callable[[PdfWriter], DictionaryObject],
    width: str,
) -> None:
    def font(writer: PdfWriter) -> DictionaryObject:
        made = make(writer)
        made[NameObject("/Widths")] = ArrayObject([TextStringObject(width)] * 26)
        return made

    data = _in_font(font, _line(b"(12) Tj"))
    with pytest.raises(ValueError):
        page_text(_page(data))
    assert _intake_reads(data) == []
    assert _statuses(data) == ["failed"]
    assert _agent_reads(monkeypatch, data) == (agent_pdf._UNREAD, [])
    with pytest.raises(passages.Unreadable):
        passages.split("guide.pdf", "application/pdf", data)


def test_an_error_in_a_form_leaves_that_form_out_and_logs_it(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    # pypdf treats a form it cannot read this way, whatever the reason.
    data = _form()
    _fail(monkeypatch, ValueError("forced"), b"12")
    page = _page(data)
    before = _entries(page)
    assert page_text(page) == "Drivers\nEnd\n"
    assert "Impossible to decode XFormObject" in caplog.text
    assert _are_the_same_objects(_entries(page), before)
    assert _intake_reads(data) == ["Drivers\nEnd\n"]
    assert _statuses(data) == ["partial"]


def test_an_error_in_a_form_inside_a_form_leaves_only_the_inner_one_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fail(monkeypatch, ValueError("forced"), b"7")
    page = _page(_nested_forms())
    before = _entries(page)
    assert page_text(page) == "Drivers\n12\n5\n3\n4\n"
    assert _are_the_same_objects(_entries(page), before)


@pytest.mark.parametrize(
    ("name", "shows"),
    [("ruled_cells", b"Drivers"), ("form", b"12"), ("nested_forms", b"7")],
)
def test_running_out_of_memory_is_always_raised_and_the_page_is_left_as_found(
    monkeypatch: pytest.MonkeyPatch, name: str, shows: bytes
) -> None:
    data = PAGES[name]()
    page = _page(data)
    before = _entries(page)
    with monkeypatch.context() as patch:
        _fail(patch, MemoryError(), shows)
        with pytest.raises(MemoryError):
            page_text(page)
        assert _intake_reads(data) == []
        assert _statuses(data) == ["failed"]
        assert _agent_reads(patch, data) == (agent_pdf._TOO_LARGE, [])
    assert _are_the_same_objects(_entries(page), before)
    assert page.extract_text() == _page(data).extract_text()


def _runs_out_of_memory_at(step: int, read: Callable[[], object]) -> bool:
    """Run `read`, raising MemoryError at the step-th line that runs in app/pdf_text.py.
    False if fewer lines ran. However the module is written, this reaches every point of it.
    An error that was raised and went no further is a failure, not the end of the lines."""
    seen = 0

    def trace(frame: Any, event: str, _: Any) -> Any:
        nonlocal seen
        if frame.f_code.co_filename != pdf_text.__file__:
            return None
        if event == "line":
            seen += 1
            if seen == step:
                raise MemoryError
        return trace

    previous = sys.gettrace()
    sys.settrace(trace)
    try:
        read()
    except MemoryError:
        return True
    finally:
        sys.settrace(previous)
    assert seen < step, f"the error at line {step} was swallowed"
    return False


@pytest.mark.parametrize(
    "name",
    [
        "nested_forms",
        "self_drawing_form",
        "a_larger_font_after_tm",
        "letter_spacing_and_one_code_as_three_letters",
        "type3_widths",
        "a_referenced_default_width",
        "a_type1_font_with_its_own_table",
        "flags_that_are_null_and_needed_for_a_letter",
    ],
)
def test_memory_running_out_at_any_point_leaves_the_page_as_found(name: str) -> None:
    data = PAGES[name]()
    plain = _page(data).extract_text()
    for step in itertools.count(1):
        page = _page(data)
        before = _entries(page)
        ran_out = _runs_out_of_memory_at(step, partial(page_text, page))
        assert _are_the_same_objects(_entries(page), before), step
        assert page.extract_text() == plain, step
        if not ran_out:
            break
    assert step > 10


# -- No other way in ---------------------------------------------------------------------------

APP = Path(__file__).resolve().parents[1] / "app"


def test_every_reader_takes_page_text_from_one_place() -> None:
    sources = {path.relative_to(APP).as_posix(): path.read_text() for path in APP.rglob("*.py")}
    assert [
        name for name, source in sources.items() if re.search(r"\.extract_text\b", source)
    ] == []
    readers = sorted(name for name, source in sources.items() if "PdfReader(" in source)
    assert readers == [
        "agent/pdf.py",
        "guide/passages.py",
        "intake/coverage.py",
        "intake/text.py",
    ]
    assert all("page_text(" in sources[name] for name in readers)


def test_the_agent_readers_child_loads_nothing_else_of_the_workbench() -> None:
    code = """
import sys
from types import SimpleNamespace
from app.agent import pdf

data = sys.stdin.buffer.read()
pdf._read(data, 10, 10_000, 2**30, 30, SimpleNamespace(send=print, close=lambda: None))
print(*sorted(name for name in sys.modules if name.split(".")[0] == "app"))
"""
    child = subprocess.run(
        [sys.executable, "-c", code],
        input=_ruled_cells(),
        capture_output=True,
        cwd=APP.parent,
        check=True,
    )
    assert child.stdout.decode().splitlines() == [
        str(("text", [STORED["ruled_cells"]])),
        "app app.agent app.agent.pdf app.pdf_text",
    ]
