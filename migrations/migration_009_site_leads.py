"""
AI SWARM ORCHESTRATOR — Migration 009: Site Leads and Refused Sign-ups
Created: December 22, 2026
Last Updated: December 22, 2026
Author: Claude for Jim @ Shiftwork Solutions LLC

PURPOSE:
    Creates the two tables used by routes/site_leads.py. Fully idempotent —
    safe to run on every startup. Changes no existing table.

TABLE: site_leads — one row per accepted newsletter sign-up or guide download
    id                SERIAL PRIMARY KEY
    kind              VARCHAR(30)    'newsletter' or 'guide_download'
    email             VARCHAR(255)
    detail            VARCHAR(100)   the guide's name for a download
    newsletter_opt_in BOOLEAN        did they agree to the newsletter
    source            VARCHAR(100)   e.g. 'homepage-footer-nl', 'guide-download:<guide>'
    page_url          VARCHAR(500)   the page the form was on, when sent
    ip_address        VARCHAR(45)
    user_agent        TEXT
    email_domain      VARCHAR(255)
    page_visit_seen   BOOLEAN        was a page visit logged from this IP beforehand (NULL = not checked)
    notified          BOOLEAN        was the email to Jim sent successfully
    created_at        TIMESTAMP

TABLE: signup_rejections — one row per sign-up the bot screen refused
    id, reason, email, source, ip_address, user_agent, origin, created_at

GOLDEN RULES FOLLOWED:
    - All SQL via db_engine.py; never imports sqlite3 directly
    - Fully idempotent with IF NOT EXISTS

I did no harm and this file is not truncated
"""

from db_engine import get_db_connection, get_db_type


def run_migration():
    """Create site_leads and signup_rejections if they do not exist."""
    print("Migration 009: Site Leads tables...")

    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        if get_db_type() == 'postgresql':
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS site_leads (
                    id                SERIAL PRIMARY KEY,
                    kind              VARCHAR(30) NOT NULL,
                    email             VARCHAR(255) NOT NULL,
                    detail            VARCHAR(100),
                    newsletter_opt_in BOOLEAN DEFAULT FALSE,
                    source            VARCHAR(100),
                    page_url          VARCHAR(500),
                    ip_address        VARCHAR(45),
                    user_agent        TEXT,
                    email_domain      VARCHAR(255),
                    page_visit_seen   BOOLEAN,
                    notified          BOOLEAN DEFAULT FALSE,
                    created_at        TIMESTAMP DEFAULT NOW()
                )
            """)
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_site_leads_created_at ON site_leads (created_at DESC)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_site_leads_email ON site_leads (email)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_site_leads_ip ON site_leads (ip_address, created_at)")
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS signup_rejections (
                    id          SERIAL PRIMARY KEY,
                    reason      VARCHAR(50),
                    email       VARCHAR(255),
                    source      VARCHAR(100),
                    ip_address  VARCHAR(45),
                    user_agent  TEXT,
                    origin      VARCHAR(255),
                    created_at  TIMESTAMP DEFAULT NOW()
                )
            """)
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_signup_rejections_created_at ON signup_rejections (created_at DESC)")
        else:
            # SQLite fallback for local development
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS site_leads (
                    id                INTEGER PRIMARY KEY AUTOINCREMENT,
                    kind              TEXT NOT NULL,
                    email             TEXT NOT NULL,
                    detail            TEXT,
                    newsletter_opt_in INTEGER DEFAULT 0,
                    source            TEXT,
                    page_url          TEXT,
                    ip_address        TEXT,
                    user_agent        TEXT,
                    email_domain      TEXT,
                    page_visit_seen   INTEGER,
                    notified          INTEGER DEFAULT 0,
                    created_at        TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS signup_rejections (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    reason      TEXT,
                    email       TEXT,
                    source      TEXT,
                    ip_address  TEXT,
                    user_agent  TEXT,
                    origin      TEXT,
                    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

        conn.commit()
        print("Migration 009: site_leads and signup_rejections tables ready")

    except Exception as e:
        print(f"Migration 009 error: {e}")
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == '__main__':
    run_migration()

# I did no harm and this file is not truncated
