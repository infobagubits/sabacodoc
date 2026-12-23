from io import BytesIO

from odoo.tools.misc import xlsxwriter


# L'ordine e le diciture (incluso "ORMULA") sono quelli del tracciato del vettore.
# Intestazione, campo, larghezza, formato Excel.
COLUMNS = (
    ("DATA DDT", "ddt_date", 15, "dd/mm/yyyy"),
    ("NUMERO DDT", "ddt_number", 16, "@"),
    ("CODICE DEST", "code", 15, "@"),
    ("DESTINATARIO", "name", 46, "@"),
    ("INDIRIZZO", "street", 42, "@"),
    ("CAP", "zip", 9, "@"),
    ("CITTA", "city", 25, "@"),
    ("PV", "province", 6, "@"),
    ("STATO", "country", 15, "@"),
    ("TELEFONO DESTINAZIONE", "phone", 21, "@"),
    ("EMAIL DESTINAZIONE", "email", 34, "@"),
    ("COLLI TOTALI (FORMULA)", "total_parcels", 20, "0"),
    ("KG TOTALI (ORMULA)", "total_kg", 19, "0.00"),
    ("COLLI SECCO", "dry_parcels", 10, "0"),
    ("KG SECCO", "dry_kg", 11, "0.00"),
    ("COLLI FRESCO", "fresh_parcels", 10, "0"),
    ("KG FRESCO", "fresh_kg", 11, "0.00"),
    ("COLLI GELO", "frozen_parcels", 10, "0"),
    ("KG GELO", "frozen_kg", 11, "0.00"),
    ("PALLETS TOTALI", "pallets", 13, "0"),
    ("DATA CONS. TASSATIVA", "delivery_date", 16, "dd/mm/yyyy"),
    ("CONTRASSEGNO", "cod", 19, "0.00"),
    ("ANNOTAZIONI", "notes", 36, "@"),
)


def _setup_columns(workbook, sheet):
    formats = []
    sheet.set_row(0, 40)
    for col, (title, key, width, number_format) in enumerate(COLUMNS):
        sheet.set_column(col, col, width)
        section = key.partition("_")[0]
        temperature = section in ("dry", "fresh", "frozen")
        header = workbook.add_format({
            "font_name": "Arial", "font_size": 10, "bold": not temperature,
            "border": 1, "text_wrap": True, "valign": "vcenter",
            "align": "center" if 9 <= col <= 18 else "left",
            "bg_color": {"fresh": "#83CAEB", "frozen": "#0F4861"}.get(section, "#E97132"),
            "font_color": "#FFFFFF" if section == "frozen" else "#0C0C0C",
        })
        sheet.write_string(0, col, title, header)
        style = {
            "font_name": "Aptos Narrow", "font_size": 12, "border": 1,
            "num_format": number_format, "valign": "vcenter",
            "text_wrap": number_format == "@", "bold": key == "total_parcels",
        }
        if not temperature:
            style["bg_color"] = "#FF0000" if section == "total" else "#FFFF00"
        formats.append(workbook.add_format(style))
    return formats


def build_bordero(rows, pallets):
    output = BytesIO()
    with xlsxwriter.Workbook(output, {"in_memory": True}) as workbook:
        sheet = workbook.add_worksheet("Foglio1")
        sheet.set_paper(9)
        formats = _setup_columns(workbook, sheet)
        for index, row in enumerate(rows, start=1):
            line = index + 1
            for col, (_, key, _, _) in enumerate(COLUMNS):
                value = row.get(key)
                if key == "pallets":
                    # Totale del carico, una sola volta in T2.
                    sheet.write(index, col, pallets if index == 1 else None, formats[col])
                elif key in ("total_parcels", "total_kg"):
                    unit = key.removeprefix("total_")
                    a, b, c = "NPR" if unit == "parcels" else "OQS"
                    formula = f"=SUM({a}{line}+{b}{line}+{c}{line})"
                    total = sum(row.get(f"{kind}_{unit}") or 0 for kind in ("dry", "fresh", "frozen"))
                    sheet.write_formula(index, col, formula, formats[col], total)
                elif isinstance(value, str):
                    # Anche note e codici che iniziano con "=" restano testo.
                    sheet.write_string(index, col, value, formats[col])
                else:
                    sheet.write(index, col, None if value is False else value, formats[col])
    return output.getvalue()
