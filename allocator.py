"""Seating allocation engine with anti-malpractice department interleaving."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
import sqlite3


@dataclass(frozen=True)
class SeatSlot:
    """Represents a single physical seat inside an exam hall."""

    room_id: int
    room_number: str
    row_num: int
    col_num: int
    bench_pos: int

    @property
    def label(self) -> str:
        """Human-readable seat code such as R1-C2-A."""
        side = "A" if self.bench_pos == 1 else "B"
        return f"R{self.row_num}-C{self.col_num}-{side}"


class AllocationError(ValueError):
    """Raised when a seating plan cannot be generated for an exam."""


def _interleave_by_department(students: list[sqlite3.Row]) -> list[sqlite3.Row]:
    """Order students round-robin across departments to separate peers."""
    buckets: dict[str, deque[sqlite3.Row]] = defaultdict(deque)
    for student in sorted(students, key=lambda s: (s["department"], s["roll_number"])):
        buckets[student["department"]].append(student)

    ordered_depts = sorted(buckets.keys(), key=lambda d: (-len(buckets[d]), d))
    result: list[sqlite3.Row] = []
    while any(buckets.values()):
        for dept in ordered_depts:
            if buckets[dept]:
                result.append(buckets[dept].popleft())
    return result


def _room_sort_key(room: sqlite3.Row) -> tuple[int, str, str]:
    """Order Ground Floor halls (G01, G02) before First Floor halls (F01..F03)."""
    floor_text = (room["floor"] or "").lower()
    floor_rank = 0 if "ground" in floor_text else 1
    return (floor_rank, room["building"], room["room_number"])


def allocate_exam_seats(
    conn: sqlite3.Connection,
    exam_id: int,
    room_ids: list[int] | None = None,
) -> dict[str, object]:
    """
    Assign seats for all students registered in `exam_id`.

    Respects seats already occupied by concurrent exams (same date and time slot).
    For multi-department exams, interleaves students across departments and avoids
    same-department bench partners. For single-department exams, assigns contiguous
    USN blocks room by room while still spacing out partially filled rooms.
    """
    exam = conn.execute("SELECT * FROM exams WHERE id = ?", (exam_id,)).fetchone()
    if exam is None:
        raise AllocationError("Exam session not found.")

    students = conn.execute(
        """
        SELECT s.id, s.roll_number, s.name, s.department
        FROM registrations r
        JOIN students s ON s.id = r.student_id
        WHERE r.exam_id = ?
        ORDER BY s.roll_number
        """,
        (exam_id,),
    ).fetchall()
    if not students:
        raise AllocationError("No students are registered for this exam.")

    if room_ids:
        placeholders = ",".join("?" for _ in room_ids)
        rooms = conn.execute(
            f"SELECT * FROM rooms WHERE id IN ({placeholders})",
            room_ids,
        ).fetchall()
    else:
        rooms = conn.execute("SELECT * FROM rooms").fetchall()

    rooms = sorted(rooms, key=_room_sort_key)
    if not rooms:
        raise AllocationError("No exam rooms available for allocation.")

    occupied_rows = conn.execute(
        """
        SELECT a.room_id, a.row_num, a.col_num, a.bench_pos, s.department
        FROM allocations a
        JOIN exams e ON e.id = a.exam_id
        JOIN students s ON s.id = a.student_id
        WHERE e.exam_date = ? AND e.time_slot = ? AND a.exam_id != ?
        """,
        (exam["exam_date"], exam["time_slot"], exam_id),
    ).fetchall()

    occupied_seats = {
        (row["room_id"], row["row_num"], row["col_num"], row["bench_pos"])
        for row in occupied_rows
    }
    bench_depts: dict[tuple[int, int, int], set[str]] = defaultdict(set)
    for row in occupied_rows:
        bench_depts[(row["room_id"], row["row_num"], row["col_num"])].add(row["department"])

    departments = {s["department"] for s in students}
    available_slots: list[SeatSlot] = []

    if len(departments) == 1:
        # Fill one hall at a time so USN ranges stay contiguous per room,
        # while preferring bench position A before B inside each room.
        for room in rooms:
            for bench_pos in (1, 2):
                if bench_pos > room["seats_per_bench"]:
                    continue
                for col_num in range(1, room["cols"] + 1):
                    for row_num in range(1, room["rows"] + 1):
                        key = (room["id"], row_num, col_num, bench_pos)
                        if key not in occupied_seats:
                            available_slots.append(
                                SeatSlot(
                                    room_id=room["id"],
                                    room_number=room["room_number"],
                                    row_num=row_num,
                                    col_num=col_num,
                                    bench_pos=bench_pos,
                                )
                            )
    else:
        for bench_pos in (1, 2):
            for room in rooms:
                if bench_pos > room["seats_per_bench"]:
                    continue
                for row_num in range(1, room["rows"] + 1):
                    for col_num in range(1, room["cols"] + 1):
                        key = (room["id"], row_num, col_num, bench_pos)
                        if key not in occupied_seats:
                            available_slots.append(
                                SeatSlot(
                                    room_id=room["id"],
                                    room_number=room["room_number"],
                                    row_num=row_num,
                                    col_num=col_num,
                                    bench_pos=bench_pos,
                                )
                            )

    if len(available_slots) < len(students):
        raise AllocationError(
            f"Insufficient capacity: {len(students)} students registered, "
            f"but only {len(available_slots)} free seats available."
        )

    assignments: list[tuple[int, int, int, int, int, int, str]] = []
    if len(departments) == 1:
        for student, slot in zip(students, available_slots):
            assignments.append(
                (
                    exam_id,
                    student["id"],
                    slot.room_id,
                    slot.row_num,
                    slot.col_num,
                    slot.bench_pos,
                    slot.label,
                )
            )
    else:
        ordered_students = _interleave_by_department(students)
        remaining_slots = list(available_slots)
        for student in ordered_students:
            chosen_idx = 0
            for idx, slot in enumerate(remaining_slots):
                partner_depts = bench_depts[(slot.room_id, slot.row_num, slot.col_num)]
                if student["department"] not in partner_depts:
                    chosen_idx = idx
                    break

            chosen = remaining_slots.pop(chosen_idx)
            bench_depts[(chosen.room_id, chosen.row_num, chosen.col_num)].add(student["department"])
            assignments.append(
                (
                    exam_id,
                    student["id"],
                    chosen.room_id,
                    chosen.row_num,
                    chosen.col_num,
                    chosen.bench_pos,
                    chosen.label,
                )
            )

    conn.execute("DELETE FROM allocations WHERE exam_id = ?", (exam_id,))
    conn.executemany(
        """
        INSERT INTO allocations (
            exam_id, student_id, room_id, row_num, col_num, bench_pos, seat_label
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        assignments,
    )
    conn.commit()

    rooms_used = len({item[2] for item in assignments})
    return {
        "exam_id": exam_id,
        "allocated_count": len(assignments),
        "rooms_used": rooms_used,
    }
