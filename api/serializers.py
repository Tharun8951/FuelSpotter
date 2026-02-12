from rest_framework import serializers

class RouteRequestSerializer(serializers.Serializer):
    start = serializers.CharField(max_length=255)
    finish = serializers.CharField(max_length=255)

class FuelStopSerializer(serializers.Serializer):
    name = serializers.CharField()
    city = serializers.CharField()
    state = serializers.CharField()
    price = serializers.FloatField()
    address = serializers.CharField()
    lat = serializers.FloatField()
    lon = serializers.FloatField()

class RouteResponseSerializer(serializers.Serializer):
    route_geometry = serializers.CharField()
    stops = FuelStopSerializer(many=True)
    total_fuel_cost = serializers.FloatField()
    total_distance_miles = serializers.FloatField()
