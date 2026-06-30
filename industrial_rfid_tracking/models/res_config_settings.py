# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    rfid_api_key = fields.Char(
        string='RFID API Key',
        config_parameter='industrial_rfid_tracking.api_key',
        help='Shared secret sent by ESP32/Wokwi in the X-API-Key header. '
             'Leave empty to allow unauthenticated requests (development only).',
    )
    rfid_kafka_enabled = fields.Boolean(
        string='Enable Kafka Publishing',
        config_parameter='industrial_rfid_tracking.kafka_enabled',
    )
    rfid_kafka_bootstrap_servers = fields.Char(
        string='Kafka Bootstrap Servers',
        config_parameter='industrial_rfid_tracking.kafka_bootstrap_servers',
        default='localhost:9092',
    )
    rfid_kafka_topic_geo = fields.Char(
        string='Kafka Geo Topic',
        config_parameter='industrial_rfid_tracking.kafka_topic_geo',
        default='rfid.geo.events',
    )
    rfid_kafka_topic_graph = fields.Char(
        string='Kafka Graph Topic',
        config_parameter='industrial_rfid_tracking.kafka_topic_graph',
        default='rfid.graph.edges',
    )
    rfid_crm_auto_lead = fields.Boolean(
        string='Auto-create CRM Opportunity on Delivery',
        config_parameter='industrial_rfid_tracking.crm_auto_lead',
        default=True,
        help='When an RFID delivery scan arrives, open a CRM opportunity linked to the customer.',
    )
    rfid_mrp_enabled = fields.Boolean(
        string='RFID → Manufacturing Orders',
        config_parameter='industrial_rfid_tracking.mrp_enabled',
        default=True,
        help='Create/update Manufacturing Orders from sewing-line RFID events.',
    )
    rfid_mrp_default_qty = fields.Char(
        string='Default MO Quantity',
        config_parameter='industrial_rfid_tracking.mrp_default_qty',
        default='10',
    )
