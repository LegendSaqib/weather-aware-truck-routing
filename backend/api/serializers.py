from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from api.domain.corridor import MAX_NODES

INTERVAL_CHOICES = (10, 25, 50)
MAX_LOAD_LB = 100_000
# Leaves five days of forecast for the drive and the 48-hour heatmap.
MAX_DAYS_AHEAD = 10


class PointSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)

    def to_internal_value(self, data):
        point = super().to_internal_value(data)
        return point["lat"], point["lon"]


class DepartureSerializer(serializers.Serializer):
    departure = serializers.DateTimeField()
    load_lb = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LB)

    def validate_departure(self, value):
        now = timezone.now()
        if value < now - timedelta(hours=1):
            raise serializers.ValidationError("Choose a departure time that has not passed.")
        if value > now + timedelta(days=MAX_DAYS_AHEAD):
            raise serializers.ValidationError(
                f"Forecasts only support departures within the next {MAX_DAYS_AHEAD} days."
            )
        return value


class TripSerializer(DepartureSerializer):
    origin = PointSerializer()
    destination = PointSerializer()
    interval_miles = serializers.ChoiceField(choices=INTERVAL_CHOICES, default=25)

    def validate(self, attrs):
        if attrs["origin"] == attrs["destination"]:
            raise serializers.ValidationError(
                {"destination": "Choose a destination different from the origin."}
            )
        return attrs


class HeatmapSerializer(DepartureSerializer):
    points = serializers.ListField(child=PointSerializer(), min_length=1, max_length=MAX_NODES)
