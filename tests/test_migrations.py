import os,unittest,uuid
import chat_migrations as m
class MigrationUnitTests(unittest.TestCase):
    def test_schema_columns(self):
        required=m.required_columns()
        self.assertIn("archived_at",required["chat_conversations"])
        self.assertIn("content",required["chat_attachments"])
        for path in m.MIGRATIONS:self.assertTrue(list(m.statements(m.ROOT/path)))

@unittest.skipUnless(os.getenv("CHAT_TEST_MARIADB")=="1","CI MariaDB only")
class MigrationIntegrationTests(unittest.TestCase):
    def test_fresh_or_existing_and_repeat(self):
        self.assertEqual(os.getenv("CHAT_DB_NAME"),"fresh_chat_test")
        m.migrate()
        db=m.connect()
        try:
            with db.cursor() as c:
                uid=uuid.uuid4().int % (2**62)
                c.execute("INSERT INTO chat_users(fresh_user_id,email,privacy_ack_at) VALUES(%s,%s,UTC_TIMESTAMP())",(uid,"migrate@example.test"))
                try:
                    self.assertEqual(m.migrate(),[])
                    m.check()
                    c.execute("SELECT COUNT(*) AS n FROM chat_users WHERE fresh_user_id=%s",(uid,))
                    self.assertEqual(c.fetchone()["n"],1)
                    c.execute("SELECT COUNT(*) AS n FROM chat_schema_migrations")
                    self.assertEqual(c.fetchone()["n"],len(m.MIGRATIONS))
                finally:c.execute("DELETE FROM chat_users WHERE fresh_user_id=%s",(uid,))
        finally:db.close()

    def test_checksum_guard(self):
        self.assertEqual(os.getenv("CHAT_DB_NAME"),"fresh_chat_test")
        m.migrate()
        db=m.connect()
        try:
            with db.cursor() as c:
                name=m.MIGRATIONS[0]
                c.execute("SELECT checksum FROM chat_schema_migrations WHERE version=%s",(name,))
                original=c.fetchone()["checksum"]
                c.execute("UPDATE chat_schema_migrations SET checksum=%s WHERE version=%s",("0"*64,name))
                try:
                    with self.assertRaisesRegex(RuntimeError,"Změněná"):m.migrate()
                finally:c.execute("UPDATE chat_schema_migrations SET checksum=%s WHERE version=%s",(original,name))
        finally:db.close()
