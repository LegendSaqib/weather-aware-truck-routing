from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from api.serializers import HeatmapSerializer, TripSerializer
from api.services.geocoding import search_places
from api.services.planner import build_heatmap, plan_trip


class ThrottledView(APIView):
    throttle_classes = [ScopedRateThrottle]


class PlaceSearchView(ThrottledView):
    """GET /api/places/?q=denver"""

    throttle_scope = "places"

    def get(self, request):
        query = request.query_params.get("q", "").strip()[:120]
        return Response({"places": search_places(query) if len(query) >= 2 else []})


class TripView(ThrottledView):
    """POST /api/trips/ plans three routes and recommends one."""

    throttle_scope = "trips"

    def post(self, request):
        serializer = TripSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(plan_trip(**serializer.validated_data))


class HeatmapView(ThrottledView):
    """POST /api/heatmap/ returns 0-48 h of conditions for the given points."""

    throttle_scope = "trips"

    def post(self, request):
        serializer = HeatmapSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        return Response(build_heatmap(data["points"], data["departure"], data["load_lb"]))


class HealthView(APIView):
    def get(self, request):
        return Response({"status": "ok"})
