import datetime
from odoo import models, fields, api, Command, _
from odoo.exceptions import ValidationError
import logging

_logger = logging.getLogger(__name__)

# Tipi di scrittura che concorrono alla quota annua di ammortamento
# (escluse rivalutazioni/svalutazioni, vendite e dismissioni).
DEPRECIATION_MOVE_TYPES = (False, 'depreciation')


class AccountAsset(models.Model):
    _inherit = "account.asset"

    # Aggiunge 'percentage' alle opzioni esistenti senza riscrivere l'intera selection.
    # ondelete: se il modulo viene disinstallato, i cespiti con questo metodo
    # tornano al valore di default ('linear').
    method = fields.Selection(
        selection_add=[('percentage', 'Percentuale Fiscale IT')],
        ondelete={'percentage': 'set default'},
    )

    # ------------------------------------------------------------------
    # Validazione
    # ------------------------------------------------------------------

    @api.constrains('method', 'method_progress_factor')
    def _check_method_percentage(self):
        for asset in self:
            if asset.method == 'percentage':
                if not (0.0 < asset.method_progress_factor <= 1.0):
                    raise ValidationError(
                        _("Il fattore decrescente deve essere compreso tra 0 (escluso) e 100%.")
                    )

    # ------------------------------------------------------------------
    # Onchange — reset del piano quando la percentuale cambia
    # ------------------------------------------------------------------

    @api.onchange('method_progress_factor')
    def _onchange_method_percentage(self):
        """
        Cancella le righe in bozza quando la percentuale cambia,
        coerentemente con onchange_consistent_board del modulo standard.
        """
        if self.method == 'percentage':
            self.write({'depreciation_move_ids': [Command.set([])]})

    # ------------------------------------------------------------------
    # Regole di calcolo (art. 102 TUIR)
    # ------------------------------------------------------------------

    def _get_percentage_start_date(self):
        """Data di partenza del piano: Data pro rata, altrimenti data di acquisto."""
        self.ensure_one()
        return self.prorata_date or self.acquisition_date or fields.Date.today()

    def _get_percentage_amounts(self):
        """
        Restituisce (rata primo anno, rata annua piena).

        Regola generale (art. 102 TUIR):
          - Anno 1    : base × (rate / 2)
          - Anno 2..N : base × rate
          - Ultimo    : il residuo

        Rata piena già dal primo anno se:
          - il conto cespite inizia per 03;
          - la Data pro rata cade in un anno successivo a quello di acquisto
            (il 50% vale solo per l'anno di acquisto).

        La base è total_depreciable_value (original_value - salvage_value).
        La percentuale è il campo standard "Fattore decrescente"
        (method_progress_factor), in scala 0-1.
        """
        self.ensure_one()
        base = self.total_depreciable_value
        if not base or not self.method_progress_factor:
            return 0.0, 0.0

        annual_amount = self.currency_id.round(base * self.method_progress_factor)

        start_date = self._get_percentage_start_date()
        acquisition_year = (self.acquisition_date or start_date).year
        conto_cespite = self.account_asset_id.code or ''
        if conto_cespite.startswith('03') or start_date.year != acquisition_year:
            first_year_amount = annual_amount
        else:
            first_year_amount = self.currency_id.round(annual_amount / 2.0)
        return first_year_amount, annual_amount

    def _get_percentage_year_quota(self, year):
        """Quota fiscale complessiva spettante per l'anno solare `year`."""
        self.ensure_one()
        start_year = self._get_percentage_start_date().year
        if year < start_year:
            return 0.0
        first_year_amount, annual_amount = self._get_percentage_amounts()
        return first_year_amount if year == start_year else annual_amount

    def _get_percentage_active_moves(self):
        """
        Scritture di ammortamento valide: bozze e registrate non stornate
        (stesso criterio usato dallo standard in _create_move_before_date).
        """
        self.ensure_one()
        moves = self.depreciation_move_ids
        posted = moves.filtered(lambda m: m.state == 'posted')
        reversed_moves = self.env['account.move'].search([
            ('reversed_entry_id', 'in', posted.ids),
            ('state', '=', 'posted'),
        ]).mapped('reversed_entry_id')
        return moves.filtered(
            lambda m: m.state == 'draft' or (
                m.state == 'posted'
                and not m.reversed_entry_id
                and m not in reversed_moves
            )
        )

    def _get_percentage_depreciated_in_year(self, year, before_date=None):
        """
        Importo già ammortizzato nell'anno `year` (solo quote di ammortamento,
        non rivalutazioni/svalutazioni), eventualmente limitato alle scritture
        con data < before_date.
        """
        self.ensure_one()
        moves = self._get_percentage_active_moves().filtered(
            lambda m: m.date.year == year
            and m.asset_move_type in DEPRECIATION_MOVE_TYPES
            and (not before_date or m.date < before_date)
        )
        return sum(moves.mapped('depreciation_value'))

    # ------------------------------------------------------------------
    # Quota per un periodo parziale (usata dallo standard)
    # ------------------------------------------------------------------

    def _compute_board_amount(self, residual_amount, period_start_date, period_end_date, *args, **kwargs):
        """
        Lo standard (_create_move_before_date, usato da Modifica ammortamento,
        Sospendi, Vendi e Dismetti) calcola qui la quota dall'ultima scrittura
        fino alla data dell'operazione. Il metodo standard gestisce solo
        linear/degressive: con 'percentage' andava in UnboundLocalError.

        Per 'percentage' la quota è la parte ancora da ammortizzare della quota
        fiscale dell'anno, ripartita in proporzione ai giorni del periodo.
        La differenza fino alla quota annua viene registrata al 31/12 da
        _compute_percentage_board, così il totale dell'anno resta invariato.

        Ritorna (giorni del periodo, importo), come lo standard.
        """
        if self.method != 'percentage':
            return super()._compute_board_amount(
                residual_amount, period_start_date, period_end_date, *args, **kwargs
            )

        self.ensure_one()
        days = (period_end_date - period_start_date).days + 1
        if self.currency_id.compare_amounts(residual_amount, 0) <= 0 or days <= 0:
            return max(days, 0), 0.0

        amount = 0.0
        current = period_start_date
        while current <= period_end_date:
            year_end = datetime.date(current.year, 12, 31)
            chunk_end = min(period_end_date, year_end)
            quota_left = max(
                self._get_percentage_year_quota(current.year)
                - self._get_percentage_depreciated_in_year(current.year, before_date=current),
                0.0,
            )
            days_left_in_year = (year_end - current).days + 1
            days_in_chunk = (chunk_end - current).days + 1
            amount += quota_left * days_in_chunk / days_left_in_year
            current = year_end + datetime.timedelta(days=1)

        amount = self.currency_id.round(min(amount, residual_amount))
        return days, amount

    # ------------------------------------------------------------------
    # Override compute_depreciation_board
    # ------------------------------------------------------------------

    def compute_depreciation_board(self, date=False):
        """
        Per i cespiti con metodo 'percentage' usa la logica personalizzata;
        per tutti gli altri delega al metodo standard.
        """
        percentage_assets = self.filtered(lambda a: a.method == 'percentage')
        other_assets = self - percentage_assets

        if other_assets:
            super(AccountAsset, other_assets).compute_depreciation_board(date)

        for asset in percentage_assets:
            asset._compute_percentage_board(date)
        return True

    def _compute_percentage_board(self, date=False):
        """
        Genera le scritture di ammortamento per il metodo percentuale fiscale.

        1. Le bozze con data >= date vengono cancellate e rigenerate; le scritture
           registrate (e le bozze precedenti a date) restano.
        2. Il residuo da ammortizzare è quello reale:
           base - già ammortizzato importato - scritture valide esistenti
           (incluse quote parziali e svalutazioni registrate dalla Modifica ammortamento).
        3. Il piano riparte dal giorno successivo all'ultima scrittura (o dalla
           Data pro rata / da `date`, se successivi), con una scrittura al 31/12
           per ogni anno. Nell'anno in corso si registra solo la parte di quota
           annua non ancora ammortizzata, così una quota parziale (es. alla data
           di una rivalutazione) non raddoppia l'anno.
        4. Le scritture con data passata vengono registrate se il cespite è in
           esercizio, come nel flusso standard.

        Esempio con base 10.000 € e rate 20%:
          2024 → 1.000 € (10%), 2025..2028 → 2.000 €, 2029 → 1.000 € residuo.
        """
        self.ensure_one()

        self.depreciation_move_ids.filtered(
            lambda m: m.state == 'draft' and (m.date >= date if date else True)
        ).unlink()

        first_year_amount, annual_amount = self._get_percentage_amounts()
        if self.currency_id.is_zero(annual_amount):
            _logger.warning(
                "Cespite %s (id=%s): piano di ammortamento vuoto "
                "(verificare valore ammortizzabile e percentuale).",
                self.name, self.id
            )
            return

        active_moves = self._get_percentage_active_moves()
        residual = self.currency_id.round(
            self.total_depreciable_value
            - self.already_depreciated_amount_import
            - sum(active_moves.mapped('depreciation_value'))
        )

        current = self._get_percentage_start_date()
        if active_moves:
            current = max(current, max(active_moves.mapped('date')) + datetime.timedelta(days=1))
        if date:
            current = max(current, date)

        move_vals_list = []
        # Limite di sicurezza contro cicli infiniti (es. percentuali minime).
        for _year in range(200):
            if self.currency_id.compare_amounts(residual, 0) <= 0:
                break

            year_end = datetime.date(current.year, 12, 31)
            quota_left = (
                self._get_percentage_year_quota(current.year)
                - self._get_percentage_depreciated_in_year(current.year)
            )
            amount = self.currency_id.round(min(max(quota_left, 0.0), residual))

            if not self.currency_id.is_zero(amount):
                move_vals_list.append(
                    self.env['account.move']._prepare_move_for_asset_depreciation({
                        'amount': amount,
                        'asset_id': self,
                        'depreciation_beginning_date': current,
                        'date': year_end,
                        'asset_number_days': (year_end - current).days + 1,
                        'asset_move_type': 'depreciation',
                    })
                )
                residual = self.currency_id.round(residual - amount)

            current = year_end + datetime.timedelta(days=1)

        if move_vals_list:
            new_moves = self.env['account.move'].create(move_vals_list)
            # Registra i movimenti passati per i cespiti in esercizio,
            # coerentemente con il comportamento standard.
            if self.state == 'open':
                new_moves._post()
