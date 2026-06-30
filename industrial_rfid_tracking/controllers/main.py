# -*- coding: utf-8 -*-
import json
import logging

from odoo import http
from odoo.http import request, Response

_logger = logging.getLogger(__name__)


class RfidApiController(http.Controller):
    """REST API for ESP32 / Wokwi edge devices."""

    # ------------------------------------------------------------------ helpers

    def _get_api_key(self):
        return request.env['ir.config_parameter'].sudo().get_param(
            'industrial_rfid_tracking.api_key', ''
        )

    def _check_api_key(self):
        expected = self._get_api_key()
        if not expected:
            # Dev mode: no key configured — accept all requests (log a warning).
            _logger.warning('RFID API key not set — accepting unauthenticated request.')
            return True
        provided = (
            request.httprequest.headers.get('X-API-Key')
            or request.httprequest.headers.get('x-api-key')
            or request.params.get('api_key')
        )
        return provided == expected

    def _json_response(self, data, status=200):
        return Response(
            json.dumps(data, default=str),
            status=status,
            content_type='application/json',
        )

    def _error(self, message, status=400):
        return self._json_response({'success': False, 'error': message}, status=status)

    def _parse_json_body(self):
        raw = request.httprequest.get_data(as_text=True)
        if not raw:
            return {}
        return json.loads(raw)

    def _event_to_dict(self, event):
        return {
            'id': event.id,
            'name': event.name,
            'tag_uid': event.tag_uid,
            'event_type': event.event_type,
            'timestamp': event.timestamp,
            'reader_id': event.reader_id.reader_id if event.reader_id else event.reader_code,
            'operator': event.operator,
            'location': event.location_id.complete_name if event.location_id else None,
            'machine_state': event.machine_state,
            'production_count': event.production_count,
        }

    # ------------------------------------------------------------------ routes

    @http.route('/api/rfid/scan', type='http', auth='public', methods=['POST'], csrf=False)
    def rfid_scan(self, **kwargs):
        """
        Receive a scan / machine event from Wokwi or ESP32.

        Example body:
        {
            "machine_id": "MACHINE01",
            "operator_id": "OP-001",
            "event": "login",
            "source": "wokwi"
        }
        """
        if not self._check_api_key():
            return self._error('Invalid or missing API key.', 401)

        try:
            payload = self._parse_json_body()
        except json.JSONDecodeError:
            return self._error('Invalid JSON body.', 400)

        if not payload:
            return self._error('Empty request body.', 400)

        try:
            event = request.env['rfid.event'].sudo().register_scan(payload)
            return self._json_response({
                'success': True,
                'event_id': event.id,
                'event_name': event.name,
                'event_type': event.event_type,
                'tag_uid': event.tag_uid,
                'reader': event.reader_id.station_name if event.reader_id else event.reader_code,
            })
        except Exception as exc:
            _logger.exception('RFID scan processing failed')
            return self._error(str(exc), 500)

    @http.route('/api/rfid/tag/<string:uid>', type='http', auth='public', methods=['GET'], csrf=False)
    def rfid_tag(self, uid, **kwargs):
        """Return current state of an RFID tag by UID."""
        if not self._check_api_key():
            return self._error('Invalid or missing API key.', 401)

        Tag = request.env['rfid.tag'].sudo()
        normalized = Tag.normalize_uid(uid)
        tag = Tag.search([('tag_uid', '=', normalized)], limit=1)
        if not tag:
            return self._error(f'Tag {uid} not found.', 404)

        return self._json_response({
            'success': True,
            'tag_uid': tag.tag_uid,
            'status': tag.status,
            'product': tag.product_id.display_name if tag.product_id else None,
            'batch_number': tag.batch_number,
            'location': tag.location_id.complete_name if tag.location_id else None,
            'last_seen': tag.last_seen,
            'last_operator': tag.last_operator,
            'reader': tag.last_reader_id.station_name if tag.last_reader_id else None,
        })

    @http.route('/api/rfid/events', type='http', auth='public', methods=['GET'], csrf=False)
    def rfid_events(self, **kwargs):
        """
        List recent RFID events.

        Query params: limit (default 50), tag_uid, reader_id, event_type
        """
        if not self._check_api_key():
            return self._error('Invalid or missing API key.', 401)

        limit = min(int(request.params.get('limit', 50)), 200)
        domain = []

        if request.params.get('tag_uid'):
            normalized = request.env['rfid.tag'].sudo().normalize_uid(request.params['tag_uid'])
            domain.append(('tag_uid', '=', normalized))
        if request.params.get('reader_id'):
            domain.append(('reader_code', '=', request.params['reader_id']))
        if request.params.get('event_type'):
            domain.append(('event_type', '=', request.params['event_type']))

        events = request.env['rfid.event'].sudo().search(domain, limit=limit, order='timestamp desc')
        return self._json_response({
            'success': True,
            'count': len(events),
            'events': [self._event_to_dict(e) for e in events],
        })

    @http.route('/api/rfid/health', type='http', auth='public', methods=['GET'], csrf=False)
    def rfid_health(self, **kwargs):
        """Simple health check — use this to verify Wokwi can reach Odoo."""
        return self._json_response({
            'success': True,
            'module': 'industrial_rfid_tracking',
            'status': 'ok',
            'features': ['geo', 'kafka_outbox', 'graph', 'customers', 'crm'],
        })

    @http.route('/api/rfid/map', type='http', auth='public', methods=['GET'], csrf=False)
    def rfid_map_geojson(self, **kwargs):
        """
        GeoJSON for Leaflet / OpenStreetMap or other map clients.

        Returns station points, tag positions, and movement polylines.
        """
        if not self._check_api_key():
            return self._error('Invalid or missing API key.', 401)

        from odoo.addons.industrial_rfid_tracking.services.graph_export_service import RfidGraphExportService
        geojson = RfidGraphExportService(request.env).get_map_geojson()
        return self._json_response({
            'success': True,
            'format': 'geojson',
            'map_hint': 'Open /industrial_rfid_tracking/static/factory_map.html (Leaflet)',
            'geojson': geojson,
        })

    @http.route('/api/rfid/graph', type='http', auth='public', methods=['GET'], csrf=False)
    def rfid_graph(self, **kwargs):
        """
        Factory topology graph for Neo4j / ArangoDB / visualization tools.

        Returns nodes (stations) and edges (tag movements).
        """
        if not self._check_api_key():
            return self._error('Invalid or missing API key.', 401)

        from odoo.addons.industrial_rfid_tracking.services.graph_export_service import RfidGraphExportService
        graph = RfidGraphExportService(request.env).get_graph_json()
        return self._json_response({'success': True, **graph})

    @http.route('/api/rfid/customers', type='http', auth='public', methods=['GET'], csrf=False)
    def rfid_customers(self, **kwargs):
        """CRM-linked customer locations with distance from factory."""
        if not self._check_api_key():
            return self._error('Invalid or missing API key.', 401)

        from odoo.addons.industrial_rfid_tracking.services.graph_export_service import RfidGraphExportService
        customers = RfidGraphExportService(request.env).get_customers_json()
        return self._json_response({'success': True, 'count': len(customers), 'customers': customers})

    @http.route('/api/rfid/route', type='http', auth='public', methods=['GET'], csrf=False)
    def rfid_route(self, from_lat=None, from_lng=None, to_lat=None, to_lng=None, **kwargs):
        """Proxy OSRM road routing (avoids browser CORS issues)."""
        if not self._check_api_key():
            return self._error('Invalid or missing API key.', 401)
        try:
            lat1, lon1 = float(from_lat), float(from_lng)
            lat2, lon2 = float(to_lat), float(to_lng)
        except (TypeError, ValueError):
            return self._error('from_lat, from_lng, to_lat, to_lng required.', 400)

        from odoo.addons.industrial_rfid_tracking.services.route_utils import osrm_route
        result = osrm_route(lat1, lon1, lat2, lon2)
        if not result:
            return self._error('No road route found.', 404)
        return self._json_response({
            'success': True,
            'distance_m': result['distance_m'],
            'distance_km': round(result['distance_m'] / 1000.0, 2),
            'duration_s': result['duration_s'],
            'duration_min': max(1, round(result['duration_s'] / 60)),
            'geometry': result['geometry'],
        })
