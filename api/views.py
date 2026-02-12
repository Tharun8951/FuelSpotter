from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from .serializers import RouteRequestSerializer
from .utils import get_coordinates, get_route, find_optimal_stops
import logging

logger = logging.getLogger(__name__)

mocks = {
    "Austin, TX": (30.2672, -97.7431),
    "New York, NY": (40.7128, -74.0060),
    "Chicago, IL": (41.8781, -87.6298),
    "San Francisco, CA": (37.7749, -122.4194)
}

class RouteView(APIView):
    def post(self, request):
        serializer = RouteRequestSerializer(data=request.data)
        print('after serializer -->', serializer)
        if serializer.is_valid():
            start = serializer.validated_data['start']
            finish = serializer.validated_data['finish']
            logger.info(f"Route request received: '{start}' to '{finish}'")
            
            # 1. Geocode
            start_coords = mocks.get(start) or get_coordinates(start)
            end_coords = mocks.get(finish) or get_coordinates(finish)
            
            if not start_coords:
                return Response({"error": f"Could not geocode start location: {start}"}, status=status.HTTP_400_BAD_REQUEST)
            if not end_coords:
                return Response({"error": f"Could not geocode finish location: {finish}"}, status=status.HTTP_400_BAD_REQUEST)
                
            # 2. Get Route
            route_data = get_route(start_coords, end_coords)
            if not route_data:
                return Response({"error": "Could not find route."}, status=status.HTTP_400_BAD_REQUEST)
                
            # 3. Optimize Stops
            stops_data = find_optimal_stops(route_data['geometry'], route_data['distance'])
            
            return Response({
                "route_geometry": route_data['geometry'],
                "stops": stops_data['stops'],
                "total_fuel_cost": stops_data['fuel_cost'],
                "total_distance_miles": round(route_data['distance'] / 1609.34, 2)
            })
            logger.info(f"Route calculation successful. Total cost: ${stops_data['fuel_cost']}")
            
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
