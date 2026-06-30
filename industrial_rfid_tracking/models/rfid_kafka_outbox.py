# -*- coding: utf-8 -*-
import json

from odoo import fields, models


class RfidKafkaOutbox(models.Model):
    """Durable outbox for Kafka / graph-database stream consumers."""
    _name = 'rfid.kafka.outbox'
    _description = 'RFID Kafka Outbox'
    _order = 'create_date desc'

    name = fields.Char(required=True, index=True)
    topic = fields.Char(required=True, index=True)
    message_key = fields.Char(index=True)
    payload = fields.Text(required=True)
    state = fields.Selection(
        [('pending', 'Pending'), ('sent', 'Sent'), ('error', 'Error')],
        default='pending', required=True, index=True,
    )
    error_message = fields.Text()
    event_id = fields.Many2one('rfid.event', ondelete='set null')
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)

    def _register_outbox(self, topic, key, payload_dict, event=None):
        self.create({
            'name': key or f'evt-{event.id if event else "na"}',
            'topic': topic,
            'message_key': key,
            'payload': json.dumps(payload_dict, default=str, sort_keys=True),
            'event_id': event.id if event else False,
            'company_id': event.company_id.id if event else self.env.company.id,
        })
