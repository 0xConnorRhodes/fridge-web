"""Fridge web: a Flask blueprint package.

A tiny household inventory tracker: what went into the fridge, and
when. The shared web-tools host mounts it by calling
fridge_web.register(host_app, url_prefix), or by registering
fridge_web.bp itself with that url_prefix.
"""

from .blueprint import VERSION, bp, register

__all__ = ["VERSION", "bp", "register"]
