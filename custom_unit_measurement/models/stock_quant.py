from odoo import models, fields, api, _
from odoo.exceptions import AccessError
from odoo.tools import float_compare

class StockQuant(models.Model):
    _inherit = 'stock.quant'

    x_secondary_uom_id = fields.Many2one(
        related='product_id.product_tmpl_id.x_secondary_uom_id',
        comodel_name='uom.uom',
        string='Unità Secondaria',
        store=False,
        readonly=True
    )

    x_secondary_qty = fields.Float(
        string="Qtà Secondaria",
        compute="_compute_secondary_qty",
        inverse="_inverse_secondary_qty",
        store=False
    )

    @api.depends('product_id', 'lot_id', 'location_id')
    def _compute_secondary_qty(self):
        for quant in self:
            quant.x_secondary_qty = quant._get_secondary_qty()

    def _get_secondary_qty(self):
        self.ensure_one()
        quant = self
        produto = quant.product_id
        lote = quant.lot_id
        local = quant.location_id

        total_secundario = 0.0

        # Buscar todas as linhas de movimento relacionadas
        linhas = self.env['stock.move.line'].search([
            ('product_id', '=', produto.id),
            ('lot_id', '=', lote.id),
            ('state', '=', 'done'),
            '|',
                ('location_id', '=', local.id),
                ('location_dest_id', '=', local.id),
        ])

        # Calcular total considerando os valores em stock.move.line
        for linha in linhas:
            if not linha.x_secondary_qty:
                continue

            if linha.location_dest_id.id == local.id:
                total_secundario += linha.x_secondary_qty  # Entrada
            elif linha.location_id.id == local.id:
                total_secundario -= linha.x_secondary_qty  # Saída

        return total_secundario

    def _inverse_secondary_qty(self):
        """Registra la differenza come movimento di inventario.

        La quantità principale del movimento è zero: la giacenza non cambia,
        ma la rettifica secondaria resta tracciata nella cronologia.
        """
        if not self.env.user.has_group('stock.group_stock_manager'):
            raise AccessError(_("Solo un responsabile di magazzino può modificare la quantità secondaria."))

        # Legge tutti i valori inseriti prima di creare movimenti e invalidare la cache
        targets = [(quant, quant.x_secondary_qty) for quant in self]
        move_vals = []
        for quant, target in targets:
            diff = target - quant._get_secondary_qty()
            if not float_compare(diff, 0.0, precision_digits=6):
                continue
            loss_location = quant.product_id.with_company(quant.company_id).property_stock_inventory
            if diff > 0:
                source, destination = loss_location, quant.location_id
                packages = {'package_dest_id': quant.package_id}
            else:
                source, destination = quant.location_id, loss_location
                packages = {'package_id': quant.package_id}
            vals = quant.with_context(
                inventory_name=_("Rettifica quantità secondaria")
            )._get_inventory_move_values(0.0, source, destination, **packages)
            vals['move_line_ids'][0][2]['x_secondary_qty'] = abs(diff)
            move_vals.append(vals)

        if move_vals:
            moves = self.env['stock.move'].sudo().with_context(inventory_mode=False).create(move_vals)
            moves._action_done()
            self.env['stock.quant'].invalidate_model(['x_secondary_qty'])

    @api.model_create_multi
    def create(self, vals_list):
        # La quantità secondaria va applicata dopo: in modalità inventario Odoo
        # può riusare un quant esistente e ignorare gli altri valori passati.
        quants = self.browse()
        for vals in vals_list:
            vals = dict(vals)
            secondary_qty = vals.pop('x_secondary_qty', 0.0)
            quant = super().create([vals])
            if secondary_qty:
                quant.x_secondary_qty = secondary_qty
            quants |= quant
        return quants
