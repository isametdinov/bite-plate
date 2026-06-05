"""Persistence layer for BitePlate.

Keeps the SQLite details (SQL, schema, row mapping) in one place so the
domain model stays free of database concerns. The rest of the app talks to
:class:`~biteplate.persistence.repository.Repository`, never to SQL directly.
"""
