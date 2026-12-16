"""Automated tests for Exam Hall Seat Finder."""

from __future__ import annotations

import io
from pathlib import Path
import tempfile
import unittest

from allocator import AllocationError, allocate_exam_seats
from app import create_app
from db import get_connection, init_db
from navigator import find_route


class ExamHallSeatFinderTests(unittest.TestCase):
    """End-to-end and unit tests using isolated temporary SQLite databases."""

    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "test.db"
        self.app = create_app(db_path=self.db_path, seed_demo=True)
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def _login_admin(self) -> None:
        resp = self.client.post(
            "/admin/login",
            data={"username": "admin", "password": "admin123"},
            follow_redirects=False,
        )
        self.assertEqual(resp.status_code, 302)

    def test_three_added_subjects_have_hall_and_seat_for_every_student(self) -> None:
        conn = get_connection(self.db_path)
        try:
            for code in ("BCS515B", "BRMK557", "BCS508"):
                row = conn.execute(
                    """
                    SELECT COUNT(a.id) AS allocated, COUNT(DISTINCT a.room_id) AS halls
                    FROM exams e JOIN allocations a ON a.exam_id = e.id
                    WHERE e.subject_code = ?
                    """,
                    (code,),
                ).fetchone()
                self.assertEqual(row["allocated"], 130, code)
                self.assertEqual(row["halls"], 5, code)
        finally:
            conn.close()

        resp = self.client.get("/api/lookup?roll_number=4UB24CS065")
        codes = {item["subject_code"] for item in resp.get_json()["allocations"]}
        self.assertTrue({"BCS515B", "BRMK557", "BCS508"} <= codes)

    def test_added_subjects_reach_existing_database(self) -> None:
        conn = get_connection(self.db_path)
        try:
            conn.execute("DELETE FROM exams WHERE subject_code IN ('BCS515B', 'BRMK557', 'BCS508')")
            conn.commit()
        finally:
            conn.close()
        init_db(self.db_path, seed_demo=True)
        conn = get_connection(self.db_path)
        try:
            total = conn.execute("SELECT COUNT(*) FROM exams").fetchone()[0]
            allocated = conn.execute("SELECT COUNT(*) FROM allocations").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(total, 6)
        self.assertEqual(allocated, 6 * 130)

    def test_all_130_usns_seeded_and_allocated(self) -> None:
        conn = get_connection(self.db_path)
        try:
            count = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
            self.assertEqual(count, 130)
            first_usn = conn.execute(
                "SELECT roll_number FROM students ORDER BY roll_number LIMIT 1"
            ).fetchone()[0]
            last_usn = conn.execute(
                "SELECT roll_number FROM students ORDER BY roll_number DESC LIMIT 1"
            ).fetchone()[0]
            self.assertEqual(first_usn, "4UB24CS001")
            self.assertEqual(last_usn, "4UB24CS130")
        finally:
            conn.close()

    def test_student_lookup_returns_seat_route_and_grid(self) -> None:
        resp = self.client.get("/api/lookup?roll_number=4ub24cs065")
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertEqual(payload["student"]["roll_number"], "4UB24CS065")
        self.assertEqual(payload["student"]["name"], "N M AMULYA RANI")
        self.assertGreaterEqual(len(payload["allocations"]), 1)
        first = payload["allocations"][0]
        self.assertIn(first["room_number"], ("G01", "G02", "F01", "F02", "F03"))
        self.assertIsNotNone(first["seat_label"])
        self.assertTrue(first["route"]["supported"])
        self.assertGreater(first["route"]["distance_m"], 0)
        self.assertGreaterEqual(len(first["route"]["steps"]), 3)

    def test_dijkstra_reroutes_when_corridor_closed(self) -> None:
        open_route = find_route("F03", row_num=2, col_num=1, bench_pos=1, closure="none")
        west_closed = find_route("F03", row_num=2, col_num=1, bench_pos=1, closure="ff_west")
        self.assertTrue(open_route["supported"])
        self.assertTrue(west_closed["supported"])
        west_ids = {n["node_id"] for n in west_closed["path_nodes"]}
        self.assertNotIn("FF_WEST_MID", west_ids)
        self.assertIn("FF_EAST_MID", west_ids)

    def test_student_lookup_unknown_roll_returns_404(self) -> None:
        resp = self.client.get("/api/lookup?roll_number=UNKNOWN999")
        self.assertEqual(resp.status_code, 404)

    def test_concurrent_exams_do_not_double_book_seats(self) -> None:
        conn = get_connection(self.db_path)
        try:
            duplicates = conn.execute(
                """
                SELECT e.exam_date, e.time_slot, a.room_id, a.row_num, a.col_num, a.bench_pos,
                       COUNT(*) AS cnt
                FROM allocations a
                JOIN exams e ON e.id = a.exam_id
                GROUP BY e.exam_date, e.time_slot, a.room_id, a.row_num, a.col_num, a.bench_pos
                HAVING cnt > 1
                """
            ).fetchall()
            self.assertEqual(duplicates, [])
        finally:
            conn.close()

    def test_capacity_error_when_room_too_small(self) -> None:
        small_db = Path(self.tmpdir.name) / "small.db"
        init_db(db_path=small_db, seed_demo=False)
        conn = get_connection(small_db)
        try:
            conn.execute(
                "INSERT INTO rooms (building, floor, room_number, rows, cols, seats_per_bench) VALUES (?, ?, ?, ?, ?, ?)",
                ("Block A", "Ground Floor", "G01", 1, 1, 1),
            )
            cur = conn.execute(
                "INSERT INTO exams (subject_code, subject_name, exam_date, time_slot) VALUES (?, ?, ?, ?)",
                ("BCS501", "Intro CS", "2026-12-25", "10:00 AM"),
            )
            exam_id = cur.lastrowid
            for i in range(1, 3):
                scur = conn.execute(
                    "INSERT INTO students (roll_number, name, department, semester) VALUES (?, ?, ?, ?)",
                    (f"4UB24CS00{i}", f"Student {i}", "CSE", 5),
                )
                conn.execute(
                    "INSERT INTO registrations (exam_id, student_id) VALUES (?, ?)",
                    (exam_id, scur.lastrowid),
                )
            conn.commit()
            with self.assertRaises(AllocationError):
                allocate_exam_seats(conn, exam_id)
        finally:
            conn.close()

    def test_admin_requires_login_and_csv_import_works(self) -> None:
        unauth = self.client.get("/admin", follow_redirects=False)
        self.assertEqual(unauth.status_code, 302)

        self._login_admin()
        csv_body = (
            "roll_number,name,department,semester,subject_code\n"
            "4UB24CS131,SAGAR B R,CSE,5,BCS501\n"
        ).encode("utf-8")
        resp = self.client.post(
            "/admin/students/import",
            data={"csv_file": (io.BytesIO(csv_body), "roster.csv")},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"4UB24CS131", resp.data)

    def test_seo_routes_robots_and_sitemap(self) -> None:
        robots = self.client.get("/robots.txt")
        self.assertEqual(robots.status_code, 200)
        self.assertIn(b"Sitemap:", robots.data)
        self.assertIn(b"Disallow: /admin", robots.data)

        sitemap = self.client.get("/sitemap.xml")
        self.assertEqual(sitemap.status_code, 200)
        self.assertIn(b"<urlset", sitemap.data)

    def test_printable_room_sheet_renders(self) -> None:
        self._login_admin()
        conn = get_connection(self.db_path)
        try:
            row = conn.execute(
                "SELECT exam_id, room_id FROM allocations LIMIT 1"
            ).fetchone()
        finally:
            conn.close()
        resp = self.client.get(f"/admin/room-sheet/{row['exam_id']}/{row['room_id']}")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Attendance Sheet", resp.data)


if __name__ == "__main__":
    unittest.main()