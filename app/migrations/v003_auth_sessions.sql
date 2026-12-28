-- Migration v003: Authentication & session storage (Week 9 - Member B)
-- Backward compatible: password_hash is nullable so v1/v2 user rows stay valid.
-- Plain-text passwords are never stored, only PBKDF2-SHA256 hashes.
-- Session tokens are stored as SHA-256 digests (so a DB leak does not leak live tokens).

ALTER TABLE users ADD COLUMN password_hash TEXT;

CREATE TABLE IF NOT EXISTS auth_sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    revoked_at TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_auth_sessions_user ON auth_sessions (user_id);

CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs (created_at);
