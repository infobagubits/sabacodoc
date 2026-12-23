import re

from odoo import Command, _, fields, models
from odoo.exceptions import AccessError, UserError

from ..bordero import build_bordero


PALLET_TYPE = re.compile(r"\b(?:(?:euro)?pallets?|epal|bancal[ei]|pedan[ae])\b", re.IGNORECASE)


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def _check_bordero_selection(self):
        if not self.env.user.has_group("stock.group_stock_user"):
            raise AccessError(_("Per esportare il borderò serve l'accesso al magazzino."))
        self.check_access("read")
        if not self or any(p.picking_type_code != "outgoing" for p in self):
            raise UserError(_("Per esportare il borderò seleziona solo ordini di consegna."))

    def _get_bordero_pallet_count(self):
        # Un pacco di destinazione può contenere più prodotti e lotti.
        lines = self.move_line_ids.filtered(lambda line: line.state != "cancel" and line.quantity > 0)
        packages = lines.mapped("result_package_id")
        return len(packages.filtered(lambda pack: PALLET_TYPE.search(pack.package_type_id.name or "")))

    def _get_bordero_weights_kg(self):
        weight_uom = self.env["product.template"]._get_weight_uom_id_from_ir_config_parameter()
        kg = self.env.ref("uom.product_uom_kgm")
        return [
            weight_uom._compute_quantity(picking.shipping_weight or picking.weight, kg, round=False)
            for picking in self
        ]

    def action_export_bordero(self):
        self._check_bordero_selection()
        pallets = self._get_bordero_pallet_count()
        return {
            "type": "ir.actions.act_window",
            "name": _("Esporta borderò"),
            "res_model": "stock.bordero.wizard",
            "views": [(False, "form")],
            "target": "new",
            "context": {
                "default_picking_ids": [Command.set(self.ids)],
                "default_picking_count": len(self),
                "default_parcels": sum(self.mapped("l10n_it_parcels")),
                "default_weight_kg": sum(self._get_bordero_weights_kg()),
                "default_detected_pallets": pallets,
                "default_pallets": str(pallets) if pallets else False,
            },
        }

    def _get_bordero_row(self, weight_kg):
        self.ensure_one()

        def local_date(value):
            return fields.Datetime.context_timestamp(self, value).date() if value else None

        partner = self.partner_id
        country = partner.country_id.with_context(lang="it_IT")
        return {
            "ddt_date": local_date(self.date_done or self.scheduled_date),
            "ddt_number": self.l10n_it_ddt_number,
            "code": partner.ref or partner.commercial_partner_id.ref,
            "name": partner.name or partner.commercial_partner_id.name,
            "street": " - ".join(filter(None, (partner.street, partner.street2))),
            "zip": partner.zip,
            "city": partner.city,
            "province": partner.state_id.code,
            "country": f"{country.name.upper()}/{country.code}" if country else "",
            "phone": partner.phone or partner.mobile,
            "email": partner.email,
            "fresh_parcels": self.l10n_it_parcels,
            "fresh_kg": weight_kg,
            "delivery_date": local_date(self.sale_id.commitment_date),
            "notes": self.l10n_it_transport_method_details,
        }

    def _get_bordero_xlsx(self, pallets):
        self._check_bordero_selection()
        rows = [
            picking._get_bordero_row(weight)
            for picking, weight in zip(self, self._get_bordero_weights_kg())
        ]
        dates = {row["ddt_date"] for row in rows}
        day = rows[0]["ddt_date"] if len(dates) == 1 else None
        day = day or fields.Date.context_today(self)
        return f"Bordero_{day:%d_%m_%Y}.xlsx", build_bordero(rows, pallets)
