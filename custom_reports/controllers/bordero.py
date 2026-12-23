from odoo import http
from odoo.http import content_disposition, request


class BorderoController(http.Controller):
    @http.route(
        '/custom_reports/bordero/<model("stock.bordero.wizard"):wizard>',
        type="http", auth="user", methods=["GET"], readonly=True,
    )
    def download_bordero(self, wizard):
        filename, content = wizard.picking_ids._get_bordero_xlsx(wizard._get_pallets())
        return request.make_response(content, headers=[
            ("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            ("Content-Disposition", content_disposition(filename)),
            ("Cache-Control", "private, no-store"),
        ])
