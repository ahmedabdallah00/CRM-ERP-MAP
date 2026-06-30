# -*- coding: utf-8 -*-
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestRfidTracking(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Reader = cls.env['rfid.reader']
        cls.Tag = cls.env['rfid.tag']
        cls.Event = cls.env['rfid.event']

        cls.reader = cls.Reader.create({
            'reader_id': 'TEST-MACHINE01',
            'station_name': 'Test Sewing Station',
            'station_type': 'sewing',
            'status': 'offline',
        })

    def test_tag_uid_normalization(self):
        self.assertEqual(self.Tag.normalize_uid('a1:b2-c3'), 'A1B2C3')
        self.assertEqual(self.Tag.normalize_uid('  DEADBEEF  '), 'DEADBEEF')

    def test_reader_unique_constraint(self):
        with self.assertRaises(Exception):
            self.Reader.create({
                'reader_id': 'TEST-MACHINE01',
                'station_name': 'Duplicate Reader',
                'station_type': 'sewing',
            })

    def test_find_or_create_tag(self):
        tag = self.Tag.find_or_create_from_scan('FABRIC001')
        self.assertEqual(tag.tag_uid, 'FABRIC001')
        self.assertEqual(tag.status, 'registered')

        same = self.Tag.find_or_create_from_scan('fabric001')
        self.assertEqual(same.id, tag.id)

    def test_wokwi_operator_login_event(self):
        """Simulates Wokwi LOGIN step — operator badge without fabric RFID."""
        event = self.Event.register_scan({
            'machine_id': 'TEST-MACHINE01',
            'operator_id': 'OP-001',
            'event': 'login',
            'machine_state': 'IDLE',
            'source': 'wokwi',
        })
        self.assertEqual(event.event_type, 'operator_login')
        self.assertEqual(event.tag_uid, 'OP-001')
        self.assertEqual(event.reader_id, self.reader)
        self.assertEqual(event.tag_id.tag_uid, 'OP-001')
        self.assertEqual(event.tag_id.status, 'at_station')

    def test_wokwi_production_event(self):
        event = self.Event.register_scan({
            'machine_id': 'TEST-MACHINE01',
            'operator_id': 'OP-001',
            'event': 'production',
            'production_count': 5,
            'machine_state': 'RUNNING',
            'source': 'wokwi',
        })
        self.assertEqual(event.event_type, 'production')
        self.assertEqual(event.production_count, 5)
        self.assertEqual(event.tag_id.status, 'wip')

    def test_heartbeat_updates_reader(self):
        self.Event.register_scan({
            'machine_id': 'TEST-MACHINE01',
            'event': 'heartbeat',
            'source': 'wokwi',
        })
        self.assertEqual(self.reader.status, 'online')
        self.assertTrue(self.reader.last_heartbeat)

    def test_event_type_mapping(self):
        self.assertEqual(
            self.Event._map_event_type({'event': 'machine_started'}),
            'machine_start',
        )
        self.assertEqual(
            self.Event._map_event_type({'event_name': 'STOP'}),
            'machine_stop',
        )
