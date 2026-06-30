# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class ResPartner(models.Model):
    _inherit = 'res.partner'

    rfid_customer_location_ids = fields.One2many(
        'rfid.customer.location',
        'partner_id',
        string='RFID Customer Sites',
    )
    rfid_customer_location_count = fields.Integer(
        compute='_compute_rfid_counts',
    )
    rfid_delivery_count = fields.Integer(
        compute='_compute_rfid_counts',
    )
    rfid_crm_lead_count = fields.Integer(
        compute='_compute_rfid_counts',
    )

    @api.depends('rfid_customer_location_ids')
    def _compute_rfid_counts(self):
        Edge = self.env['rfid.movement.edge']
        Lead = self.env['crm.lead']
        for partner in self:
            loc_ids = partner.rfid_customer_location_ids.ids
            partner.rfid_customer_location_count = len(loc_ids)
            partner.rfid_delivery_count = Edge.search_count([
                ('to_customer_location_id', 'in', loc_ids),
            ]) if loc_ids else 0
            partner.rfid_crm_lead_count = Lead.search_count([
                ('partner_id', '=', partner.id),
                ('rfid_event_id', '!=', False),
            ])

    def action_view_rfid_customer_locations(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Customer Locations'),
            'res_model': 'rfid.customer.location',
            'view_mode': 'list,form',
            'domain': [('partner_id', '=', self.id)],
            'context': {'default_partner_id': self.id},
        }

    def action_view_rfid_deliveries(self):
        self.ensure_one()
        loc_ids = self.rfid_customer_location_ids.ids
        return {
            'type': 'ir.actions.act_window',
            'name': _('RFID Deliveries'),
            'res_model': 'rfid.movement.edge',
            'view_mode': 'list',
            'domain': [('to_customer_location_id', 'in', loc_ids)],
        }

    def action_view_rfid_crm_leads(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('RFID CRM Opportunities'),
            'res_model': 'crm.lead',
            'view_mode': 'list,form',
            'domain': [
                ('partner_id', '=', self.id),
                ('rfid_event_id', '!=', False),
            ],
            'context': {'default_partner_id': self.id},
        }
