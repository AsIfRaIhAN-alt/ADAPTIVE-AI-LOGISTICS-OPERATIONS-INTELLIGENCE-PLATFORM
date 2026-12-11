"""API error handling: turns a missing database setup into a clear message."""
from django.db import OperationalError, ProgrammingError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    if isinstance(exc, (OperationalError, ProgrammingError)) and "no such table" in str(exc).lower():
        return Response(
            {"detail": "The database is not set up yet. Close the server windows and double-click start.bat "
                       "in the ACE-ProcureIQ folder; it prepares the database automatically."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return exception_handler(exc, context)
