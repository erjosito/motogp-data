import sqlite3
import unittest

from classic_coverage_evidence import coverage_source_sql


class CoverageEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE events(event_id TEXT PRIMARY KEY,season_year INT,short_name TEXT,
                circuit_name TEXT,circuit_place TEXT,country_name TEXT);
            INSERT INTO events VALUES
                ('one',2026,'ONE','Shared','Place1','Country'),
                ('two',2026,'TWO','Shared','Place2','Country'),
                ('old',1980,'OLD','Old','Place3',NULL),
                ('unused',2026,'NONE','Unused','Place4','Excluded');
            CREATE TABLE stored_sessions(session_id TEXT PRIMARY KEY,event_id TEXT,category TEXT,
                session_type TEXT,session_label TEXT,status TEXT);
            INSERT INTO stored_sessions VALUES
                ('race','one','MotoGP','RAC','Race','FINISHED'),
                ('sprint','one','MotoGP','SPR','Sprint','CANCELLED'),
                ('q','two','MotoGP','Q','Q2','FINISHED'),
                ('old','old','500cc','RAC','Race','FINISHED'),
                ('other','unused','Moto2','RAC','Race','FINISHED');
            CREATE VIEW sessions AS SELECT * FROM stored_sessions WHERE category IN ('MotoGP','500cc');
            CREATE TABLE riders(rider_id TEXT PRIMARY KEY,full_name TEXT COLLATE NOCASE);
            INSERT INTO riders VALUES ('a','Shared Name'),('b','SHARED NAME'),('c','Other');
            CREATE TABLE teams(team_id TEXT,season_year INT,team_name TEXT,constructor TEXT,
                PRIMARY KEY(team_id,season_year));
            INSERT INTO teams VALUES ('team',2026,'Factory','Ducati'),('team',1980,'Old Factory','Old Bike');
            CREATE TABLE classifications(session_id TEXT,rider_id TEXT,position INT,points REAL,
                status TEXT,source_kind TEXT,constructor_name TEXT,team_id TEXT,
                PRIMARY KEY(session_id,rider_id));
            INSERT INTO classifications VALUES
                ('race','a',1,25,'INSTND','api',NULL,'team'),
                ('race','b',2,-1,'OUTSTND','api','Honda','team'),
                ('sprint','a',1,NULL,'NOTSTARTED','api',NULL,'team'),
                ('old','a',1,NULL,'INSTND','archive',NULL,'team'),
                ('q','orphan',1,0,'INSTND','api',NULL,NULL);
            CREATE TABLE laps(session_id TEXT,rider_id TEXT,lap_number INT,lap_time TEXT,
                t1 TEXT,t2 TEXT,t3 TEXT,t4 TEXT,is_pit INT,
                PRIMARY KEY(session_id,rider_id,lap_number));
            INSERT INTO laps VALUES
                ('race','a',1,'invalid','1',NULL,NULL,NULL,1),
                ('sprint','lap-only',1,NULL,NULL,NULL,NULL,NULL,1);
        """)

    def rows(self, metric, **filters):
        sql, params, _ = coverage_source_sql(metric, **filters)
        sql = sql.replace("OFFSET ? ROWS FETCH NEXT 50 ROWS ONLY", "LIMIT 50 OFFSET ?")
        return self.db.execute(sql, params).fetchall()

    def test_original_card_keys_union_and_t1_population_are_not_cleaned_or_final_filtered(self):
        expected = dict(events=3, sessions=4, classifications=5, laps=2, participants=4,
                        teams=2, seasons=2, circuits=2, countries=1, sectors_t1=1, without_t1=1)
        for metric, count in expected.items():
            with self.subTest(metric=metric):
                self.assertEqual(self.rows(metric)[0][0], count)
                self.assertEqual(len(self.rows(metric, offset=0)), count)
        raw = self.rows("sectors_t1", offset=0)[0]
        self.assertIn("invalid", raw)
        self.assertEqual(self.rows("country_events", filter_label=True, label=None)[0][0], 1)
        self.assertEqual(self.rows("participants", years=(2026,))[0][0], 4)

    def test_sql_label_winners_session_types_years_and_distinct_names_keep_original_counts(self):
        self.assertEqual(self.rows("rider_wins", filter_label=True, label="shared name")[0][0], 2)
        self.assertEqual(self.rows("constructor_wins", filter_label=True, label="Ducati")[0][0], 1)
        self.assertEqual(self.rows("constructor_wins")[0][0], 2)
        self.assertEqual(self.rows("sessions", filter_label=True, label="SPR")[0][0], 1)
        self.assertEqual(self.rows("races", years=(2026,))[0][0], 1)
        self.assertEqual(self.rows("events", years=(2026,))[0][0], 2)
        self.assertEqual(self.rows("country_events", years=(1980,), filter_label=True, label=None)[0][0], 1)

    def test_sql_pages_are_bounded_and_have_stable_physical_order(self):
        self.db.executemany("INSERT INTO laps VALUES ('race','a',?,NULL,NULL,NULL,NULL,NULL,0)",
                            [(number,) for number in range(2, 54)])
        self.assertEqual(self.rows("laps")[0][0], 54)
        page_one = self.rows("laps", offset=0)
        page_two = self.rows("laps", offset=50)
        self.assertEqual((len(page_one), len(page_two)), (50, 4))
        self.assertEqual([row[2] for row in page_two[:3]], [51, 52, 53])
        self.assertEqual(page_two[-1][:3], ("sprint", "lap-only", 1))
        self.assertTrue(all(row[-1] == 54 for row in [*page_one, *page_two]))
        for offset in (-1, 1, True):
            with self.assertRaises(ValueError):
                coverage_source_sql("laps", offset=offset)
        with self.assertRaises(ValueError):
            coverage_source_sql("circuits", filter_label=True, label="Shared")


if __name__ == "__main__":
    unittest.main()
