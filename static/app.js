(function () {
  "use strict";

  let lastLookupPayload = null;

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function initTabs() {
    const tabButtons = document.querySelectorAll(".tab-btn");
    if (!tabButtons.length) return;

    tabButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        const targetId = btn.getAttribute("data-tab");
        document
          .querySelectorAll(".tab-btn")
          .forEach((b) => b.classList.remove("active"));
        document
          .querySelectorAll(".tab-panel")
          .forEach((p) => p.classList.remove("active"));
        btn.classList.add("active");
        const panel = document.getElementById(targetId);
        if (panel) panel.classList.add("active");
      });
    });
  }

  // Hall outlines on the floor plan images (pixels, 734 x 994), used to highlight the target hall.
  const HALL_BOXES = {
    G01: [10, 10, 292, 292],
    G02: [437, 10, 287, 292],
    F01: [10, 10, 290, 292],
    F02: [440, 10, 284, 292],
    F03: [97, 670, 543, 292],
  };

  function renderFloorSvg(floorNum, route, showGraph) {
    const isGround = floorNum === 0;
    const title = isGround ? "GROUND FLOOR" : "FIRST FLOOR";
    const planImage = isGround
      ? "/static/img/ground_floor.jpg"
      : "/static/img/first_floor.jpg";
    const pathNodes = (route.path_nodes || []).filter(
      (n) => n.floor === floorNum,
    );
    const activeRoom = route.room_number;

    // Highlight the student's exam hall if it is on this floor
    let hallSvg = "";
    const box = HALL_BOXES[activeRoom];
    if (box && (activeRoom.startsWith("G") ? 0 : 1) === floorNum) {
      hallSvg = `<rect x="${box[0]}" y="${box[1]}" width="${box[2]}" height="${box[3]}" rx="6" class="plan-hall-target" style="fill: rgba(37, 99, 235, 0.14); stroke: #1d4ed8; stroke-width: 6;" />`;
    }

    // Route segment on this floor
    let routeSvg = "";
    if (pathNodes.length >= 2) {
      const pts = pathNodes.map((n) => `${n.x},${n.y}`).join(" ");
      routeSvg += `<polyline points="${pts}" class="route-line-glow" style="fill: none; stroke: rgba(249, 115, 22, 0.35); stroke-width: 18; stroke-linecap: round; stroke-linejoin: round;" />`;
      routeSvg += `<polyline points="${pts}" class="route-line" style="fill: none; stroke: #f97316; stroke-width: 7; stroke-linecap: round; stroke-linejoin: round; stroke-dasharray: 16 10;" />`;
    }

    // Start marker on the floor containing the first path node
    if (
      (route.path_nodes || []).length > 0 &&
      route.path_nodes[0].floor === floorNum
    ) {
      const startPt = route.path_nodes[0];
      routeSvg += `
        <circle cx="${startPt.x}" cy="${startPt.y}" r="12" class="marker-start" style="fill: #0f172a; stroke: #ffffff; stroke-width: 4;" />
        <rect x="${startPt.x - 34}" y="${startPt.y - 44}" width="68" height="24" rx="6" class="marker-label-bg" style="fill: #0f172a;" />
        <text x="${startPt.x}" y="${startPt.y - 27}" text-anchor="middle" class="marker-label" style="fill: #ffffff; font-size: 15px; font-weight: 800;">START</text>
      `;
    }

    // Staircase marker where the route changes floor
    const crossesFloors = (route.path_nodes || []).some((n) => n.floor === 1);
    if (crossesFloors && pathNodes.length) {
      const stair = pathNodes.find(
        (n) => n.node_id === "GF_STAIR_BASE" || n.node_id === "FF_STAIR_TOP",
      );
      if (stair) {
        routeSvg += `<circle cx="${stair.x}" cy="${stair.y}" r="10" class="marker-stair" style="fill: #f97316; stroke: #ffffff; stroke-width: 4;" />`;
      }
    }

    // Destination seat marker
    if (route.seat_point && route.seat_point.floor === floorNum) {
      const sp = route.seat_point;
      routeSvg += `
        <circle cx="${sp.x}" cy="${sp.y}" r="17" class="marker-seat-ring" style="fill: rgba(16, 185, 129, 0.28); stroke: #10b981; stroke-width: 3;" />
        <circle cx="${sp.x}" cy="${sp.y}" r="9" class="marker-seat" style="fill: #059669; stroke: #ffffff; stroke-width: 3;" />
      `;
    }

    // Optional Dijkstra graph overlay
    let graphSvg = "";
    if (showGraph) {
      (route.graph_edges || []).forEach((edge) => {
        if (edge.floor_from === floorNum && edge.floor_to === floorNum) {
          graphSvg += `<line x1="${edge.x1}" y1="${edge.y1}" x2="${edge.x2}" y2="${edge.y2}" class="${edge.closed ? "graph-edge-closed" : "graph-edge"}" />`;
        }
      });
      (route.graph_nodes || []).forEach((node) => {
        if (node.floor === floorNum) {
          graphSvg += `<circle cx="${node.x}" cy="${node.y}" r="6" class="graph-node" />`;
        }
      });
    }

    return `
      <div class="floor-map-card">
        <div class="floor-map-header">${title}</div>
        <svg viewBox="0 0 734 994" class="building-svg plan-svg" role="img" aria-label="${title} floor plan with route">
          <image href="${planImage}" x="0" y="0" width="734" height="994" preserveAspectRatio="none" />
          ${hallSvg}
          ${graphSvg}
          ${routeSvg}
        </svg>
      </div>
    `;
  }

  function renderRouteSection(item) {
    const route = item.route;
    if (!route || !route.supported) {
      return route
        ? `<div class="route-panel"><p class="muted">${escapeHtml((route.steps || []).join(" "))}</p></div>`
        : "";
    }

    const showGraph = Boolean(
      document.getElementById("show-graph-toggle")?.checked,
    );
    const stepsList = (route.steps || [])
      .map(
        (step, i) =>
          `<li><span class="step-num">${i + 1}</span><span>${escapeHtml(step)}</span></li>`,
      )
      .join("");

    return `
      <div class="route-panel">
        <div class="route-header">
          <div>
            <h3>Location &amp; Shortest Route to ${escapeHtml(item.room_number)} (${escapeHtml(item.seat_label)})</h3>
            <p class="muted">Computed with Dijkstra shortest-path routing across building corridors and staircase.</p>
          </div>
          <div class="route-metrics">
            <div class="metric-chip"><strong>${escapeHtml(route.distance_m)} m</strong><span>walk</span></div>
            <div class="metric-chip"><strong>${escapeHtml(route.est_minutes)} min</strong><span>est. time</span></div>
            <div class="metric-chip"><strong>${escapeHtml(route.nodes_explored)}</strong><span>nodes explored</span></div>
          </div>
        </div>

        <div class="route-layout">
          <div class="directions-card">
            <h4>Directions to Seat ${escapeHtml(item.seat_label)}</h4>
            <ol class="directions-list">${stepsList}</ol>
            <div class="route-legend">
              <span><i class="legend-dot start"></i> Start Point</span>
              <span><i class="legend-line"></i> Shortest Route</span>
              <span><i class="legend-dot seat"></i> Your Seat</span>
            </div>
          </div>
          <div class="dual-floor-grid">
            ${renderFloorSvg(0, route, showGraph)}
            ${renderFloorSvg(1, route, showGraph)}
          </div>
        </div>
      </div>
    `;
  }

  function renderSeatGrid(item, studentRoll) {
    const occupantsMap = new Map();
    (item.room_occupants || []).forEach((occ) => {
      occupantsMap.set(`${occ.row_num}-${occ.col_num}-${occ.bench_pos}`, occ);
    });

    let benchesHtml = "";
    for (let r = 1; r <= item.rows; r += 1) {
      for (let c = 1; c <= item.cols; c += 1) {
        let seatsHtml = "";
        for (let pos = 1; pos <= item.seats_per_bench; pos += 1) {
          const occ = occupantsMap.get(`${r}-${c}-${pos}`);
          const code = pos === 1 ? "A" : "B";
          if (occ) {
            const isMine = occ.roll_number === studentRoll;
            seatsHtml += `
              <div class="seat-cell ${isMine ? "seat-mine" : "occupied"}">
                <span class="seat-code">${code}${isMine ? " (YOU)" : ""}</span>
                <strong>${escapeHtml(occ.roll_number)}</strong>
                <small>${escapeHtml(occ.name)}</small>
              </div>
            `;
          } else {
            seatsHtml += `
              <div class="seat-cell empty">
                <span class="seat-code">${code}</span>
                <small>Empty</small>
              </div>
            `;
          }
        }
        benchesHtml += `
          <div class="bench-box">
            <div class="bench-label">Row ${r} &middot; Col ${c}</div>
            <div class="bench-seats">${seatsHtml}</div>
          </div>
        `;
      }
    }

    return `
      <div class="room-grid-section">
        <h3>Hall ${escapeHtml(item.room_number)} &mdash; 2D Classroom Seating Plan</h3>
        <div class="invigilator-bar">Invigilator Desk / Front Board</div>
        <div class="seat-grid" style="grid-template-columns: repeat(${item.cols}, minmax(160px, 1fr));">
          ${benchesHtml}
        </div>
      </div>
    `;
  }

  function renderLookupResults(data, container) {
    const student = data.student;
    const allocations = data.allocations || [];

    let html = `
      <div class="student-banner">
        <div>
          <strong>${escapeHtml(student.name)}</strong>
          <span class="muted">(${escapeHtml(student.roll_number)})</span>
        </div>
        <div class="muted">
          Department: <strong>${escapeHtml(student.department)}</strong> &middot;
          Semester: <strong>${escapeHtml(student.semester)}</strong>
        </div>
      </div>
    `;

    if (!allocations.length) {
      html += `
        <div class="card">
          <p class="muted">No exam registrations found for this student under the selected filter.</p>
        </div>
      `;
      container.innerHTML = html;
      return;
    }

    allocations.forEach((item) => {
      const hasSeat = item.room_number !== null && item.seat_label !== null;
      html += `
        <article class="exam-result-card">
          <div class="result-top">
            <div>
              <h2>${escapeHtml(item.subject_code)} &mdash; ${escapeHtml(item.subject_name)}</h2>
              <div class="muted">${escapeHtml(item.exam_date)} &middot; ${escapeHtml(item.time_slot)}</div>
            </div>
            <span class="badge ${hasSeat ? "badge-success" : "badge-neutral"}">
              ${hasSeat ? "Seat Assigned" : "Pending Allocation"}
            </span>
          </div>
          ${hasSeat
          ? `
                <div class="seat-highlight">
                  <div class="seat-metric">
                    <span>Building</span>
                    <strong>${escapeHtml(item.building)}</strong>
                  </div>
                  <div class="seat-metric">
                    <span>Floor</span>
                    <strong>${escapeHtml(item.floor)}</strong>
                  </div>
                  <div class="seat-metric">
                    <span>Exam Hall</span>
                    <strong>${escapeHtml(item.room_number)}</strong>
                  </div>
                  <div class="seat-metric">
                    <span>Seat Code</span>
                    <strong>${escapeHtml(item.seat_label)}</strong>
                  </div>
                </div>
                ${renderRouteSection(item)}
                ${renderSeatGrid(item, student.roll_number)}
              `
          : `<p class="muted">Seats have not been generated yet for this exam session. Please check back later.</p>`
        }
        </article>
      `;
    });

    container.innerHTML = html;
  }

  function initLookup() {
    const form = document.getElementById("lookup-form");
    if (!form) return;

    const rollInput = document.getElementById("roll-input");
    const examFilter = document.getElementById("exam-filter");
    const startNodeSelect = document.getElementById("start-node");
    const closureSelect = document.getElementById("closure-select");
    const graphToggle = document.getElementById("show-graph-toggle");
    const statusBox = document.getElementById("lookup-status");
    const resultsBox = document.getElementById("lookup-results");

    async function performLookup() {
      const roll = rollInput.value.trim();
      if (!roll) return;

      statusBox.className = "lookup-status alert alert-info";
      statusBox.textContent = "Finding exam seat and shortest walking route...";
      resultsBox.innerHTML = "";

      const params = new URLSearchParams({
        roll_number: roll,
        start_node: startNodeSelect ? startNodeSelect.value : "MAIN_ENTRANCE",
        closure: closureSelect ? closureSelect.value : "none",
      });
      if (examFilter.value) params.set("exam_id", examFilter.value);

      try {
        const response = await fetch(`/api/lookup?${params.toString()}`);
        const data = await response.json();
        if (!response.ok) {
          lastLookupPayload = null;
          statusBox.className = "lookup-status alert alert-danger";
          statusBox.textContent = data.error || "Unable to find seat.";
          return;
        }
        lastLookupPayload = data;
        statusBox.className = "lookup-status hidden";
        renderLookupResults(data, resultsBox);
      } catch (_err) {
        statusBox.className = "lookup-status alert alert-danger";
        statusBox.textContent = "Network error while checking seat assignment.";
      }
    }

    form.addEventListener("submit", (event) => {
      event.preventDefault();
      performLookup();
    });

    [examFilter, startNodeSelect, closureSelect].forEach((sel) => {
      if (sel) {
        sel.addEventListener("change", () => {
          if (rollInput.value.trim()) performLookup();
        });
      }
    });

    if (graphToggle) {
      graphToggle.addEventListener("change", () => {
        if (lastLookupPayload)
          renderLookupResults(lastLookupPayload, resultsBox);
      });
    }

    document.querySelectorAll(".pill-btn").forEach((pill) => {
      pill.addEventListener("click", () => {
        rollInput.value = pill.getAttribute("data-roll") || "";
        performLookup();
      });
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    initTabs();
    initLookup();
  });
})();
