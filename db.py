"""SQLite database setup, schema management, and UBDTCE CSE 130-student seed data."""

from __future__ import annotations

import os
from pathlib import Path
import sqlite3

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "exam_seats.db"

# Names transcribed from uploaded UBDTCE 5th Sem CSE student sheets (001-130).
TRANSCRIBED_NAMES: dict[int, str] = {
    1: "ABHISHEK CHANDRAPPA GOTAGODI",
    2: "ADITYA K B (SNQ)",
    3: "AISHWARYA D",
    4: "AISHWARYA H B",
    5: "AISHWARYA H M",
    6: "AJEET YALLAPPA HOSAMANI",
    7: "AKASH M M",
    8: "AKASHA L G",
    9: "AKSHATA PARAMESHAPPA TALAVAR",
    10: "AMBIKA",
    11: "AMRUTA T M",
    12: "AMRUTHA H",
    13: "ANANYA S",
    14: "ANKITA RAJENDRA BAGALI",
    15: "ASHWINI N",
    16: "BHARATHESH R (SNQ)",
    17: "BHAVANA L BANNIHATTI",
    18: "C J ANANYA",
    19: "C SANJANA",
    20: "CHAITHRA C N",
    21: "CHAITRA C R",
    22: "CHAITRA D C",
    23: "CHAITRA NAGARAJ CHAKRASALI",
    24: "CHANDANA S H",
    25: "DARSHAN H M",
    26: "DARSHAN H P",
    27: "DEEPRAJ V",
    29: "DHANESHWARI HIREMATH",
    30: "EVAN",
    31: "FAYAZ D",
    32: "G SANGEETHA",
    33: "GOUSIYA BANU",
    34: "INDU Y",
    35: "JANARDHAN S",
    36: "JAVALI VEERENDRA",
    37: "JYOTI",
    38: "K M SHARATHKUMAR",
    39: "KAVITA",
    40: "KEERTHANA N",
    41: "KEERTI ADIVAYYA HIREMATH",
    42: "KIRAN D",
    43: "KIRTHAN KOTE S",
    44: "KUSHALA HUGAR",
    45: "LAMBANI YOGEESH",
    46: "LIKHITHA L",
    47: "M S MANASA",
    48: "M SANJANA",
    49: "MADHU KUMAR B K",
    50: "MALLAMMA SHIDDAPPA BETAGERI",
    51: "MANASI B K",
    52: "MANOJ S",
    53: "MANOJ T P",
    54: "MANUSHREE",
    55: "MEGHANA T",
    56: "MITHUN K",
    57: "MOHAMMED GOUSE M (SNQ)",
    58: "MOHAMMED ZAKI",
    59: "MOKSHA",
    60: "MONIKA",
    61: "MUDDURAJU R",
    62: "MUDIYAPPA",
    63: "MUKTA KALLATTI",
    64: "MURIKI VENKATA SUBBA JAITHRA",
    65: "N M AMULYA RANI",
    66: "NANDA KISHOR G",
    67: "NAYANA H",
    68: "NAYANA K C",
    69: "NAYANATARA K",
    71: "NIRANJAN KUDRAL",
    72: "NITHINKUMAR N S",
    73: "P R VARUN KUMAR",
    74: "PALLAVI B MARIBASAPPANAVAR",
    76: "PARAMESHWARI N H",
    77: "PAVITHRA B",
    79: "PRAJWAL R",
    80: "PRIYA KASHETTI",
    81: "PRIYANKA BHIMAPPA DHAVALESHWAR",
    82: "RAHUL H NAIK",
    83: "RAHULKUMAR R",
    84: "RANJANA RAJ",
    85: "RANJITHA J R",
    86: "REKHA K",
    87: "ROOPA A S",
    88: "SAHANA M",
    89: "SAHANA MARUTI KAREMMANAVAR",
    90: "SAHANA S VERNEKAR",
    91: "SAMEENA KHANUM SOUDAGAR",
    92: "SAMPADA RAMA NAIK",
    93: "SAMRUDDHI SANJAY GURAV",
    94: "SANDHYA BAI T",
    95: "SANIYA BANU",
    96: "SAVITA CHAVALI",
    97: "SHASHIDHAR KURUBAR",
    98: "SHREYA SHASHIDHARA HIREMATH",
    99: "SHREYAS JADHAV",
    100: "SHWETA",
    101: "SIDDHARTH BHASME",
    102: "SNEHALATHA U (SNQ)",
    103: "SOUJANYA S",
    104: "SPANDANA P M",
    105: "SPOORTI",
    106: "SUHEEL UMARAN BENKIPUR",
    108: "SUREKHA",
    109: "SUSHMITHA K S",
    110: "SUVARNA ANEHOSUR",
    111: "SYED FAIZAN",
    112: "TEJASHWINI VIRUPAKSHAPPA SHETTAR",
    113: "TRIVENI",
    114: "UDAYA TEJA C P",
    115: "VAISHNAVI G K",
    116: "VANDANA (SNQ)",
    117: "VARSHINI SADANANDAGOUDA PATIL",
    118: "VARSHITHA C ANGADI",
    119: "VARUN M Y",
    120: "VARUN S",
    121: "VARUNA M",
    122: "VASUDEV D",
    123: "VINAYAK RUDRAYYA TORAGALMATH",
    124: "VISHWANATHA BASAVARAJ GADAG (SNQ)",
    125: "YASHASWINI T G",
    126: "SHRUSTI N. R.",
    128: "J VINUTHA",
    130: "SOUNDARYA K S",
}

