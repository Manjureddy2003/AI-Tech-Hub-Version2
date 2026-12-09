import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

from backend.app.services.auth_service import AuthService, _hash_password, _verify_password
from backend.scripts.prepare_production import backup_database, bootstrap_admin


class ProductionPrepareTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.volume = Path(folder.name)
        self.settings = SimpleNamespace(auth_db_path=self.volume/'auth.db', jwt_secret_key='deployment-tests-only-secret-with-at-least-32-characters', jwt_expiry_minutes=60)
        self.auth = AuthService(self.settings)
        self.auth.signup('Existing customer', 'customer@example.com', 'customer-password')
        self.password_hash = _hash_password('owner-admin-password')

    def test_database_snapshot_preserves_original_rows_and_precedes_new_admin(self):
        backup = backup_database(self.settings.auth_db_path, self.volume)
        bootstrap_admin(self.settings, 'admin@example.com', 'Owner', self.password_hash)
        with closing(sqlite3.connect(backup)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM users').fetchone()[0], 1)
            self.assertEqual(db.execute('SELECT email FROM users').fetchone()[0], 'customer@example.com')

    def test_new_admin_uses_existing_owner_hash_and_bootstrap_is_idempotent(self):
        self.assertEqual(bootstrap_admin(self.settings, 'admin@example.com', 'Owner', self.password_hash), 'initial_admin_created')
        self.assertEqual(bootstrap_admin(self.settings, 'admin@example.com', 'Owner', _hash_password('changed-password')), 'existing_admin_preserved')
        with self.auth._connect() as db:
            row = db.execute("SELECT * FROM users WHERE role='admin'").fetchone()
            self.assertTrue(_verify_password('owner-admin-password', row['password_hash']))
            self.assertEqual(db.execute('SELECT COUNT(*) FROM users').fetchone()[0], 2)

    def test_existing_customer_is_never_promoted_or_overwritten(self):
        self.assertEqual(bootstrap_admin(self.settings, 'customer@example.com', 'Owner', self.password_hash), 'existing_user_preserved')
        with self.auth._connect() as db:
            row = db.execute('SELECT * FROM users').fetchone()
            self.assertEqual(row['role'], 'user')
            self.assertTrue(_verify_password('customer-password', row['password_hash']))

    def test_invalid_hash_is_rejected_and_non_volume_database_is_blocked(self):
        with self.assertRaises(RuntimeError):
            bootstrap_admin(self.settings, 'admin@example.com', 'Owner', 'invalid')
        with self.assertRaises(RuntimeError):
            backup_database(self.settings.auth_db_path, self.volume/'other-volume')


if __name__ == '__main__':
    unittest.main()
