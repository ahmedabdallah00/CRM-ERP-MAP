# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class RfidReader(models.Model):
    _name = 'rfid.reader'
    _description = 'RFID Reader'
    _order = 'station_name, reader_id'
    _rec_name = 'station_name'

    reader_id = fields.Char(
        string='Reader ID',
        required=True,
        index=True,
        help='Unique hardware identifier sent by edge devices (e.g. MACHINE01).',
    )
    station_name = fields.Char(
        string='Station Name',
        required=True,
        help='Human-readable station label (e.g. Knitting Line 1).',
    )
    station_type = fields.Selection(
        selection=[
            ('knitting', 'Knitting'),
            ('cutting', 'Cutting'),
            ('sewing', 'Sewing'),
            ('finishing', 'Finishing'),
            ('packaging', 'Packaging'),
            ('warehouse', 'Warehouse'),
            ('other', 'Other'),
        ],
        string='Station Type',
        default='other',
        required=True,
    )
    ip_address = fields.Char(string='IP Address')
    location_id = fields.Many2one(
        'stock.location',
        string='Stock Location',
        domain="[('usage', 'in', ('internal', 'production'))]",
        help='Inventory location updated when tags are scanned at this reader.',
    )
    status = fields.Selection(
        selection=[
            ('online', 'Online'),
            ('offline', 'Offline'),
            ('error', 'Error'),
            ('maintenance', 'Maintenance'),
        ],
        string='Status',
        default='offline',
        required=True,
        index=True,
    )
    last_heartbeat = fields.Datetime(string='Last Heartbeat', readonly=True)
    event_count = fields.Integer(compute='_compute_event_count')
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
    )
    note = fields.Text()

    # Geo / Google Maps / graph database
    latitude = fields.Float(string='Latitude', digits=(10, 7), index=True)
    longitude = fields.Float(string='Longitude', digits=(10, 7), index=True)
    geo_address = fields.Char(string='Address')
    floor_level = fields.Integer(string='Floor', default=0)
    sequence_in_line = fields.Integer(
        string='Line Sequence',
        default=10,
        help='Order of station along the production line (used for graph layout).',
    )
    google_maps_point_url = fields.Char(
        string='Google Maps',
        compute='_compute_google_maps_urls',
    )
    has_geo_coordinates = fields.Boolean(compute='_compute_has_geo_coordinates')

    @api.depends('latitude', 'longitude')
    def _compute_has_geo_coordinates(self):
        for reader in self:
            reader.has_geo_coordinates = bool(reader.latitude and reader.longitude)

    @api.depends('latitude', 'longitude', 'geo_address')
    def _compute_google_maps_urls(self):
        for reader in self:
            if reader.latitude and reader.longitude:
                reader.google_maps_point_url = (
                    f'https://www.google.com/maps?q={reader.latitude},{reader.longitude}'
                )
            elif reader.geo_address:
                from urllib.parse import quote
                reader.google_maps_point_url = (
                    f'https://www.google.com/maps/search/?api=1&query={quote(reader.geo_address)}'
                )
            else:
                reader.google_maps_point_url = False

    def action_open_google_maps(self):
        self.ensure_one()
        if not self.google_maps_point_url:
            return False
        return {
            'type': 'ir.actions.act_url',
            'url': self.google_maps_point_url,
            'target': 'new',
        }

    _sql_constraints = [
        (
            'reader_id_company_uniq',
            'unique(reader_id, company_id)',
            'Reader ID must be unique per company.',
        ),
    ]

    @api.depends()
    def _compute_event_count(self):
        event_data = self.env['rfid.event'].read_group(
            [('reader_id', 'in', self.ids)],
            ['reader_id'],
            ['reader_id'],
        )
        counts = {row['reader_id'][0]: row['reader_id_count'] for row in event_data}
        for reader in self:
            reader.event_count = counts.get(reader.id, 0)

    @api.constrains('reader_id')
    def _check_reader_id(self):
        for reader in self:
            if reader.reader_id and ' ' in reader.reader_id:
                raise ValidationError(_('Reader ID must not contain spaces.'))

    def action_view_events(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('RFID Events'),
            'res_model': 'rfid.event',
            'view_mode': 'list,form',
            'domain': [('reader_id', '=', self.id)],
            'context': {'default_reader_id': self.id},
        }

    @api.model
    def apply_factory_coordinates(self):
        """Apply real factory GPS — runs on upgrade (bypasses noupdate data records)."""
        coords = {
            'MACHINE01': (
                30.990318682749763,
                31.162319671162937,
                'Sewing Line 1, UNIDO Textile Factory',
            ),
            'WH-01': (
                30.99041634900204,
                31.162429931908655,
                'Warehouse Gate, UNIDO Textile Factory',
            ),
        }
        for reader_id, (lat, lng, address) in coords.items():
            reader = self.search([('reader_id', '=', reader_id)], limit=1)
            if reader:
                reader.write({
                    'latitude': lat,
                    'longitude': lng,
                    'geo_address': address,
                })
        # Hide old Cairo demo stations from map (not at real factory site)
        self.search([('reader_id', 'in', ['KNIT-01', 'CUT-01'])]).write({'active': False})

    @api.model
    def find_by_reader_id(self, reader_id, company=None):
        """Resolve a reader from the edge-device identifier."""
        if not reader_id:
            return self.env['rfid.reader']
        company = company or self.env.company
        reader = self.search([
            ('reader_id', '=', reader_id),
            ('company_id', '=', company.id),
        ], limit=1)
        if not reader:
            reader = self.search([('reader_id', '=', reader_id)], limit=1)
        return reader

    def register_heartbeat(self):
        """Mark reader online — called from API/MQTT heartbeat events."""
        self.write({
            'status': 'online',
            'last_heartbeat': fields.Datetime.now(),
        })
