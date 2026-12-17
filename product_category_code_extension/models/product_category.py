from odoo import models, fields, api
from odoo.exceptions import ValidationError


class ProductCategory(models.Model):
    _inherit = 'product.category'

    codice = fields.Char(
        string='Codice',
        help='Codice della categoria'
    )
    
    codice_complessivo = fields.Char(
        string='Codice complessivo',
        help='Codice complessivo della categoria',
        compute='_compute_codice_complessivo',
        store=True,
        recursive=True,
    )
    
    livello = fields.Integer(
        string='Livello',
        help='Livello della categoria nella gerarchia',
        readonly=True,
        compute='_compute_livello',
        store=True
    )

    @api.depends('parent_id')
    def _compute_livello(self):
        """Calcola il livello basato sulla gerarchia dei genitori"""
        for record in self:
            level = 1
            parent = record.parent_id
            while parent:
                level += 1
                parent = parent.parent_id
            record.livello = level

    @api.depends('codice', 'parent_id.codice_complessivo')
    def _compute_codice_complessivo(self):
        """Codice complessivo della categoria superiore seguito dal codice della categoria"""
        for record in self:
            record.codice_complessivo = (
                (record.parent_id.codice_complessivo or '') + (record.codice or '')
            ) or False

    def write(self, vals):
        """Verifica codici duplicati e gerarchie circolari"""
        
        for record in self:
            if(record["codice"] and record["codice"].strip() != ''):
                procuct_category = self.env['product.category'].search([('codice', '=', record["codice"]),('parent_id', '=', record["parent_id"]["id"] if record["parent_id"] else False)])
                if((len(procuct_category) > 0 and procuct_category[0].id != record.id) or len(procuct_category) > 1):
                    raise ValidationError("Il codice {} è già utilizzato in un'altra categoria con lo stesso genitore.".format(record["codice"]))
        
        
        if 'parent_id' in vals:
            # Verifica se non sta creando loop infinito
            for record in self:
                if vals['parent_id']:
                    parent = self.browse(vals['parent_id'])
                    if record.id in parent._get_all_parent_ids():
                        raise ValidationError("Non è possibile creare una gerarchia circolare!")
        
        return super().write(vals)

    def _get_all_parent_ids(self):
        """Restituisce tutti gli ID dei genitori nella gerarchia"""
        parent_ids = []
        current = self.parent_id
        while current:
            parent_ids.append(current.id)
            current = current.parent_id
        return parent_ids

    @api.constrains('parent_id')
    def _check_parent_recursion(self):
        """Verifica se non ci sono ricorsioni nella gerarchia"""
        for record in self:
            if record.parent_id and record.id in record._get_all_parent_ids():
                raise ValidationError("Non è possibile creare una gerarchia circolare!")