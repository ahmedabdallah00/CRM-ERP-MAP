# -*- coding: utf-8 -*-
import json
import logging

from odoo import fields

_logger = logging.getLogger(__name__)

try:
    from kafka import KafkaProducer
    KAFKA_AVAILABLE = True
except ImportError:
    KafkaProducer = None
    KAFKA_AVAILABLE = False


class RfidKafkaPublisher:
    """Publish geo-enriched RFID events to Kafka for graph DB / map consumers."""

    def __init__(self, env):
        self.env = env
        icp = env['ir.config_parameter'].sudo()
        self.enabled = icp.get_param('industrial_rfid_tracking.kafka_enabled', 'False') == 'True'
        self.bootstrap_servers = icp.get_param(
            'industrial_rfid_tracking.kafka_bootstrap_servers', 'localhost:9092',
        )
        self.topic_geo = icp.get_param(
            'industrial_rfid_tracking.kafka_topic_geo', 'rfid.geo.events',
        )
        self.topic_graph = icp.get_param(
            'industrial_rfid_tracking.kafka_topic_graph', 'rfid.graph.edges',
        )

    def publish_event(self, event, tag, reader, edge=None, customer_location=None):
        """Store in outbox and attempt Kafka publish."""
        if not event:
            return

        Outbox = self.env['rfid.kafka.outbox'].sudo()
        geo_payload = self._build_geo_payload(event, tag, reader, edge, customer_location)
        graph_payload = self._build_graph_payload(event, tag, reader, edge, customer_location)

        Outbox._register_outbox(
            self.topic_geo, event.tag_uid, geo_payload, event=event,
        )
        if edge:
            Outbox._register_outbox(
                self.topic_graph, f'{event.tag_uid}-{edge.id}', graph_payload, event=event,
            )

        if self.enabled:
            self._try_publish(self.topic_geo, event.tag_uid, geo_payload)
            if edge:
                self._try_publish(self.topic_graph, f'{event.tag_uid}-{edge.id}', graph_payload)

    def _build_geo_payload(self, event, tag, reader, edge, customer_location=None):
        loc = customer_location or (event.customer_location_id if event else None)
        lat = loc.latitude if loc else (reader.latitude if reader else None)
        lng = loc.longitude if loc else (reader.longitude if reader else None)
        return {
            'schema': 'rfid.geo.event.v1',
            'event_id': event.id,
            'event_name': event.name,
            'event_type': event.event_type,
            'tag_uid': event.tag_uid,
            'operator': event.operator,
            'reader_id': reader.reader_id if reader else event.reader_code,
            'station_name': reader.station_name if reader else None,
            'station_type': reader.station_type if reader else None,
            'customer_location': loc.code if loc else None,
            'customer_name': loc.name if loc else None,
            'partner_name': loc.partner_id.name if loc and loc.partner_id else None,
            'latitude': lat,
            'longitude': lng,
            'geo_address': loc.address if loc else (reader.geo_address if reader else None),
            'distance_m': edge.distance_m if edge else None,
            'timestamp': fields.Datetime.to_string(event.timestamp),
            'status': tag.status if tag else None,
            'google_maps_point': reader.google_maps_point_url if reader else None,
        }

    def _build_graph_payload(self, event, tag, reader, edge, customer_location=None):
        to_node = None
        if edge and edge.to_customer_location_id:
            c = edge.to_customer_location_id
            to_node = {
                'id': c.code,
                'name': c.name,
                'type': 'customer',
                'lat': c.latitude,
                'lng': c.longitude,
                'partner': c.partner_id.name if c.partner_id else None,
            }
        elif edge and edge.to_reader_id:
            to_node = self._node_dict(edge.to_reader_id)
        else:
            to_node = self._node_dict(reader)

        return {
            'schema': 'rfid.graph.edge.v1',
            'edge_id': edge.id if edge else None,
            'tag_uid': event.tag_uid,
            'event_id': event.id,
            'event_type': event.event_type,
            'timestamp': fields.Datetime.to_string(event.timestamp),
            'distance_m': edge.distance_m if edge else None,
            'nodes': {
                'from': self._node_dict(edge.from_reader_id) if edge and edge.from_reader_id else None,
                'to': to_node,
            },
            'geometry': {
                'type': 'LineString',
                'coordinates': [
                    [edge.from_longitude, edge.from_latitude],
                    [edge.to_longitude, edge.to_latitude],
                ] if edge else (
                    [[reader.longitude, reader.latitude], [reader.longitude, reader.latitude]]
                    if reader and reader.has_geo_coordinates else []
                ),
            },
        }

    def _node_dict(self, reader):
        if not reader:
            return None
        return {
            'id': reader.reader_id,
            'name': reader.station_name,
            'type': reader.station_type,
            'lat': reader.latitude,
            'lng': reader.longitude,
        }

    def _try_publish(self, topic, key, payload):
        if not KAFKA_AVAILABLE:
            _logger.info('kafka-python not installed; message stored in rfid.kafka.outbox only')
            return False
        try:
            producer = KafkaProducer(
                bootstrap_servers=self.bootstrap_servers.split(','),
                value_serializer=lambda v: json.dumps(v, default=str).encode('utf-8'),
                key_serializer=lambda k: k.encode('utf-8') if k else None,
            )
            producer.send(topic, key=key, value=payload)
            producer.flush(timeout=5)
            producer.close()
            return True
        except Exception as exc:
            _logger.warning('Kafka publish failed: %s', exc)
            return False
