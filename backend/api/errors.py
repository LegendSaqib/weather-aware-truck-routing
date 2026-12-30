"""Every API error has the shape {"error": {"code", "message", "fields"?}}."""

from rest_framework import status
from rest_framework.exceptions import Throttled, ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler

from api.services.http import ProviderError
from api.services.routing import NoRouteFound
from api.services.weather import ForecastUnavailable


def _error(code: str, message: str, http_status: int, **extra) -> Response:
    return Response({"error": {"code": code, "message": message, **extra}}, status=http_status)


def handle_exception(exc, context):
    if isinstance(exc, ValidationError):
        return _error("invalid", "Check the highlighted fields.", 400, fields=exc.detail)
    if isinstance(exc, NoRouteFound):
        return _error(
            "no_route",
            "No drivable route connects these places.",
            status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    if isinstance(exc, ForecastUnavailable):
        return _error(
            "no_forecast",
            "The forecast does not reach the end of this trip. Choose an earlier departure.",
            status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    if isinstance(exc, ProviderError):
        if exc.status == 429:
            message = f"{exc.provider} is limiting requests. Wait a minute and try again."
            return _error("provider_busy", message, status.HTTP_503_SERVICE_UNAVAILABLE)
        message = f"{exc.provider} {exc.detail}. Try again shortly."
        return _error("provider_failed", message, status.HTTP_502_BAD_GATEWAY)

    response = exception_handler(exc, context)
    if response is not None:
        code = "throttled" if isinstance(exc, Throttled) else "request_failed"
        response.data = {"error": {"code": code, "message": str(exc.detail)}}
    return response