# Placeholder names for USNs skipped on the uploaded sheets (028, 070, 075, 078, 107, 127, 129).
SUPPLEMENTAL_NAMES: dict[int, str] = {
    28: "GOWTHAMI T",
    70: "NIKHIL GOWDA",
    75: "PAVAN KUMAR S",
    78: "POORVIKA R",
    107: "SUMANTH K",
    127: "TEJASWINI M",
    129: "VIJAYALAXMI P",
}


# 5th Sem CSE exam timetable: (subject code, subject name, date, time slot).
DEFAULT_EXAMS: list[tuple[str, str, str, str]] = [
    ("BCS501", "Software Engineering & Project Management", "2026-12-21", "09:30 AM - 10:30 AM"),
    ("BCS502", "Computer Networks", "2026-12-21", "02:30 PM - 03:30 PM"),
    ("BCS503", "Theory of Computation", "2026-12-22", "09:30 AM - 10:30 AM"),
    ("BCS515B", "Artificial Intelligence", "2026-12-22", "02:30 PM - 03:30 PM"),
    ("BRMK557", "Research Methodology & IPR", "2026-12-23", "09:30 AM - 10:30 AM"),
    ("BCS508", "Environmental Studies & E-Waste Management", "2026-12-23", "02:30 PM - 03:30 PM"),
]

# Subjects added after the first release; added to existing databases on startup.
ADDED_EXAM_CODES = {"BCS515B", "BRMK557", "BCS508"}


def get_db_path() -> Path:
    """Return the configured SQLite database path."""
    env_path = os.environ.get("EXAM_HALL_DB_PATH")
    return Path(env_path) if env_path else DEFAULT_DB_PATH


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Open a SQLite connection with row factory and foreign keys enabled."""
    target = db_path or get_db_path()
    conn = sqlite3.connect(target)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Path | None = None, seed_demo: bool = True) -> None:
    """Create database tables and optionally populate demo records if empty."""
    conn = get_connection(db_path)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS rooms (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                building TEXT NOT NULL,
                floor TEXT NOT NULL,
                room_number TEXT NOT NULL UNIQUE,
                rows INTEGER NOT NULL CHECK (rows > 0),
                cols INTEGER NOT NULL CHECK (cols > 0),
                seats_per_bench INTEGER NOT NULL DEFAULT 2 CHECK (seats_per_bench IN (1, 2))
            );

            CREATE TABLE IF NOT EXISTS exams (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject_code TEXT NOT NULL,
                subject_name TEXT NOT NULL,
                exam_date TEXT NOT NULL,
                time_slot TEXT NOT NULL,
                UNIQUE(subject_code, exam_date, time_slot)
            );

            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                roll_number TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                department TEXT NOT NULL,
                semester INTEGER NOT NULL CHECK (semester > 0)
            );

            CREATE TABLE IF NOT EXISTS registrations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exam_id INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
                student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
                UNIQUE(exam_id, student_id)
            );

            CREATE TABLE IF NOT EXISTS allocations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exam_id INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
                student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
                room_id INTEGER NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
                row_num INTEGER NOT NULL CHECK (row_num > 0),
                col_num INTEGER NOT NULL CHECK (col_num > 0),
                bench_pos INTEGER NOT NULL CHECK (bench_pos IN (1, 2)),
                seat_label TEXT NOT NULL,
                UNIQUE(exam_id, student_id),
                UNIQUE(exam_id, room_id, row_num, col_num, bench_pos)
            );
            """
        )
        if seed_demo:
            _seed_if_empty(conn)
            _sync_transcribed_names(conn)
            _sync_added_exams(conn)
        conn.commit()
    finally:
        conn.close()


