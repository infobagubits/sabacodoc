from odoo import _, fields, models
from odoo.exceptions import ValidationError


class StockBorderoWizard(models.TransientModel):
    _name = "stock.bordero.wizard"
    _description = "Esportazione borderò"

    picking_ids = fields.Many2many("stock.picking", string="Consegne", readonly=True, required=True)
    picking_count = fields.Integer(string="Consegne selezionate", readonly=True)
    parcels = fields.Integer(string="Colli fresco", readonly=True)
    weight_kg = fields.Float(string="Peso fresco (kg)", digits="Stock Weight", readonly=True)
    detected_pallets = fields.Integer(
        string="Pallet rilevati",
        readonly=True,
        help="Ogni pacco di destinazione viene contato una sola volta se il nome del tipo "
             "indica Pallet, Europallet, EPAL, Bancale o Pedana.",
    )
    # Il campo vuoto richiede un inserimento, lo zero esplicito è un totale valido.
    pallets = fields.Char(string="Pallet totali", required=True)

    def _get_pallets(self):
        self.ensure_one()
        value = (self.pallets or "").strip()
        if not value.isascii() or not value.isdecimal():
            raise ValidationError(_("Inserisci un numero intero di pallet, pari o superiore a zero."))
        if len(value) > 15:
            raise ValidationError(_("Il totale supera le 15 cifre gestibili da Excel."))
        return int(value)

    def action_download(self):
        self.ensure_one()
        self.picking_ids._check_bordero_selection()
        self._get_pallets()
        return {
            "type": "ir.actions.act_url",
            "url": f"/custom_reports/bordero/{self.id}",
            "target": "download",
        }
