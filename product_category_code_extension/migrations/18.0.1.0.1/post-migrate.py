from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Ricalcola il codice complessivo delle categorie esistenti.

    La colonna esiste già: Odoo non la ricalcola da solo quando il campo diventa calcolato.
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    categorie = env['product.category'].search([])
    env.add_to_compute(categorie._fields['codice_complessivo'], categorie)
    env.flush_all()
