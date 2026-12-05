# Database Schema

Phase 1 persists `devices` in SQLite using SQLAlchemy and an initial Alembic migration. Unique constraints protect device ID, IP address, and MAC address; VLAN and device ID are indexed. UTC-aware timestamps are used for creation time.

The broader planned schema (users/roles, camera profiles, interfaces, segments, services, vulnerabilities, labs/sessions/submissions, events, audit logs, and recordings) is not yet implemented. There is currently no authentication or password storage.
