from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZipFile

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase

from ..bordero import build_bordero


class TestBordero(TransactionCase):
    def test_pallets_from_destination_packages(self):
        def package(name):
            return self.env["stock.quant.package"].new({"package_type_id": {"name": name}})

        def line(pack, quantity=1, state="done"):
            return Command.create({"result_package_id": pack, "quantity": quantity, "state": state})

        first = package("Pallet EUR 80x120")
        picking = self.env["stock.picking"].new({
            "move_line_ids": [
                line(first), line(first, 20), line(package("Bancale")),
                line(package("Scatola")), line(package("Pallet"), 0),
                line(package("EPAL"), state="cancel"), line(False),
            ],
        })
        self.assertEqual(picking._get_bordero_pallet_count(), 2)

    def test_manual_pallets(self):
        wizard = self.env["stock.bordero.wizard"].new({})
        for value in (False, "-1", "1.5", "2,5", "due"):
            wizard.pallets = value
            with self.assertRaises(ValidationError):
                wizard._get_pallets()
        for value in ("0", "2", "4"):
            wizard.pallets = value
            self.assertEqual(wizard._get_pallets(), int(value))

    def test_xlsx_fresh_only_and_single_pallet_total(self):
        rows = [
            {"fresh_parcels": 1, "fresh_kg": 15},
            {"fresh_parcels": 3, "fresh_kg": 12.5},
        ]
        for pallets in (0, 2, 4):
            with ZipFile(BytesIO(build_bordero(rows, pallets))) as archive:
                sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
            cells = {c.get("r"): c for c in sheet.iterfind(".//{*}c")}
            self.assertEqual(cells["T2"].findtext("{*}v"), str(pallets))
            self.assertIsNone(cells["T3"].find("{*}v"))
            for i, row in enumerate(rows, start=2):
                for col in "NORS":
                    self.assertIsNone(cells[f"{col}{i}"].find("{*}v"))
                for col in "PL":
                    self.assertEqual(int(cells[f"{col}{i}"].findtext("{*}v")), row["fresh_parcels"])
                for col in "QM":
                    self.assertEqual(float(cells[f"{col}{i}"].findtext("{*}v")), row["fresh_kg"])
                self.assertEqual(cells[f"L{i}"].findtext("{*}f"), f"SUM(N{i}+P{i}+R{i})")
                self.assertEqual(cells[f"M{i}"].findtext("{*}f"), f"SUM(O{i}+Q{i}+S{i})")
