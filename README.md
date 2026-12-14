# UBDTCE Exam Hall Seat Finder & Route Navigator

A web application built with **Python (Flask)** and **SQLite** to automate exam hall seat allocation for **130 CSE students (`4UB24CS001` – `4UB24CS130`)** across **5 exam halls (`G01`, `G02`, `F01`, `F02`, `F03`)** and guide students step-by-step from the **Main Entrance** to their exact seat using **Dijkstra's shortest-path algorithm**.

## Features

- **Student Seat Finder & Indoor Route Navigator (`/`)**:
  - Search by **USN** (`4UB24CS001` to `4UB24CS130`), with optional exam session, start point, and corridor closure filters.
  - Displays Building (`UBDTCE Main Block`), Floor (`Ground Floor` / `First Floor`), Exam Hall (`G01`, `G02`, `F01`, `F02`, `F03`), Seat Code (`R#-C#-A/B`), and a **2D classroom bench grid** highlighting your seat.
  - **Entrance-to-Hall Route Map**: Interactive Ground Floor & First Floor SVG map with animated shortest route from the **Main Entrance** via the **Central Courtyard** corridors and **Central Staircase** directly to your bench, plus an optional Dijkstra graph (`nodes & edges`) overlay and corridor closure re-routing demo.
- **Admin Dashboard (`/admin`)**:
  - Protected by session login (default: `admin` / `admin123`, configurable via `ADMIN_USERNAME` and `ADMIN_PASSWORD`).
  - Manage **Exam Halls / Rooms**, **Exam Sessions**, and **Students** (single add or bulk CSV upload via `sample_students.csv`).
  - **Auto-Allocation** (`allocator.py`) assigns contiguous USN blocks for single-department exams and interleaves departments for multi-department exams.
  - **Printable Room Sheets (`/admin/room-sheet/<exam_id>/<room_id>`)** with Door Notice roll ranges, 2D bench diagram, and attendance signature table.

## Quick Start

1. Install dependencies (if needed):
   ```powershell
   pip install -r requirements.txt
   ```
2. Run the application:
   ```powershell
   python app.py
   ```
3. Open `http://127.0.0.1:5000` in your browser:
   - Try USNs such as `4UB24CS001`, `4UB24CS038`, `4UB24CS065`, or `4UB24CS130`.
   - Open `/admin` and sign in with `admin` / `admin123`.

## Running Tests

```powershell
python -m unittest discover -s tests -v
```

## Deploying to a Public Website URL (Free on Render)

1. Push this folder to a **GitHub** repository.
2. Sign in to **Render** (`https://render.com`), click **New + -> Blueprint** (or **Web Service**), and select your repository.
3. Render automatically reads `render.yaml` / `Procfile` (`gunicorn wsgi:app --bind 0.0.0.0:$PORT`) and `requirements.txt`.
4. Set a strong `ADMIN_PASSWORD` environment variable when prompted, then deploy.
5. Once live, Render gives you a public website URL such as `https://ubdtce-exam-seat-finder.onrender.com`.
6. *(Optional — Appear on Google Search)*: Add your live URL in **Google Search Console** (`https://search.google.com/search-console`) and submit `/sitemap.xml` so Google indexes your site.

