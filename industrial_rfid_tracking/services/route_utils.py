# -*- coding: utf-8 -*-
"""Road routing via OSRM (OpenStreetMap street network)."""
import json
import logging
import urllib.error
import urllib.request

_logger = logging.getLogger(__name__)

OSRM_BASE = 'https://router.project-osrm.org/route/v1/driving'


def osrm_route(lat1, lon1, lat2, lon2, timeout=10):
    """
    Driving route between two WGS84 points.

    Returns dict with distance_m, duration_s, geometry (GeoJSON LineString coords [lng,lat])
    or None if routing fails (falls back to haversine in callers).
    """
    if not all([lat1, lon1, lat2, lon2]):
        return None
    url = (
        f'{OSRM_BASE}/{lon1},{lat1};{lon2},{lat2}'
        f'?overview=full&geometries=geojson&steps=false'
    )
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'UNIDO-RFID-Tracking/1.0'})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode())
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        _logger.warning('OSRM routing failed: %s', exc)
        return None

    if data.get('code') != 'Ok' or not data.get('routes'):
        _logger.warning('OSRM returned no route: %s', data.get('code'))
        return None

    route = data['routes'][0]
    return {
        'distance_m': route['distance'],
        'duration_s': route['duration'],
        'geometry': route['geometry']['coordinates'],
    }


def road_distance_m(lat1, lon1, lat2, lon2):
    """Road distance in metres, or None if OSRM unavailable."""
    result = osrm_route(lat1, lon1, lat2, lon2)
    return result['distance_m'] if result else None
