from odoo import api, fields, models, _
from odoo.tools import float_compare


class AssetModify(models.TransientModel):
    _inherit = 'asset.modify'

    asset_method = fields.Selection(related='asset_id.method')
    method_progress_factor = fields.Float(
        string="Percentuale annua",
        compute='_compute_method_progress_factor',
        store=True,
        readonly=False,
        help="Percentuale di ammortamento annua del metodo Percentuale Fiscale IT "
             "(campo \"Fattore decrescente\" del cespite). La nuova percentuale vale "
             "per l'intero anno della modifica e per quelli successivi.",
    )

    @api.depends('asset_id')
    def _compute_method_progress_factor(self):
        for wizard in self:
            wizard.method_progress_factor = wizard.asset_id.method_progress_factor

    def modify(self):
        """
        Con il metodo 'percentage' la percentuale si modifica qui al posto della
        durata. Viene scritta sul cespite (e sui cespiti figli a percentuale)
        prima del flusso standard, così la quota alla data della modifica e il
        nuovo piano usano già la nuova percentuale.
        """
        self.ensure_one()
        asset = self.asset_id
        children = self.env['account.asset']

        if asset.method == 'percentage' and float_compare(
            self.method_progress_factor, asset.method_progress_factor, precision_digits=6
        ):
            old_factor = asset.method_progress_factor
            children = asset.children_ids.filtered(lambda c: c.method == 'percentage')
            (asset | children).write({'method_progress_factor': self.method_progress_factor})
            asset.message_post(body=_(
                "Percentuale di ammortamento modificata da %(old)s%% a %(new)s%%.",
                old=round(old_factor * 100, 2),
                new=round(self.method_progress_factor * 100, 2),
            ))

        res = super().modify()

        # Lo standard ricalcola i figli solo se cambia la durata:
        # con la nuova percentuale vanno ricalcolati anche loro.
        if children:
            children.compute_depreciation_board()
        return res
