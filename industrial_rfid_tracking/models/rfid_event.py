# -*- coding: utf-8 -*-
import json

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class RfidEvent(models.Model):
    _name = 'rfid.event'
    _description = 'RFID Event'
    _order = 'timestamp desc, id desc'
    _rec_name = 'display_name'

    name = fields.Char(
        string='Reference',
        readonly=True,
        copy=False,
    )
    display_name = fields.Char(compute='_compute_display_name', store=True)
    tag_uid = fields.Char(
        string='Tag UID',
        index=True,
        help='Fabric roll UID or operator badge ID from the edge device.',
    )
    tag_id = fields.Many2one(
        'rfid.tag',
        string='RFID Tag',
        ondelete='set null',
        index=True,
    )
    timestamp = fields.Datetime(
        string='Timestamp',
        required=True,
        default=fields.Datetime.now,
        index=True,
    )
    reader_id = fields.Many2one(
        'rfid.reader',
        string='Reader',
        ondelete='restrict',
        index=True,
    )
    reader_code = fields.Char(
        string='Reader Code',
        help='Raw reader identifier when no matching rfid.reader record exists yet.',
        index=True,
    )
    location_id = fields.Many2one(
        'stock.location',
        string='Location',
        index=True,
    )
    event_type = fields.Selection(
        selection=[
            ('scan', 'Scan'),
            ('arrival', 'Arrival'),
            ('departure', 'Departure'),
            ('operator_login', 'Operator Login'),
            ('machine_start', 'Machine Start'),
            ('machine_stop', 'Machine Stop'),
            ('production', 'Production Increment'),
            ('delivery', 'Customer Delivery'),
            ('heartbeat', 'Heartbeat'),
            ('error', 'Error'),
        ],
        string='Event Type',
        required=True,
        default='scan',
        index=True,
    )
    operator = fields.Char(
        string='Operator',
        help='Operator badge ID from RFID or manual login (e.g. OP-001).',
        index=True,
    )
    machine_state = fields.Char(string='Machine State')
    production_count = fields.Integer(string='Production Count')
    payload = fields.Text(
        string='Raw Payload',
        help='Original JSON from edge device — stored for Digital Twin replay.',
    )
    processed = fields.Boolean(
        string='Processed',
        default=False,
        readonly=True,
        help='Set when downstream MRP/Inventory hooks have run.',
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
    )

    # Wokwi / ESP32 metadata
    factory_id = fields.Char(string='Factory ID')
    line_id = fields.Char(string='Line ID')
    firmware_version = fields.Char(string='Firmware Version')
    source = fields.Char(string='Source', default='api')
    customer_location_id = fields.Many2one(
        'rfid.customer.location',
        string='Customer Location',
        ondelete='set null',
        index=True,
    )
    production_id = fields.Many2one(
        'mrp.production',
        string='Manufacturing Order',
        ondelete='set null',
        index=True,
        readonly=True,
    )

    @api.depends('tag_uid', 'event_type', 'timestamp', 'reader_id')
    def _compute_display_name(self):
        for event in self:
            reader = event.reader_id.station_name if event.reader_id else event.reader_code or '?'
            ts = event.timestamp or fields.Datetime.now()
            event.display_name = f'{event.tag_uid or "—"} @ {reader} [{event.event_type}] {ts}'

    @api.model_create_multi
    def create(self, vals_list):
        sequence = self.env['ir.sequence']
        for vals in vals_list:
            if not vals.get('name'):
                vals['name'] = sequence.next_by_code('rfid.event') or '/'
            if vals.get('tag_uid'):
                vals['tag_uid'] = self.env['rfid.tag'].normalize_uid(vals['tag_uid'])
            if isinstance(vals.get('payload'), dict):
                vals['payload'] = json.dumps(vals['payload'], sort_keys=True)
        events = super().create(vals_list)
        events._process_events()
        return events

    def _process_events(self):
        """Core scan pipeline — tags, readers, geo graph, and MRP hooks."""
        Tag = self.env['rfid.tag']
        Reader = self.env['rfid.reader']

        for event in self:
            reader = event.reader_id
            if not reader and event.reader_code:
                reader = Reader.find_by_reader_id(event.reader_code, company=event.company_id)
                if reader:
                    event.reader_id = reader.id

            if not event.location_id and reader and reader.location_id:
                event.location_id = reader.location_id.id

            if event.event_type == 'heartbeat':
                if reader:
                    reader.register_heartbeat()
                continue

            if reader and event.event_type != 'heartbeat':
                reader.write({'status': 'online', 'last_heartbeat': event.timestamp})

            tag_uid = event.tag_uid
            if not tag_uid and event.operator and event.operator != 'NO-OP':
                tag_uid = event.operator
                event.tag_uid = tag_uid

            if not tag_uid:
                continue

            tag = Tag.find_or_create_from_scan(
                tag_uid,
                vals={'company_id': event.company_id.id},
            )
            event.tag_id = tag.id

            customer_loc = event.customer_location_id
            if not customer_loc and event.payload:
                try:
                    pl = json.loads(event.payload) if isinstance(event.payload, str) else event.payload
                    code = pl.get('customer_location') or pl.get('customer_code') or pl.get('location_code')
                    if code:
                        customer_loc = self.env['rfid.customer.location'].find_by_code(
                            code, company=event.company_id,
                        )
                        if customer_loc:
                            event.customer_location_id = customer_loc.id
                except (TypeError, ValueError):
                    pass

            if event.event_type == 'delivery' and customer_loc:
                from_reader = reader or self.env['rfid.reader'].search(
                    [('reader_id', '=', 'WH-01')], limit=1,
                )
                if customer_loc.partner_id:
                    tag.write({'partner_id': customer_loc.partner_id.id})
                self._publish_delivery_graph(event, tag, from_reader, customer_loc)
                continue

            prev_reader = tag.last_reader_id
            tag.apply_scan(
                reader=reader,
                event_type=event.event_type,
                operator=event.operator,
                timestamp=event.timestamp,
            )
            self._publish_geo_graph(event, tag, reader, prev_reader=prev_reader)
            self._apply_manufacturing(event, tag, reader)

    def _apply_manufacturing(self, event, tag, reader):
        try:
            from odoo.addons.industrial_rfid_tracking.services.manufacturing_service import (
                RfidManufacturingService,
            )
            RfidManufacturingService(self.env).handle_event(event, tag, reader)
        except Exception:
            import logging
            logging.getLogger(__name__).exception('MRP hook failed for event %s', event.id)

    def _publish_delivery_graph(self, event, tag, from_reader, customer_location):
        """Warehouse → customer delivery edge with distance + Kafka."""
        Edge = self.env['rfid.movement.edge']
        edge = Edge.create_delivery_edge(
            tag=tag,
            from_reader=from_reader,
            customer_location=customer_location,
            event=event,
            event_type='delivery',
        )
        try:
            from odoo.addons.industrial_rfid_tracking.services.kafka_publisher import RfidKafkaPublisher
            RfidKafkaPublisher(self.env).publish_event(
                event, tag, from_reader, edge=edge, customer_location=customer_location,
            )
        except Exception:
            import logging
            logging.getLogger(__name__).exception('Delivery/Kafka publish failed for event %s', event.id)
        try:
            from odoo.addons.industrial_rfid_tracking.services.crm_bridge_service import RfidCrmBridgeService
            RfidCrmBridgeService(self.env).create_delivery_opportunity(
                event, tag, customer_location, edge,
            )
        except Exception:
            import logging
            logging.getLogger(__name__).exception('CRM lead creation failed for event %s', event.id)

    def _publish_geo_graph(self, event, tag, reader, prev_reader=None):
        """Create graph edges and stream geo payload to Kafka outbox."""
        Edge = self.env['rfid.movement.edge']
        edge = Edge.create_from_event(event, tag, reader, prev_reader=prev_reader)
        try:
            from odoo.addons.industrial_rfid_tracking.services.kafka_publisher import RfidKafkaPublisher
            RfidKafkaPublisher(self.env).publish_event(event, tag, reader, edge=edge or None)
        except Exception:
            import logging
            logging.getLogger(__name__).exception('Geo/Kafka publish failed for event %s', event.id)

    @api.model
    def register_scan(self, payload):
        """
        Unified entry point for REST API and future MQTT bridge.
        Accepts dict payloads from Wokwi ESP-IDF, PlatformIO MVP, or curl.
        """
        if not isinstance(payload, dict):
            raise UserError(_('Payload must be a JSON object.'))

        event_type = self._map_event_type(payload)
        tag_uid = payload.get('tag_uid') or payload.get('tag_id') or payload.get('uid')
        operator = payload.get('operator_id') or payload.get('operator')
        reader_code = (
            payload.get('reader_id')
            or payload.get('machine_id')
            or payload.get('reader_code')
        )

        # Wokwi sim: operator badge acts as tag until MFRC522 UID is wired
        if not tag_uid and operator and operator != 'NO-OP':
            tag_uid = operator
        elif not tag_uid and reader_code:
            tag_uid = f'SESSION-{reader_code}'

        vals = {
            'tag_uid': tag_uid,
            'reader_code': reader_code,
            'event_type': event_type,
            'operator': operator,
            'machine_state': payload.get('machine_state'),
            'production_count': payload.get('production_count'),
            'factory_id': payload.get('factory_id'),
            'line_id': payload.get('line_id'),
            'firmware_version': payload.get('firmware_version'),
            'source': payload.get('source', 'api'),
            'payload': payload,
        }

        if payload.get('timestamp'):
            vals['timestamp'] = payload['timestamp']
        elif payload.get('timestamp_ms'):
            # Edge devices send millis since boot — use server time for now;
            # Milestone 4 will add device clock sync.
            vals['timestamp'] = fields.Datetime.now()

        return self.create(vals)

    @api.model
    def _map_event_type(self, payload):
        """Map Wokwi / MVP event names to Odoo selection values."""
        raw = (
            payload.get('event_type')
            or payload.get('event')
            or payload.get('event_name')
            or 'scan'
        )
        mapping = {
            'scan': 'scan',
            'login': 'operator_login',
            'operator_login': 'operator_login',
            'operator_logged_in': 'operator_login',
            'start': 'machine_start',
            'machine_start': 'machine_start',
            'machine_started': 'machine_start',
            'stop': 'machine_stop',
            'machine_stop': 'machine_stop',
            'machine_stopped': 'machine_stop',
            'prod': 'production',
            'production': 'production',
            'production_incremented': 'production',
            'delivery': 'delivery',
            'customer_delivery': 'delivery',
            'heartbeat': 'heartbeat',
            'arrival': 'arrival',
            'departure': 'departure',
            'error': 'error',
            'boot': 'heartbeat',
            'reset': 'scan',
        }
        return mapping.get(str(raw).lower(), 'scan')
