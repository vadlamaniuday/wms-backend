from rest_framework.exceptions import APIException


class Conflict(APIException):
    """The request is valid but conflicts with current warehouse state."""

    status_code = 409
    default_detail = "The operation conflicts with the current warehouse state."
    default_code = "conflict"