_OLD_SECTION_A_PLACEHOLDERS = {
    1: "AARAV PATIL",
    2: "ABHISHEK GOWDA",
    3: "ADITI KULKARNI",
    4: "AISHWARYA RAO",
    5: "AKASH SHETTY",
    6: "AKSHATA HEGDE",
    7: "AMOGH DESAI",
    8: "ANANYA JOSHI",
    9: "ANIRUDH NAIK",
    10: "ANKITA BHAT",
    11: "ANUSHKA KAMATH",
    12: "ARJUN REDDY",
    13: "ARPITA PATIL",
    14: "ASHWIN KUMAR",
    15: "BHAGYA SHREE",
    16: "BHARATH RAJ",
    17: "CHAITANYA N",
    18: "CHANDANA K",
    19: "CHETHAN G",
    20: "DARSHAN M",
    21: "DEEPAK S",
    22: "DEEPIKA V",
    23: "DEVIKA H",
    24: "DHANUSH R",
    25: "DIVYA B",
    26: "GAGAN P",
    27: "GANESH K",
    29: "HARISH N",
    30: "HARSHAVARDHAN S",
    31: "HEMANTH KUMAR",
    32: "HRITHIK M",
    33: "INCHARA P",
    34: "ISHIKA R",
    35: "JAGADEESH B",
    36: "JANHAVI D",
    37: "JEEVAN K",
}


def _sync_transcribed_names(conn: sqlite3.Connection) -> None:
    """Replace initial placeholder names with the real Section A names without overwriting admin edits."""
    updates = [
        (TRANSCRIBED_NAMES[num], f"4UB24CS{num:03d}", placeholder)
        for num, placeholder in _OLD_SECTION_A_PLACEHOLDERS.items()
        if num in TRANSCRIBED_NAMES
    ]
    conn.executemany(
        "UPDATE students SET name = ? WHERE roll_number = ? AND name = ?",
        updates,
    )


def _sync_added_exams(conn: sqlite3.Connection) -> None:
    """Add newly introduced subjects to an existing database, register all
    5th Sem CSE students for them, and allocate hall and seat numbers."""
    from allocator import AllocationError, allocate_exam_seats

    existing = {
        row["subject_code"].upper()
        for row in conn.execute("SELECT subject_code FROM exams").fetchall()
    }
    student_ids = [
        row["id"]
        for row in conn.execute(
            "SELECT id FROM students WHERE department = 'CSE' AND semester = 5 ORDER BY roll_number"
        ).fetchall()
    ]
    for code, name, exam_date, time_slot in DEFAULT_EXAMS:
        if code not in ADDED_EXAM_CODES or code in existing:
            continue
        cur = conn.execute(
            "INSERT INTO exams (subject_code, subject_name, exam_date, time_slot) VALUES (?, ?, ?, ?)",
            (code, name, exam_date, time_slot),
        )
        exam_id = cur.lastrowid
        conn.executemany(
            "INSERT OR IGNORE INTO registrations (exam_id, student_id) VALUES (?, ?)",
            [(exam_id, sid) for sid in student_ids],
        )
        if student_ids:
            try:
                allocate_exam_seats(conn, exam_id)
            except AllocationError:
                pass  # Admin can re-run allocation from the dashboard.


def _seed_if_empty(conn: sqlite3.Connection) -> None:
    """Populate the 5-hall floor plan, 130 USNs (4UB24CS001-130), and exams."""
    room_count = conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0]
    if room_count > 0:
        return

    # Matches the 2-floor building plan: G01, G02 (Ground) and F01, F02, F03 (First).
    # Each hall has 2 columns x 7 rows of 2-seater benches = 28 seats (140 seats total).
    rooms = [
        ("UBDT CSE Block", "Ground Floor", "G01", 7, 2, 2),
        ("UBDT CSE Block", "Ground Floor", "G02", 7, 2, 2),
        ("UBDT CSE Block", "First Floor", "F01", 7, 2, 2),
        ("UBDT CSE Block", "First Floor", "F02", 7, 2, 2),
        ("UBDT CSE Block", "First Floor", "F03", 7, 2, 2),
    ]
    conn.executemany(
        """
        INSERT INTO rooms (building, floor, room_number, rows, cols, seats_per_bench)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        rooms,
    )

    conn.executemany(
        """
        INSERT INTO exams (subject_code, subject_name, exam_date, time_slot)
        VALUES (?, ?, ?, ?)
        """,
        DEFAULT_EXAMS,
    )

    students = []
    for num in range(1, 131):
        usn = f"4UB24CS{num:03d}"
        name = TRANSCRIBED_NAMES.get(num) or SUPPLEMENTAL_NAMES.get(num) or f"STUDENT {num:03d}"
        students.append((usn, name, "CSE", 5))

    conn.executemany(
        """
        INSERT INTO students (roll_number, name, department, semester)
        VALUES (?, ?, ?, ?)
        """,
        students,
    )

    exam_ids = [row["id"] for row in conn.execute("SELECT id FROM exams ORDER BY id").fetchall()]
    student_ids = [
        row["id"] for row in conn.execute("SELECT id FROM students ORDER BY roll_number").fetchall()
    ]

    registrations = [(eid, sid) for eid in exam_ids for sid in student_ids]
    conn.executemany(
        "INSERT OR IGNORE INTO registrations (exam_id, student_id) VALUES (?, ?)",
        registrations,
    )

    from allocator import allocate_exam_seats

    for eid in exam_ids:
        allocate_exam_seats(conn, eid)