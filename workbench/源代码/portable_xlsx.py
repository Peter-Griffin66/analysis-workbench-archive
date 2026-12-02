"""Bundled XLSX writer; does not need Node, Office, or development-machine paths."""

from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter


def write_workbook(tables, target):
    book = Workbook()
    book.remove(book.active)
    for table in tables:
        sheet = book.create_sheet(table["name"])
        sheet.sheet_view.showGridLines = False
        sheet.freeze_panes = "A2"
        for row_index, row in enumerate([table["headers"], *table["rows"]], 1):
            for col_index, value in enumerate(row, 1):
                if table["name"] == "导出说明" and row_index == 4 and col_index == 2:
                    value = str(value).replace("T", " ").replace("+08:00", "（UTC+08:00）")
                if table["name"] == "清洗记录" and row_index > 1 and col_index == 3 and value:
                    value = datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
                cell = sheet.cell(row_index, col_index, value)
                # Explicit string cells preserve leading zeroes, long IDs and formula-looking evidence.
                if isinstance(value, str):
                    cell.data_type = "s"
                cell.font = Font(
                    name="Microsoft YaHei",
                    size=10,
                    color="FFFFFF" if row_index == 1 else "263B50",
                    bold=row_index == 1,
                )
                cell.alignment = Alignment(vertical="center")
                if row_index == 1:
                    cell.fill = PatternFill("solid", fgColor="213449")
                elif row_index % 2 == 1:
                    cell.fill = PatternFill("solid", fgColor="F1F6FA")
                if table["name"] == "清洗记录" and row_index > 1:
                    if col_index in (6, 7):
                        cell.number_format = "@"
                    elif col_index == 3:
                        cell.number_format = "yyyy-mm-dd hh:mm:ss"
                    elif col_index == 8:
                        cell.number_format = "0"
                    elif col_index == 9:
                        cell.number_format = "#,##0.00"
                elif table["name"] == "原始字段" and row_index > 1 and col_index == 3:
                    cell.number_format = "@"
            sheet.row_dimensions[row_index].height = 30 if row_index == 1 else 25
        for index, width in enumerate(table["widths"], 1):
            sheet.column_dimensions[get_column_letter(index)].width = width
        if table["name"] == "清洗记录":
            sheet.sheet_properties.tabColor = "128DDE"
        elif table["name"] == "待核对问题":
            sheet.sheet_properties.tabColor = "B67719"
    book.save(target)
    book.close()
