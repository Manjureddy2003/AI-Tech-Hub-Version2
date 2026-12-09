"""Back up persistent auth/payment data before migrations and bootstrap an empty admin setup."""
import base64
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4


def backup_database(db_path, volume_path):
    path = Path(db_path).resolve()
    if not path.is_file() or not volume_path:
        return None
    volume = Path(volume_path).resolve()
    if not path.is_relative_to(volume):
        raise RuntimeError('The production account database must remain on its persistent volume.')
    folder = volume / 'backups'
    folder.mkdir(exist_ok=True)
    target_path = folder / f'auth-predeploy-{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{uuid4().hex[:8]}.db'
    with closing(sqlite3.connect(f'{path.as_uri()}?mode=ro', uri=True, timeout=30)) as source:
        with closing(sqlite3.connect(target_path, timeout=30)) as target:
            source.backup(target)
    return str(target_path)


def bootstrap_admin(settings, email, name, password_hash):
    if not email and not password_hash:
        return 'not_requested'
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email or ''):
        raise RuntimeError('Initial admin email is missing or invalid.')
    try:
        scheme, iterations, salt, digest = password_hash.split('$')
        valid_hash = (scheme == 'pbkdf2_sha256' and 120000 <= int(iterations) <= 1000000
                      and len(base64.b64decode(salt, validate=True)) == 16
                      and len(base64.b64decode(digest, validate=True)) == 32)
    except (ValueError, AttributeError):
        valid_hash = False
    if not valid_hash:
        raise RuntimeError('Initial admin password hash is missing or invalid.')
    from backend.app.services.auth_service import AuthService
    auth = AuthService(settings)
    with auth._connect() as db:
        db.execute('BEGIN IMMEDIATE')
        if db.execute("SELECT 1 FROM users WHERE role='admin' LIMIT 1").fetchone():
            return 'existing_admin_preserved'
        if db.execute('SELECT 1 FROM users WHERE email=?', (email.strip().lower(),)).fetchone():
            return 'existing_user_preserved'
        cursor = db.execute("INSERT INTO users(name,email,password_hash,created_at,role) VALUES (?,?,?,?,'admin')",
                            (name.strip() or 'Administrator', email.strip().lower(), password_hash, datetime.now(UTC).isoformat()))
        AuthService._record_activity(db, cursor.lastrowid, 'initial_admin_provisioned', 'SYSTEM', '/deployment/bootstrap-admin')
    return 'initial_admin_created'


def main():
    from backend.app.core.config import get_settings
    settings = get_settings()
    backup = backup_database(settings.auth_db_path, os.getenv('RAILWAY_VOLUME_MOUNT_PATH'))
    admin_status = bootstrap_admin(settings, os.getenv('ADMIN_BOOTSTRAP_EMAIL', ''),
                                   os.getenv('ADMIN_BOOTSTRAP_NAME', 'Administrator'),
                                   os.getenv('ADMIN_BOOTSTRAP_PASSWORD_HASH', ''))
    print(json.dumps({'database_backup': backup, 'admin_setup': admin_status}))


if __name__ == '__main__':
    main()
