/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { BackorderDialog } from "@stock_barcode/components/backorder_dialog";
import BarcodePickingModel from "@stock_barcode/models/barcode_picking_model";

// Il dialog viene creato dal servizio dialog e non vede env.model:
// teniamo un riferimento al modello del picking in validazione.
let validatingModel = null;

patch(BarcodePickingModel.prototype, {
    async validate() {
        validatingModel = this;
        return super.validate(...arguments);
    },
});

patch(BackorderDialog.prototype, {
    /**
     * Valida il trasferimento senza creare il residuo (backorder):
     * le quantità mancanti vengono annullate.
     */
    async _onApplyNoBackorder() {
        const model = validatingModel;
        const previousContext = model.validateContext;
        model.validateContext = {
            ...previousContext,
            picking_ids_not_to_backorder: model.resId,
        };
        try {
            await this.props.onApply();
        } finally {
            model.validateContext = previousContext;
        }
        this.props.close();
    },
});
