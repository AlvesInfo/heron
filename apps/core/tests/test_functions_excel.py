"""Tests de l'écriture des fichiers Excel"""
import io

from openpyxl import load_workbook

from apps.core.excel_outputs.excel_writer import rows_writer
from apps.core.functions.functions_excel import GenericExcel


def test_one_format_per_style():
    """Un format par style et non par cellule, sans mélanger deux styles proches"""
    file_io = io.BytesIO()
    excel = GenericExcel([file_io, ["Feuille"]])
    before = len(excel.workbook.formats)
    text, amount = {"border": 1, "left": 2}, {"num_format": "#,##0.00"}
    # Mêmes valeurs dans un autre ordre : "border" écrase alors "left"
    odd = [{"left": 2, "border": 1}, {**amount, "bg_color": "#E0E0E0"}]

    rows_writer(excel, 1, 0, 0, [("a", 1.5)] * 100, [text, amount], odd)
    excel.write_row(1, 100, 0, "b", dict(text))

    assert len(excel.workbook.formats) - before == 4
    excel.excel_close()
    sheet = load_workbook(file_io).active
    assert (sheet["A1"].border.left.style, sheet["A2"].border.left.style) == ("medium", "thin")
    assert (sheet["B1"].fill.fgColor.rgb, sheet["B2"].fill.fgColor.rgb) == ("00000000", "FFE0E0E0")
    assert {row[1].number_format for row in sheet["A1:B100"]} == {"#,##0.00"}
    assert (sheet["A99"].value, sheet["B100"].value, sheet["A101"].value) == ("a", 1.5, "b")
