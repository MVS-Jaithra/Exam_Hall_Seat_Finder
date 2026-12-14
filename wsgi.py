"""WSGI entry point for production servers (Gunicorn, PythonAnywhere)."""

from app import app

__all__ = ["app"]
