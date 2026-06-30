# -*- coding: utf-8 -*-
"""Export factory topology as GeoJSON (Leaflet/OSM) and graph JSON (Neo4j-style)."""
import json

from odoo.addons.industrial_rfid_tracking.models.rfid_customer_location import FACTORY_LAT, FACTORY_LNG


class RfidGraphExportService:

    def __init__(self, env):
        self.env = env

    def _line_coordinates(self, edge):
        if edge.route_geometry:
            try:
                coords = json.loads(edge.route_geometry)
                if coords and len(coords) > 1:
                    return coords
            except (json.JSONDecodeError, TypeError):
                pass
        return [
            [edge.from_longitude, edge.from_latitude],
            [edge.to_longitude, edge.to_latitude],
        ]

    def _road_line(self, lat1, lon1, lat2, lon2):
        from odoo.addons.industrial_rfid_tracking.services.route_utils import osrm_route
        from odoo.addons.industrial_rfid_tracking.services.geo_utils import haversine_m
        result = osrm_route(lat1, lon1, lat2, lon2)
        if result:
            return result['geometry'], result['distance_m'], result.get('duration_s', 0)
        return [[lon1, lat1], [lon2, lat2]], haversine_m(lat1, lon1, lat2, lon2), 0

    def get_map_geojson(self, company=None):
        """GeoJSON FeatureCollection for Leaflet or other map clients."""
        Reader = self.env['rfid.reader'].sudo()
        Tag = self.env['rfid.tag'].sudo()
        Edge = self.env['rfid.movement.edge'].sudo()
        Customer = self.env['rfid.customer.location'].sudo()

        domain = [
            ('latitude', '!=', False),
            ('longitude', '!=', False),
            ('active', '=', True),
        ]
        if company:
            domain.append(('company_id', '=', company.id))

        features = []

        for reader in Reader.search(domain):
            features.append({
                'type': 'Feature',
                'geometry': {
                    'type': 'Point',
                    'coordinates': [reader.longitude, reader.latitude],
                },
                'properties': {
                    'kind': 'station',
                    'reader_id': reader.reader_id,
                    'name': reader.station_name,
                    'station_type': reader.station_type,
                    'status': reader.status,
                    'map_url': reader.google_maps_point_url,
                    'icon': 'factory',
                },
            })

        cust_domain = [('active', '=', True)]
        if company:
            cust_domain.append(('company_id', '=', company.id))
        for customer in Customer.search(cust_domain):
            partner = customer.partner_id
            features.append({
                'type': 'Feature',
                'geometry': {
                    'type': 'Point',
                    'coordinates': [customer.longitude, customer.latitude],
                },
                'properties': {
                    'kind': 'customer',
                    'location_code': customer.code,
                    'name': customer.name,
                    'location_type': customer.location_type,
                    'partner_name': partner.name if partner else None,
                    'phone': partner.phone if partner else None,
                    'email': partner.email if partner else None,
                    'address': customer.address or (partner.contact_address if partner else None),
                    'distance_from_factory_km': customer.distance_from_factory_km,
                    'icon': 'customer',
                },
            })

        for tag in Tag.search([('location_id', '!=', False)] + (
            [('company_id', '=', company.id)] if company else []
        )):
            reader = tag.last_reader_id
            if not reader or not reader.has_geo_coordinates:
                continue
            features.append({
                'type': 'Feature',
                'geometry': {
                    'type': 'Point',
                    'coordinates': [reader.longitude, reader.latitude],
                },
                'properties': {
                    'kind': 'tag',
                    'tag_uid': tag.tag_uid,
                    'status': tag.status,
                    'operator': tag.last_operator,
                    'product': tag.product_id.display_name if tag.product_id else None,
                    'customer': tag.partner_id.name if tag.partner_id else None,
                    'icon': 'package',
                },
            })

        edge_domain = []
        if company:
            edge_domain.append(('company_id', '=', company.id))
        for edge in Edge.search(edge_domain, limit=200, order='timestamp desc'):
            if not all([edge.from_longitude, edge.from_latitude, edge.to_longitude, edge.to_latitude]):
                continue
            to_name = (
                edge.to_customer_location_id.name if edge.to_customer_location_id
                else (edge.to_reader_id.station_name if edge.to_reader_id else None)
            )
            from_name = edge.from_reader_id.station_name if edge.from_reader_id else None
            features.append({
                'type': 'Feature',
                'geometry': {
                    'type': 'LineString',
                    'coordinates': self._line_coordinates(edge),
                },
                'properties': {
                    'kind': 'delivery' if edge.to_customer_location_id else 'movement',
                    'tag_uid': edge.tag_uid,
                    'event_type': edge.event_type,
                    'timestamp': edge.timestamp,
                    'from': from_name,
                    'to': to_name,
                    'distance_m': edge.distance_m,
                    'distance_km': edge.distance_km,
                    'duration_min': round((edge.duration_s or 0) / 60),
                    'customer': edge.partner_id.name if edge.partner_id else None,
                    'routed': bool(edge.route_geometry),
                },
            })

        # Road route from factory to each customer (reference lines on map)
        warehouse = Reader.search([('reader_id', '=', 'WH-01')], limit=1)
        origin = warehouse if warehouse and warehouse.has_geo_coordinates else None
        o_lat = origin.latitude if origin else FACTORY_LAT
        o_lng = origin.longitude if origin else FACTORY_LNG
        o_name = origin.station_name if origin else 'Factory'
        for customer in Customer.search(cust_domain):
            coords, dist_m, dur_s = self._road_line(
                o_lat, o_lng, customer.latitude, customer.longitude,
            )
            features.append({
                'type': 'Feature',
                'geometry': {'type': 'LineString', 'coordinates': coords},
                'properties': {
                    'kind': 'customer_route',
                    'from': o_name,
                    'to': customer.name,
                    'distance_km': round(dist_m / 1000.0, 2),
                    'duration_min': max(1, round(dur_s / 60)),
                    'customer': customer.partner_id.name if customer.partner_id else None,
                    'routed': len(coords) > 2,
                },
            })

        return {'type': 'FeatureCollection', 'features': features}

    def get_graph_json(self, company=None):
        """Nodes + edges for graph databases (Neo4j, ArangoDB, etc.)."""
        Reader = self.env['rfid.reader'].sudo()
        Edge = self.env['rfid.movement.edge'].sudo()
        Customer = self.env['rfid.customer.location'].sudo()

        domain = [
            ('latitude', '!=', False),
            ('longitude', '!=', False),
            ('active', '=', True),
        ]
        if company:
            domain.append(('company_id', '=', company.id))

        nodes = [{
            'id': r.reader_id,
            'label': r.station_name,
            'type': 'Station',
            'station_type': r.station_type,
            'lat': r.latitude,
            'lng': r.longitude,
            'status': r.status,
        } for r in Reader.search(domain)]

        cust_domain = [('active', '=', True)]
        if company:
            cust_domain.append(('company_id', '=', company.id))
        for customer in Customer.search(cust_domain):
            nodes.append({
                'id': customer.code,
                'label': customer.name,
                'type': 'Customer',
                'location_type': customer.location_type,
                'lat': customer.latitude,
                'lng': customer.longitude,
                'partner': customer.partner_id.name if customer.partner_id else None,
                'distance_from_factory_km': customer.distance_from_factory_km,
            })

        edge_domain = []
        if company:
            edge_domain.append(('company_id', '=', company.id))
        edges = []
        for e in Edge.search(edge_domain, limit=500, order='timestamp desc'):
            source = e.from_reader_id.reader_id if e.from_reader_id else None
            if e.to_customer_location_id:
                target = e.to_customer_location_id.code
            elif e.to_reader_id:
                target = e.to_reader_id.reader_id
            else:
                target = None
            edges.append({
                'id': f'edge-{e.id}',
                'source': source,
                'target': target,
                'tag_uid': e.tag_uid,
                'event_type': e.event_type,
                'timestamp': e.timestamp,
                'weight': e.distance_m or 1,
                'distance_m': e.distance_m,
                'distance_km': e.distance_km,
                'customer': e.partner_id.name if e.partner_id else None,
            })

        return {
            'schema': 'rfid.factory.graph.v1',
            'nodes': nodes,
            'edges': edges,
        }

    def get_customers_json(self, company=None):
        """Customer locations with CRM fields and factory distance."""
        Customer = self.env['rfid.customer.location'].sudo()
        domain = [('active', '=', True)]
        if company:
            domain.append(('company_id', '=', company.id))
        return [{
            'code': c.code,
            'name': c.name,
            'location_type': c.location_type,
            'latitude': c.latitude,
            'longitude': c.longitude,
            'address': c.address,
            'distance_from_factory_m': c.distance_from_factory_m,
            'distance_from_factory_km': c.distance_from_factory_km,
            'partner': {
                'id': c.partner_id.id,
                'name': c.partner_id.name,
                'phone': c.partner_id.phone,
                'email': c.partner_id.email,
                'city': c.partner_id.city,
                'country': c.partner_id.country_id.name if c.partner_id.country_id else None,
            } if c.partner_id else None,
        } for c in Customer.search(domain)]
