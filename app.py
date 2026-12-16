"""Flask web application for the Exam Hall Seat Finder system."""

from __future__ import annotations

import csv
from functools import wraps
import io
import os
from pathlib import Path
import sqlite3
from typing import Any, Callable

from flask import (
    Flask,
    Response,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from allocator import AllocationError, allocate_exam_seats
from db import get_connection, init_db
from navigator import CLOSURE_OPTIONS, START_POINTS, find_route


def create_app(db_path: Path | None = None, seed_demo: bool = True) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__)
    app.secret_key = os.environ.get("SECRET_KEY", "dev-exam-hall-secret-key")
    app.config["DB_PATH"] = db_path
    app.config["ADMIN_USERNAME"] = os.environ.get("ADMIN_USERNAME", "admin")
    app.config["ADMIN_PASSWORD"] = os.environ.get("ADMIN_PASSWORD", "admin123")

    init_db(db_path=db_path, seed_demo=seed_demo)

    def db() -> sqlite3.Connection:
        if "db" not in g:
            g.db = get_connection(app.config["DB_PATH"])
        return g.db

    @app.teardown_appcontext
    def close_db(_exc: BaseException | None = None) -> None:
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    def login_required(view: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(view)
        def wrapped(*args: Any, **kwargs: Any) -> Any:
            if not session.get("is_admin"):
                flash("Please sign in to access the admin dashboard.", "warning")
                return redirect(url_for("admin_login", next=request.path))
            return view(*args, **kwargs)

        return wrapped

    @app.route("/")
    def index() -> str:
        conn = db()
        exams = conn.execute(
            "SELECT * FROM exams ORDER BY exam_date, (CASE WHEN time_slot LIKE '%PM%' AND time_slot NOT LIKE '12:%' THEN 1 ELSE 0 END), time_slot, subject_code"
        ).fetchall()
        sample_rolls = ["4UB24CS001", "4UB24CS038", "4UB24CS065", "4UB24CS130"]
        return render_template(
            "index.html",
            exams=exams,
            sample_rolls=sample_rolls,
            start_points=START_POINTS,
            closure_options=CLOSURE_OPTIONS,
        )

    @app.route("/api/lookup")
    def api_lookup() -> tuple[Response, int] | Response:
        roll_number = request.args.get("roll_number", "").strip().upper()
        exam_id_raw = request.args.get("exam_id", "").strip()
        start_node = request.args.get("start_node", "MAIN_ENTRANCE").strip()
        closure = request.args.get("closure", "none").strip()

        if not roll_number:
            return jsonify({"error": "Please enter a Roll Number / USN."}), 400

        conn = db()
        student = conn.execute(
            "SELECT * FROM students WHERE UPPER(roll_number) = ?",
            (roll_number,),
        ).fetchone()
        if student is None:
            return jsonify({"error": f"No student found with Roll Number '{roll_number}'."}), 404

        query = """
            SELECT
                e.id AS exam_id,
                e.subject_code,
                e.subject_name,
                e.exam_date,
                e.time_slot,
                r.id AS room_id,
                r.building,
                r.floor,
                r.room_number,
                r.rows,
                r.cols,
                r.seats_per_bench,
                a.row_num,
                a.col_num,
                a.bench_pos,
                a.seat_label
            FROM registrations reg
            JOIN exams e ON e.id = reg.exam_id
            LEFT JOIN allocations a ON a.exam_id = reg.exam_id AND a.student_id = reg.student_id
            LEFT JOIN rooms r ON r.id = a.room_id
            WHERE reg.student_id = ?
        """
        params: list[Any] = [student["id"]]
        if exam_id_raw:
            try:
                params.append(int(exam_id_raw))
                query += " AND e.id = ?"
            except ValueError:
                return jsonify({"error": "Invalid exam filter."}), 400

        query += " ORDER BY e.exam_date, (CASE WHEN e.time_slot LIKE '%PM%' AND e.time_slot NOT LIKE '12:%' THEN 1 ELSE 0 END), e.time_slot, e.subject_code"
        exam_rows = conn.execute(query, params).fetchall()

        results = []
        for row in exam_rows:
            item = dict(row)
            if item["room_id"] is not None:
                occupants = conn.execute(
                    """
                    SELECT a.row_num, a.col_num, a.bench_pos, a.seat_label,
                           s.roll_number, s.name, s.department
                    FROM allocations a
                    JOIN exams ex ON ex.id = a.exam_id
                    JOIN students s ON s.id = a.student_id
                    WHERE a.room_id = ? AND ex.exam_date = ? AND ex.time_slot = ?
                    ORDER BY a.row_num, a.col_num, a.bench_pos
                    """,
                    (item["room_id"], item["exam_date"], item["time_slot"]),
                ).fetchall()
                item["room_occupants"] = [dict(occ) for occ in occupants]
                item["route"] = find_route(
                    room_number=item["room_number"],
                    row_num=item["row_num"],
                    col_num=item["col_num"],
                    bench_pos=item["bench_pos"],
                    seat_label=item["seat_label"],
                    total_rows=item["rows"],
                    start_node=start_node,
                    closure=closure,
                )
            else:
                item["room_occupants"] = []
                item["route"] = None
            results.append(item)

        return jsonify(
            {
                "student": dict(student),
                "allocations": results,
            }
        )

    @app.route("/admin/login", methods=["GET", "POST"])
    def admin_login() -> Any:
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            if (
                username == app.config["ADMIN_USERNAME"]
                and password == app.config["ADMIN_PASSWORD"]
            ):
                session["is_admin"] = True
                session["admin_user"] = username
                next_url = request.args.get("next") or url_for("admin_dashboard")
                return redirect(next_url)
            flash("Invalid username or password.", "danger")
        return render_template("login.html")

    @app.route("/admin/logout", methods=["POST"])
    def admin_logout() -> Response:
        session.clear()
        flash("Signed out successfully.", "info")
        return redirect(url_for("index"))

    @app.route("/admin")
    @login_required
    def admin_dashboard() -> str:
        conn = db()
        rooms = conn.execute(
            """
            SELECT *, (rows * cols * seats_per_bench) AS capacity
            FROM rooms
            ORDER BY building, room_number
            """
        ).fetchall()

        exams = conn.execute(
            """
            SELECT e.*,
                   COUNT(DISTINCT reg.student_id) AS registered_count,
                   COUNT(DISTINCT a.student_id) AS allocated_count
            FROM exams e
            LEFT JOIN registrations reg ON reg.exam_id = e.id
            LEFT JOIN allocations a ON a.exam_id = e.id
            GROUP BY e.id
            ORDER BY e.exam_date, (CASE WHEN e.time_slot LIKE '%PM%' AND e.time_slot NOT LIKE '12:%' THEN 1 ELSE 0 END), e.time_slot, e.subject_code
            """
        ).fetchall()

        students = conn.execute(
            """
            SELECT s.*,
                   GROUP_CONCAT(e.subject_code, ', ') AS subjects
            FROM students s
            LEFT JOIN registrations reg ON reg.student_id = s.id
            LEFT JOIN exams e ON e.id = reg.exam_id
            GROUP BY s.id
            ORDER BY s.roll_number
            """
        ).fetchall()

        room_assignments = conn.execute(
            """
            SELECT DISTINCT a.exam_id, a.room_id, r.room_number, r.building,
                   COUNT(*) AS seated_count
            FROM allocations a
            JOIN rooms r ON r.id = a.room_id
            GROUP BY a.exam_id, a.room_id
            ORDER BY r.building, r.room_number
            """
        ).fetchall()

        sheets_by_exam: dict[int, list[dict[str, Any]]] = {}
        for row in room_assignments:
            sheets_by_exam.setdefault(row["exam_id"], []).append(dict(row))

        total_capacity = sum(r["capacity"] for r in rooms)
        total_allocations = conn.execute("SELECT COUNT(*) FROM allocations").fetchone()[0]
        stats = {
            "rooms": len(rooms),
            "capacity": total_capacity,
            "exams": len(exams),
            "students": len(students),
            "allocations": total_allocations,
        }

        return render_template(
            "admin.html",
            stats=stats,
            rooms=rooms,
            exams=exams,
            students=students,
            sheets_by_exam=sheets_by_exam,
        )

    @app.route("/admin/rooms", methods=["POST"])
    @login_required
    def add_room() -> Response:
        building = request.form.get("building", "").strip()
        floor = request.form.get("floor", "").strip()
        room_number = request.form.get("room_number", "").strip().upper()
        try:
            rows = int(request.form.get("rows", "0"))
            cols = int(request.form.get("cols", "0"))
            seats_per_bench = int(request.form.get("seats_per_bench", "2"))
        except ValueError:
            flash("Room rows, columns, and seats per bench must be valid numbers.", "danger")
            return redirect(url_for("admin_dashboard"))

        if not building or not floor or not room_number or rows <= 0 or cols <= 0 or seats_per_bench not in (1, 2):
            flash("Please provide valid room details (rows > 0, cols > 0, seats/bench 1 or 2).", "danger")
            return redirect(url_for("admin_dashboard"))

        conn = db()
        try:
            conn.execute(
                """
                INSERT INTO rooms (building, floor, room_number, rows, cols, seats_per_bench)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (building, floor, room_number, rows, cols, seats_per_bench),
            )
            conn.commit()
            flash(f"Room {room_number} added ({rows * cols * seats_per_bench} seats).", "success")
        except sqlite3.IntegrityError:
            flash(f"Room {room_number} already exists.", "danger")
        return redirect(url_for("admin_dashboard"))

    @app.route("/admin/rooms/<int:room_id>/delete", methods=["POST"])
    @login_required
    def delete_room(room_id: int) -> Response:
        conn = db()
        conn.execute("DELETE FROM rooms WHERE id = ?", (room_id,))
        conn.commit()
        flash("Room deleted.", "info")
        return redirect(url_for("admin_dashboard"))

    @app.route("/admin/exams", methods=["POST"])
    @login_required
    def add_exam() -> Response:
        subject_code = request.form.get("subject_code", "").strip().upper()
        subject_name = request.form.get("subject_name", "").strip()
        exam_date = request.form.get("exam_date", "").strip()
        time_slot = request.form.get("time_slot", "").strip()

        if not subject_code or not subject_name or not exam_date or not time_slot:
            flash("All exam fields are required.", "danger")
            return redirect(url_for("admin_dashboard"))

        conn = db()
        try:
            conn.execute(
                """
                INSERT INTO exams (subject_code, subject_name, exam_date, time_slot)
                VALUES (?, ?, ?, ?)
                """,
                (subject_code, subject_name, exam_date, time_slot),
            )
            conn.commit()
            flash(f"Exam {subject_code} scheduled for {exam_date}.", "success")
        except sqlite3.IntegrityError:
            flash(f"Exam {subject_code} on {exam_date} ({time_slot}) already exists.", "danger")
        return redirect(url_for("admin_dashboard"))

    @app.route("/admin/exams/<int:exam_id>/delete", methods=["POST"])
    @login_required
    def delete_exam(exam_id: int) -> Response:
        conn = db()
        conn.execute("DELETE FROM exams WHERE id = ?", (exam_id,))
        conn.commit()
        flash("Exam session deleted.", "info")
        return redirect(url_for("admin_dashboard"))

    @app.route("/admin/students", methods=["POST"])
    @login_required
    def add_student() -> Response:
        roll_number = request.form.get("roll_number", "").strip().upper()
        name = request.form.get("name", "").strip()
        department = request.form.get("department", "").strip().upper()
        exam_ids = request.form.getlist("exam_ids")
        try:
            semester = int(request.form.get("semester", "1"))
        except ValueError:
            flash("Semester must be a number.", "danger")
            return redirect(url_for("admin_dashboard"))

        if not roll_number or not name or not department or semester <= 0:
            flash("Please provide valid student details.", "danger")
            return redirect(url_for("admin_dashboard"))

        conn = db()
        existing = conn.execute(
            "SELECT id FROM students WHERE roll_number = ?", (roll_number,)
        ).fetchone()
        if existing:
            student_id = existing["id"]
            conn.execute(
                "UPDATE students SET name = ?, department = ?, semester = ? WHERE id = ?",
                (name, department, semester, student_id),
            )
        else:
            cur = conn.execute(
                """
                INSERT INTO students (roll_number, name, department, semester)
                VALUES (?, ?, ?, ?)
                """,
                (roll_number, name, department, semester),
            )
            student_id = cur.lastrowid

        for eid_raw in exam_ids:
            try:
                eid = int(eid_raw)
                conn.execute(
                    "INSERT OR IGNORE INTO registrations (exam_id, student_id) VALUES (?, ?)",
                    (eid, student_id),
                )
            except ValueError:
                continue

        conn.commit()
        flash(f"Saved student {roll_number} and updated exam registrations.", "success")
        return redirect(url_for("admin_dashboard"))

    @app.route("/admin/students/<int:student_id>/delete", methods=["POST"])
    @login_required
    def delete_student(student_id: int) -> Response:
        conn = db()
        conn.execute("DELETE FROM students WHERE id = ?", (student_id,))
        conn.commit()
        flash("Student removed.", "info")
        return redirect(url_for("admin_dashboard"))

    @app.route("/admin/students/import", methods=["POST"])
    @login_required
    def import_students_csv() -> Response:
        uploaded = request.files.get("csv_file")
        if uploaded is None or not uploaded.filename:
            flash("Please select a CSV file to upload.", "danger")
            return redirect(url_for("admin_dashboard"))

        raw_text = uploaded.read().decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(raw_text))
        required = {"roll_number", "name", "department", "semester", "subject_code"}
        if not reader.fieldnames or not required.issubset({f.strip() for f in reader.fieldnames}):
            flash(
                "CSV header must include: roll_number, name, department, semester, subject_code",
                "danger",
            )
            return redirect(url_for("admin_dashboard"))

        conn = db()
        exams_by_code = {}
        for row in conn.execute("SELECT id, subject_code FROM exams").fetchall():
            exams_by_code.setdefault(row["subject_code"].upper(), []).append(row["id"])

        imported = 0
        registered = 0
        skipped = 0

        for row in reader:
            roll = (row.get("roll_number") or "").strip().upper()
            name = (row.get("name") or "").strip()
            dept = (row.get("department") or "").strip().upper()
            subj = (row.get("subject_code") or "").strip().upper()
            try:
                sem = int((row.get("semester") or "0").strip())
            except ValueError:
                sem = 0

            if not roll or not name or not dept or sem <= 0:
                skipped += 1
                continue

            existing = conn.execute(
                "SELECT id FROM students WHERE roll_number = ?", (roll,)
            ).fetchone()
            if existing:
                student_id = existing["id"]
                conn.execute(
                    "UPDATE students SET name = ?, department = ?, semester = ? WHERE id = ?",
                    (name, dept, sem, student_id),
                )
            else:
                cur = conn.execute(
                    """
                    INSERT INTO students (roll_number, name, department, semester)
                    VALUES (?, ?, ?, ?)
                    """,
                    (roll, name, dept, sem),
                )
                student_id = cur.lastrowid
            imported += 1

            for exam_id in exams_by_code.get(subj, []):
                conn.execute(
                    "INSERT OR IGNORE INTO registrations (exam_id, student_id) VALUES (?, ?)",
                    (exam_id, student_id),
                )
                registered += 1

        conn.commit()
        flash(
            f"CSV processed: {imported} student rows saved, {registered} exam registrations linked, {skipped} skipped.",
            "success",
        )
        return redirect(url_for("admin_dashboard"))

    @app.route("/admin/sample-csv")
    @login_required
    def download_sample_csv() -> Response:
        sample = (
            "roll_number,name,department,semester,subject_code\n"
            "4UB24CS131,SAGAR B R,CSE,5,BCS501\n"
            "4UB24CS132,RAKESH SANNATAMMANNAVAR,CSE,5,BCS501\n"
            "4UB25CS400,AJITKUMAR SHANKU,CSE,5,BCS502\n"
        )
        return Response(
            sample,
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=sample_students.csv"},
        )

    @app.route("/admin/exams/<int:exam_id>/allocate", methods=["POST"])
    @login_required
    def allocate_exam(exam_id: int) -> Response:
        selected_rooms = [int(rid) for rid in request.form.getlist("room_ids") if rid.isdigit()]
        conn = db()
        try:
            summary = allocate_exam_seats(conn, exam_id, selected_rooms or None)
            flash(
                f"Allocated {summary['allocated_count']} seats across {summary['rooms_used']} room(s).",
                "success",
            )
        except AllocationError as exc:
            flash(str(exc), "danger")
        return redirect(url_for("admin_dashboard"))

    @app.route("/admin/exams/<int:exam_id>/clear", methods=["POST"])
    @login_required
    def clear_exam_allocations(exam_id: int) -> Response:
        conn = db()
        conn.execute("DELETE FROM allocations WHERE exam_id = ?", (exam_id,))
        conn.commit()
        flash("Cleared seat allocations for the selected exam.", "info")
        return redirect(url_for("admin_dashboard"))

    @app.route("/admin/room-sheet/<int:exam_id>/<int:room_id>")
    @login_required
    def room_sheet(exam_id: int, room_id: int) -> str | tuple[str, int]:
        conn = db()
        exam = conn.execute("SELECT * FROM exams WHERE id = ?", (exam_id,)).fetchone()
        room = conn.execute("SELECT * FROM rooms WHERE id = ?", (room_id,)).fetchone()
        if exam is None or room is None:
            return "Exam or room not found.", 404

        occupants = conn.execute(
            """
            SELECT a.row_num, a.col_num, a.bench_pos, a.seat_label,
                   s.roll_number, s.name, s.department, e.subject_code
            FROM allocations a
            JOIN exams e ON e.id = a.exam_id
            JOIN students s ON s.id = a.student_id
            WHERE a.room_id = ? AND e.exam_date = ? AND e.time_slot = ?
            ORDER BY a.row_num, a.col_num, a.bench_pos
            """,
            (room_id, exam["exam_date"], exam["time_slot"]),
        ).fetchall()

        grid: dict[tuple[int, int, int], dict[str, Any]] = {}
        exam_students: list[dict[str, Any]] = []
        for occ in occupants:
            grid[(occ["row_num"], occ["col_num"], occ["bench_pos"])] = dict(occ)
            if occ["subject_code"] == exam["subject_code"]:
                exam_students.append(dict(occ))

        exam_students.sort(key=lambda item: item["roll_number"])

        return render_template(
            "room_sheet.html",
            exam=exam,
            room=room,
            grid=grid,
            exam_students=exam_students,
        )

    @app.route("/robots.txt")
    def robots_txt() -> Response:
        sitemap_url = url_for("sitemap_xml", _external=True)
        body = f"User-agent: *\nAllow: /\nDisallow: /admin\nSitemap: {sitemap_url}\n"
        return Response(body, mimetype="text/plain")

    @app.route("/sitemap.xml")
    def sitemap_xml() -> Response:
        home_url = url_for("index", _external=True)
        xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"  <url><loc>{home_url}</loc></url>\n"
            "</urlset>\n"
        )
        return Response(xml, mimetype="application/xml")

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(debug=debug, host="0.0.0.0", port=port)