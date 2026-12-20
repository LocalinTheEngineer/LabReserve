-- Migration v002: Backward-compatible schema evolution (Week 12)
-- Adds optional reservation purpose and check-in timestamp without breaking v1 rows.

ALTER TABLE reservations ADD COLUMN purpose TEXT NOT NULL DEFAULT 'Genel Calisma';
ALTER TABLE reservations ADD COLUMN checked_in_at TEXT;
