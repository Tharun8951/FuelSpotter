import requests
import polyline
import math
from geopy.geocoders import Nominatim
from geopy.exc import GeocoderTimedOut, GeocoderServiceError
from django.conf import settings
from .models import FuelStation
from geopy.distance import geodesic
import numpy as np
from scipy.spatial import cKDTree
from math import radians, cos
import hashlib
import logging
import uuid

logger = logging.getLogger(__name__)

USER_AGENT = "demo_fuel_router_app/0.1"

# In-memory cache for route spatial indices
# Format: { hash: (tree, ref_lat) }
ROUTE_INDEX_CACHE = {}
CACHE_LIMIT = 100

def latlon_to_xy(lat, lon, ref_lat):
    """
    Project lat/lon to planar meters for fast KD-Tree lookup.
    """
    R = 6371000
    x = radians(lon) * R * cos(radians(ref_lat))
    y = radians(lat) * R
    return x, y

def get_route_cache_key(route_points):
    """
    Create a stable hash for route context.
    """
    s = ";".join(f"{lat:.5f},{lon:.5f}" for lat, lon in route_points)
    return hashlib.md5(s.encode()).hexdigest()

def get_coordinates(location_name):
    """
    Nominatim geocoding wrapper.
    returns (lat, lon) or None on failure/timeout.
    """
    
    geolocator = Nominatim(user_agent=USER_AGENT)
    print('geolocator -->', geolocator)
    try:
        # Increased timeout to 10s to handle slow public server response
        location = geolocator.geocode(location_name, timeout=10)
        if location:
            logger.info(f"Geocoded '{location_name}' to ({location.latitude}, {location.longitude})")
            return location.latitude, location.longitude
        logger.warning(f"Geocoding failed for '{location_name}' (no result)")
    except GeocoderServiceError as e:
        logger.error(f"Geocoder Service Error for '{location_name}': {e}")
        # Handles both GeocoderTimedOut and GeocoderUnavailable
        return None
    return None

def get_route(start_coords, end_coords):
    """
    Hit OSRM demo server for the route.
    Returns dict with geometry (polyline), distance (m), duration (s).
    """
    base_url = "http://router.project-osrm.org/route/v1/driving/"
    # Format: {lon},{lat};{lon},{lat}
    coords_str = f"{start_coords[1]},{start_coords[0]};{end_coords[1]},{end_coords[0]}"
    url = f"{base_url}{coords_str}?overview=full&geometries=polyline"
    
    try:
        response = requests.get(url)
        if response.status_code == 200:
            data = response.json()
            if data["code"] == "Ok":
                route = data["routes"][0]
                logger.info(f"Route found: {route['distance']} meters")
                return {
                    "geometry": route["geometry"],
                    "distance": route["distance"], # meters
                    "duration": route["duration"]  # seconds
                }
            else:
                logger.error(f"OSRM returned error code: {data['code']}")
    except Exception as e:
        logger.exception(f"Unexpected OSRM Error: {e}")
    return None

