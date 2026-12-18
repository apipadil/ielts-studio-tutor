"""Versioned SQLite schema; migration runs inside the store's write transaction."""
SCHEMA_VERSION = 4
BASE = '''CREATE TABLE IF NOT EXISTS attempts (
    id TEXT PRIMARY KEY, study_date TEXT NOT NULL, state TEXT NOT NULL
        CHECK(state IN ('draft','reviewed','confirmed','skipped')),
    rev INTEGER NOT NULL DEFAULT 0, answer TEXT NOT NULL DEFAULT '',
    seconds INTEGER, review TEXT, confirmed_at TEXT)'''
PENDING = "CREATE UNIQUE INDEX IF NOT EXISTS one_pending ON attempts ((1)) WHERE state IN ('draft','reviewed')"


def _check_downgrade(conn, current, target):
    # Check the whole path before modifying anything, even when a caller catches ValueError inside its transaction.
    if current >= 4 > target and (conn.execute('SELECT 1 FROM evaluation_gate').fetchone() or
                                  conn.execute("SELECT 1 FROM evaluation_queue WHERE scope='guarded' LIMIT 1").fetchone()):
        raise ValueError('Downgrade would discard a guarded evaluation or spending hold; use the pre-upgrade backup instead.')
    if current >= 3 > target and (conn.execute('SELECT 1 FROM evaluation_queue LIMIT 1').fetchone() or
                                  conn.execute("SELECT 1 FROM attempts WHERE task_id LIKE 'R01-%' OR task_id LIKE 'G01-%' OR (state='skipped' AND answer<>'') LIMIT 1").fetchone() or
                                  conn.execute("SELECT 1 FROM preferences WHERE name='focus' AND value IN ('G-01','R-01')").fetchone()):
        raise ValueError('Downgrade would discard queued work or drill compatibility; use the pre-upgrade backup instead.')
    if current >= 2 > target and (conn.execute('SELECT 1 FROM preferences LIMIT 1').fetchone() or
                                  conn.execute("SELECT 1 FROM attempts WHERE task_id LIKE 'RD-%' OR task_id LIKE 'WT-%' LIMIT 1").fetchone()):
        raise ValueError('Downgrade would discard preferences or lab compatibility; use the pre-upgrade backup instead.')
    if current >= 1 > target and conn.execute("SELECT 1 FROM attempts WHERE task_id <> 'QW1' LIMIT 1").fetchone():
        raise ValueError('Downgrade would discard non-QW1 task identities; use the pre-upgrade backup instead.')


def migrate(conn, target=SCHEMA_VERSION):
    current = conn.execute('PRAGMA user_version').fetchone()[0]
    if current not in range(SCHEMA_VERSION + 1) or target not in range(SCHEMA_VERSION + 1):
        raise ValueError('Unsupported IELTS Studio database version; use a compatible release.')
    if current == target:
        return
    if target < current:
        _check_downgrade(conn, current, target)
    if current == 0 and target >= 1:
        conn.execute(BASE)
        conn.execute(PENDING)
        # v0 was QW1-only. Do not rewrite or infer provenance for earlier reviews.
        conn.execute("ALTER TABLE attempts ADD COLUMN task_id TEXT NOT NULL DEFAULT 'QW1'")
        conn.execute('PRAGMA user_version=1')
        current = 1
    if current == 1 and target >= 2:
        conn.execute('CREATE TABLE preferences (name TEXT PRIMARY KEY, value TEXT NOT NULL)')
        conn.execute('PRAGMA user_version=2')
        current = 2
    if current == 2 and target >= 3:
        conn.execute('''CREATE TABLE evaluation_queue (
            attempt_id TEXT PRIMARY KEY REFERENCES attempts(id), independence TEXT NOT NULL,
            reason TEXT NOT NULL DEFAULT 'queued')''')
        conn.execute('PRAGMA user_version=3')
        current = 3
    if current == 3 and target == 4:
        conn.execute("ALTER TABLE evaluation_queue ADD COLUMN scope TEXT NOT NULL DEFAULT 'local' CHECK(scope IN ('local','guarded'))")
        conn.execute("CREATE TABLE evaluation_gate (id INTEGER PRIMARY KEY CHECK(id=1), reason TEXT NOT NULL CHECK(reason IN ('quota','rate_limit','billing')))")
        conn.execute('CREATE TABLE draft_receipts (attempt_id TEXT PRIMARY KEY REFERENCES attempts(id), tag TEXT NOT NULL)')
        conn.execute('PRAGMA user_version=4')
        return
    if current == 4 and target < 4:
        conn.execute('DROP TABLE evaluation_gate')
        conn.execute('DROP TABLE draft_receipts')
        conn.execute('ALTER TABLE evaluation_queue DROP COLUMN scope')
        conn.execute('PRAGMA user_version=3')
        current = 3
    if current == 3 and target < 3:
        conn.execute('DROP TABLE evaluation_queue')
        conn.execute('PRAGMA user_version=2')
        current = 2
    if current == 2 and target < 2:
        conn.execute('DROP TABLE preferences')
        conn.execute('PRAGMA user_version=1')
        current = 1
    if current == 1 and target == 0:
        conn.execute('ALTER TABLE attempts DROP COLUMN task_id')  # sqlite >= 3.35
        conn.execute('PRAGMA user_version=0')
