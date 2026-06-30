# -*- coding: utf-8 -*-
"""Create CRM opportunities from RFID delivery events."""
import logging

_logger = logging.getLogger(__name__)


class RfidCrmBridgeService:

    def __init__(self, env):
        self.env = env

    def _auto_lead_enabled(self):
        return self.env['ir.config_parameter'].sudo().get_param(
            'industrial_rfid_tracking.crm_auto_lead', 'True',
        ) == 'True'

    def _salesperson_id(self):
        """Assign opportunities to the logged-in user, or admin for demo/seed."""
        user = self.env.user
        if user and user.has_group('sales_team.group_sale_salesman'):
            return user.id
        admin = self.env.ref('base.user_admin', raise_if_not_found=False)
        return admin.id if admin else user.id

    def create_delivery_opportunity(self, event, tag, customer_location, edge):
        """Open a CRM opportunity when a batch is delivered to a customer site."""
        if not self._auto_lead_enabled():
            return self.env['crm.lead']
        if not customer_location or not customer_location.partner_id:
            return self.env['crm.lead']

        partner = customer_location.partner_id
        Lead = self.env['crm.lead'].sudo()
        tag_uid = tag.tag_uid if tag else event.tag_uid
        road_km = edge.distance_km if edge else customer_location.distance_from_factory_km
        name = f'RFID Delivery — {tag_uid} → {customer_location.name}'

        existing = Lead.search([
            ('rfid_event_id', '=', event.id),
        ], limit=1)
        if existing:
            return existing

        description = (
            f'Automatic CRM record from RFID delivery scan.\n\n'
            f'Tag UID: {tag_uid}\n'
            f'Customer site: {customer_location.name} ({customer_location.code})\n'
            f'Site type: {customer_location.location_type}\n'
            f'Road distance: {road_km:.2f} km\n'
            f'CRM contact: {partner.name}\n'
            f'Phone: {partner.phone or "—"}\n'
            f'Email: {partner.email or "—"}\n'
            f'Address: {customer_location.address or partner.contact_address or "—"}'
        )

        lead_vals = {
            'name': name,
            'partner_id': partner.id,
            'type': 'opportunity',
            'user_id': self._salesperson_id(),
            'description': description,
            'rfid_tag_uid': tag_uid,
            'rfid_event_id': event.id,
            'rfid_customer_location_id': customer_location.id,
            'rfid_delivery_distance_km': road_km,
            'rfid_movement_edge_id': edge.id if edge else False,
        }
        try:
            lead = Lead.create(lead_vals)
            if edge:
                edge.sudo().write({'crm_lead_id': lead.id})
            return lead
        except Exception:
            _logger.exception('Failed to create CRM opportunity for RFID event %s', event.id)
            return self.env['crm.lead']
