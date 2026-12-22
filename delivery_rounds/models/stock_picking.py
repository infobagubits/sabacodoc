import pytz

from odoo import models, fields, api

class StockPicking(models.Model):
    _inherit = 'stock.picking'

    # Aspetto esteriore dei beni (sezione DDT - spedizioni)
    aspetto_esteriore_beni = fields.Selection(
        [
            ('pallet', 'Pallet'),
            ('a_vista', 'A vista'),
            ('scatole', 'Scatole'),
        ],
        string='Aspetto esteriore dei beni',
        help='Aspetto esteriore dei beni nella spedizione (sezione Informazioni DDT).',
    )

    # Campi correlati al giro di ordini
    giro_id = fields.Many2one(
        'giri.ordine',
        string="Giro di Consegna",
        related='sale_id.giro_id',
        readonly=True,
        help="Giro di consegna associato a questo picking",
        groups='delivery_rounds.group_delivery_rounds_user',
    )

    sequenza_consegna = fields.Integer(
        string="Sequenza di Consegna",
        related='sale_id.sequenza_consegna',
        readonly=True,
        help="Sequenza di consegna nel giro",
        groups='delivery_rounds.group_delivery_rounds_user',
    )

    data_giro = fields.Char(
        string="Data e giro",
        compute='_compute_data_giro',
        store=True,
        readonly=True,
        help="Data programmata (anno-mese-giorno) e nome del giro, in un unico valore: "
             "permette di raggruppare per data e giro con un solo livello (es. nel "
             "Codice a barre, che usa solo il primo raggruppamento).",
    )

    @api.depends('scheduled_date', 'sale_id.giro_id', 'sale_id.giro_id.name')
    def _compute_data_giro(self):
        tz = pytz.timezone('Europe/Rome')
        for picking in self:
            giorno = ''
            if picking.scheduled_date:
                giorno = pytz.utc.localize(picking.scheduled_date).astimezone(tz).strftime('%Y-%m-%d')
            giro = picking.sale_id.giro_id.name or 'Senza giro'
            picking.data_giro = '%s · %s' % (giorno, giro)