def find_optimal_stops(route_geometry, total_dist_meters):
    """
    Greedy optimization for fuel stops.
    - Range: 500 miles
    - MPG: 10
    - Strategy: Cheapest station reachable within current range.
    """
    MAX_RANGE_MILES = 500
    MAX_RANGE_METERS = MAX_RANGE_MILES * 1609.34
    MPG = 10
    
    # Decode polyline
    route_points = polyline.decode(route_geometry) # List of (lat, lon)
    
    # 1. Filter stations in bounding box (roughly)
    lats = [p[0] for p in route_points]
    lons = [p[1] for p in route_points]
    min_lat, max_lat = min(lats), max(lats)
    min_lon, max_lon = min(lons), max(lons)
    
    pad = 0.5 # ~0.5 deg buffer
    stations = FuelStation.objects.filter(
        latitude__range=(min_lat - pad, max_lat + pad),
        longitude__range=(min_lon - pad, max_lon + pad)
    )
    
    # 2. Map eligible stations to distance from start
    # Heuristic: Station is "on route" if close to a polyline point.
    # Expensive (N*M), so we calculate dist along route for points first.
    
    route_with_dist = []
    current_dist = 0
    route_with_dist.append((route_points[0], 0))
    for i in range(1, len(route_points)):
        p1 = route_points[i-1]
        p2 = route_points[i]
        d = geodesic(p1, p2).meters
        current_dist += d
        route_with_dist.append((p2, current_dist))
        
    eligible_stations = []
    
    # Advanced Optimization: KD-Tree + Caching
    route_key = get_route_cache_key(route_points)
    
    if route_key in ROUTE_INDEX_CACHE:
        logger.debug("Using cached KD-Tree for route")
        tree, ref_lat = ROUTE_INDEX_CACHE[route_key]
    else:
        logger.info("Building new KD-Tree index for route")
        # Build new tree
        if len(ROUTE_INDEX_CACHE) >= CACHE_LIMIT:
            logger.debug("Cache limit reached, evicting oldest entry")
            # Simple eviction
            ROUTE_INDEX_CACHE.pop(next(iter(ROUTE_INDEX_CACHE)))
            
        ref_lat = route_points[0][0]
        route_xy = np.array([latlon_to_xy(lat, lon, ref_lat) for lat, lon in route_points])
        tree = cKDTree(route_xy)
        ROUTE_INDEX_CACHE[route_key] = (tree, ref_lat)

    # Convert query to list for iteration
    station_list = list(stations)
    THRESHOLD_METERS = 5 * 1609.34 # 5 miles
    
    for station in station_list:
        if station.latitude is None or station.longitude is None:
            continue
            
        # Fast nearest-point lookup via KD-Tree
        sx, sy = latlon_to_xy(station.latitude, station.longitude, ref_lat)
        dist, idx = tree.query([sx, sy], k=1)
        
        if dist <= THRESHOLD_METERS:
            eligible_stations.append({
                "station": station,
                "dist_from_start": route_with_dist[idx][1],
                "price": station.retail_price,
                "detour": dist
            })
            
    # Sort by distance from start
    eligible_stations.sort(key=lambda x: x["dist_from_start"])
    logger.info(f"Found {len(eligible_stations)} eligible stations within 5 miles of route")
    
    # 3. Greedy Optimization
    stops = []
    current_dist_traveled = 0 # Distance from start covered
    fuel_cost = 0.0
    
    # Loop until we reach total_dist_meters
    while current_dist_traveled + MAX_RANGE_METERS < total_dist_meters:
        # Search window: [current_pos, current_pos + max_range]
        cur_reach = current_dist_traveled + MAX_RANGE_METERS
        
        # Possible candidates
        candidates = [s for s in eligible_stations 
                      if s["dist_from_start"] > current_dist_traveled 
                      and s["dist_from_start"] <= cur_reach]
        
        if not candidates:
            break
            
        # Strategy: Pick lowest price
        best_station = min(candidates, key=lambda x: x["price"])
        
        # Cost calc: We refill the fuel used to get there.
        # Dist traveled from LAST stop (or start) to HERE.
        dist_leg_meters = best_station["dist_from_start"] - current_dist_traveled
        dist_leg_miles = dist_leg_meters / 1609.34
        gallons = dist_leg_miles / MPG
        cost = gallons * best_station["price"]
        
        fuel_cost += cost
        stops.append(best_station["station"])
        current_dist_traveled = best_station["dist_from_start"]
        logger.debug(f"Selected fuel stop: {best_station['station'].name} at {round(current_dist_traveled/1609.34, 1)} miles")
        
    # Reached destination.
    # Cost model: We pay to REFILL what we used during the trip.
    # We don't refill at the very end unless they want a full tank on arrival (not req).
    # Formatting output stops
    formatted_stops = []
    for s in stops:
        formatted_stops.append({
            "name": s.name,
            "city": s.city,
            "state": s.state,
            "price": s.retail_price,
            "address": s.address,
            "lat": s.latitude,
            "lon": s.longitude
        })
        
    return {
        "stops": formatted_stops,
        "fuel_cost": round(fuel_cost, 2)
    }
