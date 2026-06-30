# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class RfidTag(models.Model):
    _name = 'rfid.tag'
    _description = 'RFID Tag'
    _order = 'last_seen desc, tag_uid'
    _rec_name = 'tag_uid'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    tag_uid = fields.Char(
        string='Tag UID',
        required=True,
        index=True,
        tracking=True,
        help='Physical RFID UID (hex string from MFRC522/PN532).',
    )
    name = fields.Char(
        string='Reference',
        compute='_compute_name',
        store=True,
    )
    product_id = fields.Many2one(
        'product.product',
        string='Product',
        tracking=True,
        domain="[('type', 'in', ('product', 'consu'))]",
    )
    lot_id = fields.Many2one(
        'stock.lot',
        string='Lot/Serial',
        domain="[('product_id', '=', product_id)]",
        tracking=True,
    )
    batch_number = fields.Char(
        string='Batch Number',
        tracking=True,
        index=True,
    )
    location_id = fields.Many2one(
        'stock.location',
        string='Current Location',
        tracking=True,
        index=True,
    )
    status = fields.Selection(
        selection=[
            ('registered', 'Registered'),
            ('wip', 'Work In Progress'),
            ('in_transit', 'In Transit'),
            ('at_station', 'At Station'),
            ('completed', 'Completed'),
            ('scrapped', 'Scrapped'),
            ('lost', 'Lost'),
        ],
        string='Status',
        default='registered',
        required=True,
        tracking=True,
        index=True,
    )
    last_seen = fields.Datetime(string='Last Seen', readonly=True, index=True)
    last_reader_id = fields.Many2one('rfid.reader', string='Last Reader', readonly=True)
    last_operator = fields.Char(string='Last Operator', readonly=True)
    production_id = fields.Many2one(
        'mrp.production',
        string='Manufacturing Order',
        readonly=True,
    )
    event_ids = fields.One2many('rfid.event', 'tag_id', string='Events')
    event_count = fields.Integer(compute='_compute_event_count')
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
    )
    note = fields.Text()
    partner_id = fields.Many2one(
        'res.partner',
        string='CRM Customer',
        tracking=True,
        help='Retail customer linked when batch is delivered.',
    )

    _sql_constraints = [
        (
            'tag_uid_company_uniq',
            'unique(tag_uid, company_id)',
            'Tag UID must be unique per company.',
        ),
    ]

    @api.depends('tag_uid', 'product_id')
    def _compute_name(self):
        for tag in self:
            if tag.product_id:
                tag.name = f'{tag.tag_uid} — {tag.product_id.display_name}'
            else:
                tag.name = tag.tag_uid or _('New Tag')

    @api.depends('event_ids')
    def _compute_event_count(self):
        for tag in self:
            tag.event_count = len(tag.event_ids)

    @api.constrains('tag_uid')
    def _check_tag_uid(self):
        for tag in self:
            if not tag.tag_uid:
                continue
            normalized = tag.tag_uid.strip().upper()
            if normalized != tag.tag_uid:
                raise ValidationError(_('Tag UID must be uppercase without leading/trailing spaces.'))
            if ' ' in tag.tag_uid:
                raise ValidationError(_('Tag UID must not contain spaces.'))

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.lot_id and self.lot_id.product_id != self.product_id:
            self.lot_id = False

    def action_view_events(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('RFID Events'),
            'res_model': 'rfid.event',
            'view_mode': 'list,form',
            'domain': [('tag_id', '=', self.id)],
            'context': {'default_tag_id': self.id, 'default_tag_uid': self.tag_uid},
        }

    @api.model
    def normalize_uid(self, tag_uid):
        """Normalize UID from edge devices (Wokwi MFRC522, PN532, etc.)."""
        if not tag_uid:
            return False
        return str(tag_uid).strip().upper().replace(':', '').replace('-', '')

    @api.model
    def find_or_create_from_scan(self, tag_uid, vals=None):
        """Find tag by UID or auto-register unknown tags from edge scans."""
        normalized = self.normalize_uid(tag_uid)
        if not normalized:
            return self.env['rfid.tag']

        company = (vals or {}).get('company_id') and self.env['res.company'].browse(vals['company_id']) or self.env.company
        tag = self.search([
            ('tag_uid', '=', normalized),
            ('company_id', '=', company.id),
        ], limit=1)

        if tag:
            return tag

        create_vals = {
            'tag_uid': normalized,
            'company_id': company.id,
            'status': 'registered',
        }
        if vals:
            create_vals.update({k: v for k, v in vals.items() if k in self._fields and k not in ('tag_uid',)})
        return self.create(create_vals)

    @api.model
    def seed_mrp_demo_data(self):
        from odoo.addons.industrial_rfid_tracking.services.manufacturing_service import (
            RfidManufacturingService,
        )
        return RfidManufacturingService.seed_demo_master_data(self.env)

    def apply_scan(self, reader, event_type, operator=None, timestamp=None):
        """Update tag state from a reader scan — called by rfid.event."""
        self.ensure_one()
        timestamp = timestamp or fields.Datetime.now()
        location = reader.location_id if reader else False

        status_map = {
            'operator_login': 'at_station',
            'machine_start': 'wip',
            'production': 'wip',
            'machine_stop': 'at_station',
            'scan': 'at_station',
            'arrival': 'at_station',
            'departure': 'in_transit',
            'heartbeat': self.status,
        }
        new_status = status_map.get(event_type, 'at_station')

        write_vals = {
            'last_seen': timestamp,
            'last_reader_id': reader.id if reader else False,
            'last_operator': operator or self.last_operator,
            'status': new_status,
        }
        if location:
            write_vals['location_id'] = location.id

        self.write(write_vals)
