# -*- coding: utf-8 -*-
from odoo import fields, models


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    rfid_tag_uid = fields.Char(string='RFID Tag UID', index=True)
    rfid_event_id = fields.Many2one('rfid.event', string='RFID Event', ondelete='set null')
    rfid_customer_location_id = fields.Many2one(
        'rfid.customer.location',
        string='Customer Location',
        ondelete='set null',
    )
    rfid_delivery_distance_km = fields.Float(
        string='Delivery Distance (km)',
        digits=(8, 2),
    )
    rfid_movement_edge_id = fields.Many2one(
        'rfid.movement.edge',
        string='Movement Edge',
        ondelete='set null',
    )

    def action_open_rfid_map(self):
        """Open the Leaflet factory map (external static page)."""
        return {
            'type': 'ir.actions.act_url',
            'url': '/industrial_rfid_tracking/static/factory_map.html',
            'target': 'new',
        }
