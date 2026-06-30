# -*- coding: utf-8 -*-
import json

from odoo import api, fields, models


class RfidMovementEdge(models.Model):
    """Graph edge: tag movement between factory stations or to customer sites."""
    _name = 'rfid.movement.edge'
    _description = 'RFID Movement Graph Edge'
    _order = 'timestamp desc, id desc'
    _rec_name = 'display_name'

    display_name = fields.Char(compute='_compute_display_name', store=True)
    tag_uid = fields.Char(required=True, index=True)
    tag_id = fields.Many2one('rfid.tag', ondelete='set null', index=True)
    event_id = fields.Many2one('rfid.event', string='Trigger Event', ondelete='cascade', index=True)
    from_reader_id = fields.Many2one('rfid.reader', string='From Reader', ondelete='set null')
    to_reader_id = fields.Many2one('rfid.reader', string='To Reader', ondelete='set null', index=True)
    to_customer_location_id = fields.Many2one(
        'rfid.customer.location',
        string='To Customer',
        ondelete='set null',
        index=True,
    )
    partner_id = fields.Many2one(
        related='to_customer_location_id.partner_id',
        string='CRM Customer',
        store=True,
        readonly=True,
    )
    from_latitude = fields.Float(digits=(10, 7))
    from_longitude = fields.Float(digits=(10, 7))
    to_latitude = fields.Float(digits=(10, 7), index=True)
    to_longitude = fields.Float(digits=(10, 7), index=True)
    distance_m = fields.Float(string='Road Distance (m)', digits=(12, 1))
    distance_straight_m = fields.Float(string='Straight Distance (m)', digits=(12, 1))
    distance_km = fields.Float(string='Road Distance (km)', compute='_compute_distance_km', digits=(8, 2))
    route_geometry = fields.Text(
        string='Route Geometry',
        help='GeoJSON LineString coordinates [[lng, lat], ...] from OSRM road routing.',
    )
    duration_s = fields.Float(string='Drive Time (s)', digits=(10, 1))
    crm_lead_id = fields.Many2one('crm.lead', string='CRM Opportunity', ondelete='set null')
    event_type = fields.Char(index=True)
    timestamp = fields.Datetime(required=True, default=fields.Datetime.now, index=True)
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
    )

    @api.depends('distance_m')
    def _compute_distance_km(self):
        for edge in self:
            edge.distance_km = (edge.distance_m or 0.0) / 1000.0

    @api.depends('tag_uid', 'from_reader_id', 'to_reader_id', 'to_customer_location_id', 'timestamp')
    def _compute_display_name(self):
        for edge in self:
            src = edge.from_reader_id.station_name if edge.from_reader_id else '?'
            if edge.to_customer_location_id:
                dst = edge.to_customer_location_id.name
            elif edge.to_reader_id:
                dst = edge.to_reader_id.station_name
            else:
                dst = '?'
            edge.display_name = f'{edge.tag_uid}: {src} → {dst}'

    @api.model
    def _resolve_route(self, lat1, lon1, lat2, lon2):
        """Road route via OSRM: distance, straight-line fallback, geometry JSON."""
        from odoo.addons.industrial_rfid_tracking.services.geo_utils import haversine_m
        from odoo.addons.industrial_rfid_tracking.services.route_utils import osrm_route
        straight = haversine_m(lat1, lon1, lat2, lon2)
        result = osrm_route(lat1, lon1, lat2, lon2)
        if result:
            return (
                result['distance_m'],
                straight,
                json.dumps(result['geometry']),
                result.get('duration_s', 0),
            )
        return straight, straight, None, 0

    @api.model
    def _resolve_distance(self, lat1, lon1, lat2, lon2):
        road, straight, _geom, _dur = self._resolve_route(lat1, lon1, lat2, lon2)
        return road, straight

    @api.model
    def recalculate_road_distances(self):
        """Refresh stored distances and road geometry using OSRM."""
        for edge in self.search([]):
            if not all([edge.from_latitude, edge.from_longitude, edge.to_latitude, edge.to_longitude]):
                continue
            road, straight, geometry, duration = self._resolve_route(
                edge.from_latitude, edge.from_longitude,
                edge.to_latitude, edge.to_longitude,
            )
            edge.write({
                'distance_m': road,
                'distance_straight_m': straight,
                'route_geometry': geometry,
                'duration_s': duration,
            })

    @api.model
    def create_from_event(self, event, tag, reader, prev_reader=None):
        """Create a graph edge when a tag moves between geo-located readers."""
        if not event or not tag or not reader:
            return self.env['rfid.movement.edge']

        if not reader.has_geo_coordinates:
            return self.env['rfid.movement.edge']

        prev_edge = self.search([
            ('tag_uid', '=', tag.tag_uid),
            ('company_id', '=', event.company_id.id),
        ], order='timestamp desc', limit=1)

        if prev_reader is None:
            prev_reader = prev_edge.to_reader_id if prev_edge else False

        if prev_reader and prev_reader.id == reader.id and prev_edge:
            return self.env['rfid.movement.edge']

        from_lat = prev_reader.latitude if prev_reader and prev_reader.has_geo_coordinates else reader.latitude
        from_lng = prev_reader.longitude if prev_reader and prev_reader.has_geo_coordinates else reader.longitude
        distance, straight, geometry, duration = self._resolve_route(
            from_lat, from_lng, reader.latitude, reader.longitude,
        )

        return self.create({
            'tag_uid': tag.tag_uid,
            'tag_id': tag.id,
            'event_id': event.id,
            'from_reader_id': prev_reader.id if prev_reader else False,
            'to_reader_id': reader.id,
            'from_latitude': from_lat,
            'from_longitude': from_lng,
            'to_latitude': reader.latitude,
            'to_longitude': reader.longitude,
            'distance_m': distance,
            'distance_straight_m': straight,
            'route_geometry': geometry,
            'duration_s': duration,
            'event_type': event.event_type,
            'timestamp': event.timestamp,
            'company_id': event.company_id.id,
        })

    @api.model
    def create_delivery_edge(self, tag, from_reader, customer_location, event=None, event_type='delivery'):
        """Factory / warehouse → customer delivery edge with distance."""
        if not tag or not from_reader or not customer_location:
            return self.env['rfid.movement.edge']

        distance, straight, geometry, duration = self._resolve_route(
            from_reader.latitude, from_reader.longitude,
            customer_location.latitude, customer_location.longitude,
        )
        return self.create({
            'tag_uid': tag.tag_uid,
            'tag_id': tag.id,
            'event_id': event.id if event else False,
            'from_reader_id': from_reader.id,
            'to_customer_location_id': customer_location.id,
            'from_latitude': from_reader.latitude,
            'from_longitude': from_reader.longitude,
            'to_latitude': customer_location.latitude,
            'to_longitude': customer_location.longitude,
            'distance_m': distance,
            'distance_straight_m': straight,
            'route_geometry': geometry,
            'duration_s': duration,
            'event_type': event_type,
            'timestamp': event.timestamp if event else fields.Datetime.now(),
            'company_id': tag.company_id.id,
        })
