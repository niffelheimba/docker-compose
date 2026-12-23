"""Database lifetime regression tests; use only temporary synthetic data."""
import gc
import importlib.util
import json
import pathlib
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('observer', pathlib.Path(__file__).with_name('observer.py'))
observer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(observer)


class DatabaseLifetimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        observer.SOURCE = str(pathlib.Path(self.temp.name, 'source.db'))
        observer.HISTORY = str(pathlib.Path(self.temp.name, 'history.db'))
        self.connections = []
        original_connect = sqlite3.connect
        connections = self.connections

        class Connection(sqlite3.Connection):
            closed = False

            def close(self):
                super().close()
                self.closed = True

        def connect(*args, **kwargs):
            connection = original_connect(*args, **kwargs, factory=Connection)
            connections.append(connection)
            return connection

        self.patcher = patch.object(observer.sqlite3, 'connect', side_effect=connect)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.addCleanup(self.temp.cleanup)
        observer.initialize()

    def assertClosed(self):
        self.assertTrue(self.connections)
        self.assertTrue(all(c.closed for c in self.connections))

    def test_history_commits_and_closes_without_garbage_collection(self):
        self.assertClosed()  # initialize must release its database too.
        with observer.history_db() as c:
            c.execute('INSERT INTO samples VALUES (?,?)', (1, '{}'))
        with self.assertRaises(sqlite3.ProgrammingError):
            c.execute('SELECT 1')
        with observer.history_db() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM samples').fetchone()[0], 1)
        self.assertClosed()

    def test_history_rolls_back_and_closes_on_exception(self):
        with self.assertRaisesRegex(RuntimeError, 'test rollback'):
            with observer.history_db() as c:
                c.execute('INSERT INTO samples VALUES (?,?)', (1, '{}'))
                raise RuntimeError('test rollback')
        with observer.history_db() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM samples').fetchone()[0], 0)
        self.assertClosed()

    def test_source_is_read_only_and_closes_on_error(self):
        with observer.history_db() as c:
            c.execute('CREATE TABLE sentinel (value INTEGER)')
        observer.SOURCE = observer.HISTORY
        with self.assertRaises(sqlite3.OperationalError):
            with observer.source_db() as c:
                c.execute('INSERT INTO sentinel VALUES (1)')
        self.assertClosed()

    def test_collector_and_dashboard_queries_do_not_retain_open_connections(self):
        with observer.history_db() as c:
            c.executescript('''CREATE TABLE source_alerts (id INTEGER,uuid TEXT,created_at TEXT,
              started_at TEXT,scenario TEXT,kind TEXT,remediation INTEGER,simulated INTEGER,
              source_ip TEXT,source_value TEXT,source_country TEXT,source_as_number TEXT,
              source_as_name TEXT,source_latitude REAL,source_longitude REAL,events_count INTEGER);
              CREATE TABLE events (id INTEGER,alert_events INTEGER,serialized TEXT);
              CREATE TABLE decisions (id INTEGER,created_at TEXT,"until" TEXT,scenario TEXT,
              type TEXT,scope TEXT,value TEXT,origin TEXT,simulated INTEGER);
              CREATE TABLE bouncers (name TEXT,revoked INTEGER,type TEXT,version TEXT,last_pull TEXT);''')
        # Separate source DB avoids mixing source alerts and observer history schemas.
        with observer.history_db() as c:
            schema = '\n'.join(c.iterdump())
        source = sqlite3.connect(observer.SOURCE)
        try:
            source.executescript(schema)
            source.execute('DROP TABLE alerts')
            source.execute('ALTER TABLE source_alerts RENAME TO alerts')
            stamp = observer.iso(time.time())
            future = observer.iso(time.time() + 86400)
            source.execute('INSERT INTO alerts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (1, 'test-alert', stamp, stamp, 'synthetic', 'crowdsec', 1, 0,
                 '198.51.100.1', '', 'US', '123', 'Test', 30., 40., 1))
            source.execute('INSERT INTO events VALUES (?,?,?)', (1, 1, '[]'))
            source.executemany('INSERT INTO decisions VALUES (?,?,?,?,?,?,?,?,?)',
                [(i, stamp, future, 'community', 'ban', 'Ip', '198.51.100.1', 'CAPI', 0)
                 for i in range(16908)])
            source.commit()
        finally:
            source.close()

        class Metrics:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, *args): return b'cs_appsec_reqs_total 123\n'

        was_enabled = gc.isenabled()
        gc.disable()
        try:
            with patch.object(observer.urllib.request, 'urlopen', return_value=Metrics()):
                for _ in range(50):
                    observer.collect()
                    self.assertTrue(observer.CACHE['db_ok'])
                    self.assertTrue(observer.CACHE['metrics_ok'])
                    self.assertEqual(observer.query('/decision-summary', {})[0]['active_decisions'], 16908)
                    self.assertEqual(observer.query('/summary', {})[0]['alerts'], 1)
                    self.assertEqual(len(observer.query('/alerts', {})), 1)
                    observer.query('/samples', {})
                    observer.query('/metric-summary', {})
                    self.assertClosed()
        finally:
            if was_enabled:
                gc.enable()


if __name__ == '__main__':
    unittest.main()
