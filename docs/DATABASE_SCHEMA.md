# Database Schema

Phase 1 persists `devices` in SQLite using SQLAlchemy and an initial Alembic migration, executed at application startup. The migration validates and adopts the unversioned Phase 1 table if it already exists, preserving records and adding missing indexes. Unique constraints protect device ID, IP address, and MAC address; VLAN and device ID are indexed. UTC-aware timestamps are used for creation time. Canonical camera/stream/PTZ configuration is in `config/cameras.json`; per-camera credentials derive from `.env` and are not persisted. Backend tests use an isolated temporary database and include legacy-schema adoption and data-preserving downgrade refusal tests.

The broader planned schema (users/roles, camera profiles, interfaces, segments, services, vulnerabilities, labs/sessions/submissions, events, audit logs, and recordings) is not yet implemented. There is currently no authentication or password storage.
