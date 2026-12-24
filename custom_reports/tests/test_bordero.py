from datetime import date, datetime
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

    def test_delivery_address_and_customer_date(self):
        company = self.env["res.partner"].new({"name": "Donac S.R.L.", "is_company": True})
        address = self.env["res.partner"].new({
            "parent_id": company, "name": "Cuneo", "type": "delivery",
        })
        customer_date = date(2026, 12, 28)
        order = self.env["sale.order"].new({
            "commitment_date": datetime(2026, 12, 24, 10),
            "data_consegna_cliente": customer_date,
        })
        picking = self.env["stock.picking"].new({"partner_id": address, "sale_id": order})

        row = picking._get_bordero_row(15)
        self.assertEqual(row["name"], "Donac S.R.L., Cuneo")
        self.assertEqual(row["delivery_date"], customer_date)
        order.data_consegna_cliente = False
        self.assertFalse(picking._get_bordero_row(15)["delivery_date"])

    def test_partner_id_without_sale_order(self):
        partner = self.env.company.partner_id
        picking = self.env["stock.picking"].new({"partner_id": partner.id})
        row = picking._get_bordero_row(15)
        self.assertEqual(row["code"], str(partner.id))
        self.assertEqual(row["name"], partner.complete_name)
        self.assertFalse(row["delivery_date"])

    def test_xlsx_fresh_only_and_pallets_on_every_row(self):
        rows = [
            {"fresh_parcels": 1, "fresh_kg": 15},
            {"fresh_parcels": 3, "fresh_kg": 12.5},
        ]
        for pallets in (0, 2, 4):
            with ZipFile(BytesIO(build_bordero(rows, pallets))) as archive:
                sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
            cells = {c.get("r"): c for c in sheet.iterfind(".//{*}c")}
            for i, row in enumerate(rows, start=2):
                self.assertEqual(cells[f"T{i}"].findtext("{*}v"), str(pallets))
                for col in "NORS":
                    self.assertIsNone(cells[f"{col}{i}"].find("{*}v"))
                for col in "PL":
                    self.assertEqual(int(cells[f"{col}{i}"].findtext("{*}v")), row["fresh_parcels"])
                for col in "QM":
                    self.assertEqual(float(cells[f"{col}{i}"].findtext("{*}v")), row["fresh_kg"])
                self.assertEqual(cells[f"L{i}"].findtext("{*}f"), f"SUM(N{i}+P{i}+R{i})")
                self.assertEqual(cells[f"M{i}"].findtext("{*}f"), f"SUM(O{i}+Q{i}+S{i})")
