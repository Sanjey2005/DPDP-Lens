"""Initial schema: users, invite codes, scans, pages, evidence, verdicts, jobs, audit log.

Plain SQL on purpose: it is what an examiner reads, and every constraint is visible.
Enumerations are CHECK constraints; a new value is a new migration.

Revision ID: 0001
Revises:
Create Date: 2026-11-29
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TABLES = """
CREATE TABLE users (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email            text NOT NULL CHECK (email = btrim(email) AND email LIKE '%_@_%'),
    password_hash    text NOT NULL CHECK (password_hash <> ''),
    daily_scan_limit integer NOT NULL DEFAULT 10 CHECK (daily_scan_limit >= 0),
    disabled         boolean NOT NULL DEFAULT false,
    created_at       timestamptz NOT NULL DEFAULT now()
);
-- Case-insensitive: Ana@x.in and ana@x.in are one account.
CREATE UNIQUE INDEX users_email_key ON users (lower(email));

CREATE TABLE invite_codes (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code_hash  text NOT NULL UNIQUE,
    created_by bigint REFERENCES users (id) ON DELETE SET NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    -- Single use, valid 14 days (owner's answer, docs/checkpoints.md).
    expires_at timestamptz NOT NULL DEFAULT now() + interval '14 days',
    used_by    bigint REFERENCES users (id) ON DELETE SET NULL,
    used_at    timestamptz,
    CHECK (expires_at > created_at),
    -- used_by may later become NULL when that user is deleted; used_at stays.
    CHECK (used_by IS NULL OR used_at IS NOT NULL)
);

-- Random ids: a scan id in a URL gives no hint of other scans (owner checks still apply).
CREATE TABLE scans (
    id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id               bigint NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    -- Aggregates are built from 'study' scans only, never from 'private' ones.
    kind                  text NOT NULL DEFAULT 'private' CHECK (kind IN ('study', 'private')),
    target_url            text NOT NULL CHECK (target_url ~ '^https?://'),
    status                text NOT NULL DEFAULT 'queued'
                          CHECK (status IN ('queued', 'running', 'done', 'failed', 'cancelled')),
    ruleset_version       text,
    pipeline_version      text,
    score                 double precision CHECK (score BETWEEN 0 AND 1),
    coverage_determined   integer CHECK (coverage_determined >= 0),
    coverage_total        integer CHECK (coverage_total >= 0),
    report                jsonb,
    failure_reason        text,
    created_at            timestamptz NOT NULL DEFAULT now(),
    started_at            timestamptz,
    finished_at           timestamptz,
    CHECK (coverage_determined <= coverage_total),
    CHECK (status <> 'failed' OR failure_reason IS NOT NULL)
);
-- "My scans", newest first, and the daily limit count.
CREATE INDEX scans_user_created ON scans (user_id, created_at DESC);
CREATE INDEX scans_study_done ON scans (finished_at) WHERE kind = 'study' AND status = 'done';

CREATE TABLE pages (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    scan_id     uuid NOT NULL REFERENCES scans (id) ON DELETE CASCADE,
    -- At most 8 page loads per site (CLAUDE.md rule 2, collector Limits.max_pages).
    position    integer NOT NULL CHECK (position BETWEEN 1 AND 8),
    url         text NOT NULL,
    kind        text NOT NULL,
    http_status integer CHECK (http_status BETWEEN 100 AND 599),
    UNIQUE (scan_id, position),
    UNIQUE (id, scan_id)  -- target of scan_evidence's same-scan foreign key
);

-- One row per stored file, keyed by the sha256 of its bytes. Never cookie values.
CREATE TABLE evidence (
    sha256     text PRIMARY KEY CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    size_bytes bigint NOT NULL CHECK (size_bytes >= 0),
    media_type text NOT NULL,
    -- Relative to the evidence root: no leading slash, no '..' step.
    path       text NOT NULL UNIQUE
               CHECK (path <> '' AND path !~ '^/' AND path !~ '(^|/)\\.\\.(/|$)'),
    created_at timestamptz NOT NULL DEFAULT now()
);

-- Which files belong to a scan, under the name the facts use (EvidenceRef.file).
CREATE TABLE scan_evidence (
    scan_id uuid NOT NULL REFERENCES scans (id) ON DELETE CASCADE,
    name    text NOT NULL,
    sha256  text NOT NULL REFERENCES evidence (sha256) ON DELETE RESTRICT,
    page_id bigint,
    PRIMARY KEY (scan_id, name),
    -- The page must be this scan's own; losing the page clears only page_id.
    FOREIGN KEY (page_id, scan_id) REFERENCES pages (id, scan_id) ON DELETE SET NULL (page_id)
);
CREATE INDEX scan_evidence_sha256 ON scan_evidence (sha256);

CREATE TABLE verdicts (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    scan_id         uuid NOT NULL REFERENCES scans (id) ON DELETE CASCADE,
    check_id        text NOT NULL,
    rule_version    integer NOT NULL,
    ruleset_version text NOT NULL,
    check_class     text NOT NULL CHECK (check_class IN ('A', 'B')),
    basis           text NOT NULL,
    verdict         text NOT NULL
                    CHECK (verdict IN ('pass', 'fail', 'not applicable', 'cannot determine')),
    scored          boolean NOT NULL,
    weight          double precision NOT NULL CHECK (weight >= 0),
    serious         boolean NOT NULL DEFAULT false,
    reason          text,
    fix             text,
    UNIQUE (scan_id, check_id),
    UNIQUE (id, scan_id)  -- target of verdict_evidence's same-scan foreign key
);
CREATE INDEX verdicts_check ON verdicts (check_id, verdict);

-- A verdict's proof. The composite keys make it impossible to cite another scan's file.
CREATE TABLE verdict_evidence (
    verdict_id bigint NOT NULL,
    scan_id    uuid NOT NULL,
    position   integer NOT NULL CHECK (position >= 0),
    name       text NOT NULL,
    request_id text,
    span_start integer CHECK (span_start >= 0),
    span_end   integer,
    PRIMARY KEY (verdict_id, position),
    FOREIGN KEY (verdict_id, scan_id) REFERENCES verdicts (id, scan_id) ON DELETE CASCADE,
    -- NO ACTION, checked at commit: a file still cited as proof cannot be unlinked on its
    -- own. Deleting the whole scan works: by commit its cascades have removed both rows.
    -- (Checked at once, the cascade from scans to scan_evidence could run first and fail.)
    CONSTRAINT verdict_evidence_proof_fkey FOREIGN KEY (scan_id, name)
        REFERENCES scan_evidence (scan_id, name) DEFERRABLE INITIALLY DEFERRED,
    CHECK ((span_start IS NULL) = (span_end IS NULL)),
    CHECK (span_start <= span_end)
);

-- The work queue (task 2.2 claims rows with FOR UPDATE SKIP LOCKED).
CREATE TABLE jobs (
    id                 bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    scan_id            uuid NOT NULL UNIQUE REFERENCES scans (id) ON DELETE CASCADE,
    status             text NOT NULL DEFAULT 'queued'
                       CHECK (status IN ('queued', 'running', 'done', 'failed', 'cancelled')),
    attempts           integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    max_attempts       integer NOT NULL DEFAULT 3 CHECK (max_attempts >= 1),
    run_after          timestamptz NOT NULL DEFAULT now(),
    locked_by          text,
    locked_at          timestamptz,
    heartbeat_at       timestamptz,
    time_limit_seconds integer NOT NULL DEFAULT 300 CHECK (time_limit_seconds BETWEEN 1 AND 300),
    last_error         text,
    site_host          text NOT NULL CHECK (site_host <> '' AND site_host = lower(site_host)),
    evidence_bytes     bigint NOT NULL DEFAULT 0 CHECK (evidence_bytes >= 0),
    created_at         timestamptz NOT NULL DEFAULT now(),
    finished_at        timestamptz,
    CHECK (attempts <= max_attempts),
    -- A running job always names its worker; any other job holds no lock.
    CHECK ((status = 'running') = (locked_by IS NOT NULL AND locked_at IS NOT NULL)),
    CHECK (status <> 'failed' OR last_error IS NOT NULL)
);
CREATE INDEX jobs_ready ON jobs (run_after, id) WHERE status = 'queued';
-- Unique: two workers can never scan the same site at the same time.
CREATE UNIQUE INDEX jobs_running_host ON jobs (site_host) WHERE status = 'running';
CREATE INDEX jobs_running_heartbeat ON jobs (heartbeat_at) WHERE status = 'running';

-- Aggregates (task 3.4) read only this view: finished study scans, never private ones.
CREATE VIEW study_verdicts AS
    SELECT v.*
    FROM verdicts v JOIN scans s ON s.id = v.scan_id
    WHERE s.kind = 'study' AND s.status = 'done';

-- actor_user_id has no foreign key on purpose: the log outlives the accounts it names,
-- and ON DELETE SET NULL would be an UPDATE, which the log refuses.
CREATE TABLE audit_log (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    at              timestamptz NOT NULL DEFAULT now(),
    actor_user_id   bigint,
    action          text NOT NULL CHECK (action <> ''),
    target          text,
    detail          jsonb NOT NULL DEFAULT '{}'::jsonb,
    request_address inet
);
CREATE INDEX audit_log_at ON audit_log (at);
CREATE INDEX audit_log_actor ON audit_log (actor_user_id, at);

-- Append-only (task 2.4 owns the tests). DROP TABLE still works, for downgrade.
CREATE FUNCTION audit_log_refuse_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit_log is append-only: % refused', TG_OP;
END
$$;
CREATE TRIGGER audit_log_no_update_delete BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION audit_log_refuse_change();
CREATE TRIGGER audit_log_no_truncate BEFORE TRUNCATE ON audit_log
    FOR EACH STATEMENT EXECUTE FUNCTION audit_log_refuse_change();
"""

DROP = [
    "DROP TABLE audit_log",
    "DROP FUNCTION audit_log_refuse_change()",
    "DROP TABLE jobs",
    "DROP VIEW study_verdicts",
    "DROP TABLE verdict_evidence",
    "DROP TABLE verdicts",
    "DROP TABLE scan_evidence",
    "DROP TABLE evidence",
    "DROP TABLE pages",
    "DROP TABLE scans",
    "DROP TABLE invite_codes",
    "DROP TABLE users",
]


def upgrade() -> None:
    # Straight to the driver with no parameters, so neither SQLAlchemy (':') nor
    # psycopg ('%') reads placeholders in the DDL. Same connection, same transaction.
    op.get_bind().connection.dbapi_connection.cursor().execute(TABLES)


def downgrade() -> None:
    for statement in DROP:
        op.execute(statement)
