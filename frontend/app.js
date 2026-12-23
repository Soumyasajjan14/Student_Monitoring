/**
 * SmartCampus – Student Monitoring & Grievance Management Frontend Logic
 * Connects directly to the FastAPI backend:
 *  - POST   /api/complaints
 *  - GET    /api/complaints
 *  - PATCH  /api/complaints/{ticket_id}/status
 *  - DELETE /api/complaints/clear
 *  - POST   /api/complaints/seed
 */

const DEPARTMENTS = [
  "Academics",
  "Examination",
  "Administration",
  "Hostel",
  "Library",
  "Accounts & Fees",
  "Placement & Training",
];

const STATUS_WORKFLOW = [
  "Open",
  "Assigned to Department",
  "In Progress",
  "Solved",
];

const STAGE_META = {
  "Open": { pct: 25, cls: "open" },
  "Assigned to Department": { pct: 50, cls: "assigned" },
  "In Progress": { pct: 75, cls: "in-progress" },
  "Solved": { pct: 100, cls: "solved" },
};

const state = {
  selectedLanguage: "English",
  speechCode: "en-IN",
  activeDepartment: "All Departments",
  activeStatus: "all",
  searchQuery: "",
  selectedFile: null,
  isRecording: false,
  recognition: null,
};

// DOM References
const el = {
  form: document.getElementById("grievanceForm"),
  langBtns: document.querySelectorAll(".lang-btn"),
  studentName: document.getElementById("studentName"),
  studentId: document.getElementById("studentId"),
  voiceBtn: document.getElementById("voiceBtn"),
  typeBtn: document.getElementById("typeBtn"),
  cameraBtn: document.getElementById("cameraBtn"),
  evidenceInput: document.getElementById("evidenceInput"),
  voiceStatus: document.getElementById("voiceStatus"),
  complaintText: document.getElementById("complaintText"),
  charCount: document.getElementById("charCount"),
  formError: document.getElementById("formError"),
  evidencePreviewBox: document.getElementById("evidencePreviewBox"),
  evidenceThumb: document.getElementById("evidenceThumb"),
  evidenceFileName: document.getElementById("evidenceFileName"),
  removeEvidenceBtn: document.getElementById("removeEvidenceBtn"),
  submitBtn: document.getElementById("submitBtn"),

  submissionResult: document.getElementById("submissionResult"),
  resTicketNo: document.getElementById("resTicketNo"),
  resLanguage: document.getElementById("resLanguage"),
  resDepartment: document.getElementById("resDepartment"),
  resUrgency: document.getElementById("resUrgency"),
  resUnit: document.getElementById("resUnit"),

  sampleChips: document.querySelectorAll(".sample-chip"),

  statTotal: document.getElementById("statTotal"),
  statInProgress: document.getElementById("statInProgress"),
  statHighUrgency: document.getElementById("statHighUrgency"),
  statSolved: document.getElementById("statSolved"),
  statSolvedRate: document.getElementById("statSolvedRate"),

  departmentChart: document.getElementById("departmentChart"),
  activeTotalBadge: document.getElementById("activeTotalBadge"),

  filterBtns: document.querySelectorAll(".filter-btn"),
  searchInput: document.getElementById("searchInput"),
  statusFilterSelect: document.getElementById("statusFilterSelect"),
  tableCountBadge: document.getElementById("tableCountBadge"),
  tableBody: document.getElementById("complaintsTableBody"),
  emptyState: document.getElementById("emptyState"),

  refreshBtn: document.getElementById("refreshBtn"),
  seedBtn: document.getElementById("seedBtn"),
  clearAllBtn: document.getElementById("clearAllBtn"),

  imageModal: document.getElementById("imageModal"),
  modalBackdrop: document.getElementById("modalBackdrop"),
  modalImage: document.getElementById("modalImage"),
  closeModalBtn: document.getElementById("closeModalBtn"),

  toast: document.getElementById("toast"),
};

let toastTimer = null;

function showToast(message, isError = false) {
  el.toast.textContent = message;
  el.toast.classList.toggle("error", isError);
  el.toast.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.toast.classList.add("hidden");
  }, 3600);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function setActiveInputMethod(btn) {
  [el.voiceBtn, el.typeBtn, el.cameraBtn].forEach((b) => b.classList.remove("active"));
  if (btn) btn.classList.add("active");
}

function updateCharCounter() {
  const len = el.complaintText.value.length;
  el.charCount.textContent = `${len} / 1500`;
}

// ---------- Language Selection ----------
function selectLanguage(langName) {
  el.langBtns.forEach((btn) => {
    const match = btn.dataset.lang === langName;
    btn.classList.toggle("active", match);
    btn.setAttribute("aria-pressed", String(match));
    if (match) {
      state.selectedLanguage = btn.dataset.lang;
      state.speechCode = btn.dataset.speech;
    }
  });
}

el.langBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    selectLanguage(btn.dataset.lang);
    if (state.isRecording && state.recognition) {
      state.recognition.stop();
    }
    el.voiceStatus.classList.remove("error");
    el.voiceStatus.textContent = `Language set to ${state.selectedLanguage}. Ready for voice or text input.`;
  });
});

// ---------- Voice Input (Web Speech API) ----------
function setupVoiceRecognition() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    el.voiceBtn.addEventListener("click", () => {
      el.voiceStatus.classList.add("error");
      el.voiceStatus.textContent = "Voice input requires a browser supporting Web Speech API (e.g., Chrome or Edge).";
      showToast("Voice recognition is not supported in this browser.", true);
    });
    return;
  }

  el.voiceBtn.addEventListener("click", () => {
    if (state.isRecording && state.recognition) {
      state.recognition.stop();
      return;
    }

    const recognition = new SpeechRecognition();
    recognition.lang = state.speechCode;
    recognition.interimResults = true;
    recognition.continuous = false;
    state.recognition = recognition;

    const baseText = el.complaintText.value.trim();

    recognition.onstart = () => {
      state.isRecording = true;
      setActiveInputMethod(el.voiceBtn);
      el.voiceBtn.classList.add("recording");
      el.voiceBtn.querySelector("span").textContent = "Listening...";
      el.voiceStatus.classList.remove("error");
      el.voiceStatus.textContent = `Listening in ${state.selectedLanguage}... Speak your complaint clearly.`;
      el.formError.textContent = "";
    };

    recognition.onresult = (event) => {
      let transcript = "";
      for (let i = 0; i < event.results.length; i += 1) {
        transcript += event.results[i][0].transcript;
      }
      el.complaintText.value = baseText ? `${baseText} ${transcript.trim()}` : transcript.trim();
      updateCharCounter();
    };

    recognition.onerror = (event) => {
      el.voiceStatus.classList.add("error");
      el.voiceStatus.textContent =
        event.error === "not-allowed"
          ? "Microphone permission denied. Please allow mic access in your browser."
          : `Voice capture issue: ${event.error}. You can also type below.`;
    };

    recognition.onend = () => {
      state.isRecording = false;
      el.voiceBtn.classList.remove("recording");
      el.voiceBtn.querySelector("span").textContent = "Tap to Speak";
      if (!el.voiceStatus.classList.contains("error")) {
        el.voiceStatus.textContent = el.complaintText.value.trim()
          ? "Voice captured. Review and click 'Submit & Route to Department'."
          : "Stopped listening.";
      }
      setActiveInputMethod(el.typeBtn);
    };

    try {
      recognition.start();
    } catch (err) {
      el.voiceStatus.classList.add("error");
      el.voiceStatus.textContent = "Unable to start microphone right now.";
    }
  });
}

// ---------- Write / Type & Camera Upload ----------
el.typeBtn.addEventListener("click", () => {
  setActiveInputMethod(el.typeBtn);
  el.complaintText.focus();
  el.voiceStatus.classList.remove("error");
  el.voiceStatus.textContent = "";
});

el.cameraBtn.addEventListener("click", () => {
  setActiveInputMethod(el.cameraBtn);
  el.evidenceInput.click();
});

el.evidenceInput.addEventListener("change", () => {
  const file = el.evidenceInput.files?.[0];
  if (!file) return;

  if (!file.type.startsWith("image/")) {
    showToast("Please select a valid image file (PNG, JPG, WEBP, GIF).", true);
    el.evidenceInput.value = "";
    return;
  }

  if (file.size > 5 * 1024 * 1024) {
    showToast("Image must be 5 MB or smaller.", true);
    el.evidenceInput.value = "";
    return;
  }

  state.selectedFile = file;
  el.evidenceFileName.textContent = file.name;
  const reader = new FileReader();
  reader.onload = (e) => {
    el.evidenceThumb.src = e.target.result;
    el.evidencePreviewBox.classList.remove("hidden");
  };
  reader.readAsDataURL(file);
  el.voiceStatus.classList.remove("error");
  el.voiceStatus.textContent = `Photo attached: ${file.name}`;
});

el.removeEvidenceBtn.addEventListener("click", () => {
  state.selectedFile = null;
  el.evidenceInput.value = "";
  el.evidenceThumb.src = "";
  el.evidencePreviewBox.classList.add("hidden");
  el.voiceStatus.textContent = "";
});

el.complaintText.addEventListener("input", () => {
  updateCharCounter();
  if (el.formError.textContent) el.formError.textContent = "";
});

// Quick Sample Chips
el.sampleChips.forEach((chip) => {
  chip.addEventListener("click", () => {
    selectLanguage(chip.dataset.lang);
    el.complaintText.value = chip.dataset.text;
    updateCharCounter();
    el.formError.textContent = "";
    el.complaintText.focus();
  });
});

// ---------- Submit Complaint ----------
el.form.addEventListener("submit", async (e) => {
  e.preventDefault();
  el.formError.textContent = "";

  const complaint = el.complaintText.value.trim();
  if (complaint.length < 5) {
    el.formError.textContent = "Please enter at least 5 characters describing the student complaint.";
    el.complaintText.focus();
    return;
  }

  el.submitBtn.disabled = true;
  el.submitBtn.querySelector("span").textContent = "Analyzing & Routing...";

  try {
    const formData = new FormData();
    formData.append("complaint", complaint);
    formData.append("language", state.selectedLanguage);
    formData.append("student_name", el.studentName.value.trim());
    formData.append("student_id", el.studentId.value.trim());
    if (state.selectedFile) {
      formData.append("evidence_image", state.selectedFile);
    }

    const res = await fetch("/api/complaints", {
      method: "POST",
      body: formData,
    });

    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || "Could not submit complaint.");
    }

    // Show submission receipt card
    const record = data.complaint;
    const pred = data.prediction || {};
    el.resTicketNo.textContent = record.ticket_no;
    el.resLanguage.textContent = record.language;
    el.resDepartment.textContent = record.department;
    el.resUrgency.textContent = record.urgency;
    el.resUrgency.className = `urgency-badge ${record.urgency.toLowerCase()}`;

    const confText =
      pred.department_confidence !== undefined
        ? ` (${pred.department_confidence}% ML confidence)`
        : "";
    el.resUnit.textContent = `${record.assigned_unit}${confText}`;
    el.submissionResult.classList.remove("hidden");

    // Reset form fields
    el.complaintText.value = "";
    updateCharCounter();
    state.selectedFile = null;
    el.evidenceInput.value = "";
    el.evidenceThumb.src = "";
    el.evidencePreviewBox.classList.add("hidden");
    el.voiceStatus.textContent = "";

    showToast(`Ticket ${record.ticket_no} routed to ${record.department}.`);
    await fetchAndRenderDashboard();
  } catch (err) {
    el.formError.textContent = err.message;
    showToast(err.message, true);
  } finally {
    el.submitBtn.disabled = false;
    el.submitBtn.querySelector("span").textContent = "Submit & Route to Department";
  }
});

// ---------- Render KPIs ----------
function renderStats(stats = {}) {
  const total = stats.total || 0;
  const inProgress = stats.in_progress_assigned || 0;
  const highUrgent = stats.high_urgency_active || 0;
  const solved = stats.solved || 0;

  el.statTotal.textContent = total;
  el.statInProgress.textContent = inProgress;
  el.statHighUrgency.textContent = highUrgent;
  el.statSolved.textContent = solved;

  const rate = total > 0 ? Math.round((solved / total) * 100) : 0;
  el.statSolvedRate.textContent = `${rate}% resolution rate`;
}

// ---------- Render Department Horizontal Bar Chart ----------
function renderDepartmentChart(departmentCounts = {}) {
  const counts = DEPARTMENTS.map((dept) => Number(departmentCounts[dept] || 0));
  const maxCount = Math.max(1, ...counts);
  const totalActive = counts.reduce((sum, n) => sum + n, 0);

  el.activeTotalBadge.textContent = `${totalActive} Active ${totalActive === 1 ? "Ticket" : "Tickets"}`;

  el.departmentChart.innerHTML = DEPARTMENTS.map((dept) => {
    const activeCount = Number(departmentCounts[dept] || 0);
    const pct = Math.round((activeCount / maxCount) * 100);
    const isSelected = state.activeDepartment === dept;
    return `
      <div class="chart-row" data-dept="${escapeHtml(dept)}" title="Click to filter ${escapeHtml(dept)} complaints">
        <span class="chart-dept-label">${escapeHtml(dept)}</span>
        <div class="chart-track">
          <div
            class="chart-fill ${activeCount > 0 ? "has-data" : ""} ${isSelected ? "active-filter" : ""}"
            style="width: ${pct}%"
          ></div>
        </div>
        <div class="chart-count-col">${activeCount} <span>active</span></div>
      </div>
    `;
  }).join("");

  // Clicking a chart bar filters the table to that department
  el.departmentChart.querySelectorAll(".chart-row").forEach((row) => {
    row.addEventListener("click", () => {
      const dept = row.dataset.dept;
      setDepartmentFilter(state.activeDepartment === dept ? "All Departments" : dept);
    });
  });
}

// ---------- Render Complaint Table ----------
function renderComplaintsTable(complaints = []) {
  el.tableCountBadge.textContent = `${complaints.length} ${complaints.length === 1 ? "ticket" : "tickets"}`;

  if (!complaints.length) {
    el.tableBody.innerHTML = "";
    el.emptyState.classList.remove("hidden");
    return;
  }

  el.emptyState.classList.add("hidden");

  el.tableBody.innerHTML = complaints
    .map((item) => {
      const stage = STAGE_META[item.status] || { pct: 25, cls: "open" };
      const urgencyCls = (item.urgency || "Medium").toLowerCase();
      const studentTag = [item.student_name, item.student_id].filter(Boolean).join(" · ");
      const optionsHtml = STATUS_WORKFLOW.map(
        (status) =>
          `<option value="${escapeHtml(status)}" ${item.status === status ? "selected" : ""}>${escapeHtml(status)}</option>`
      ).join("");

      return `
        <tr>
          <td>
            <span class="ticket-pill">${escapeHtml(item.ticket_no)}</span>
          </td>
          <td>
            <p class="complaint-desc">${escapeHtml(item.complaint)}</p>
            <div class="complaint-meta-tags">
              <span class="meta-tag lang-tag">${escapeHtml(item.language || "English")}</span>
              ${studentTag ? `<span class="meta-tag">${escapeHtml(studentTag)}</span>` : ""}
              ${
                item.evidence_image
                  ? `<button type="button" class="photo-link-btn" data-img="${escapeHtml(item.evidence_image)}" data-ticket="${escapeHtml(item.ticket_no)}">📷 View Photo</button>`
                  : ""
              }
            </div>
          </td>
          <td>
            <span class="dept-name">${escapeHtml(item.department)}</span>
            <span class="unit-name">${escapeHtml(item.assigned_unit)}</span>
          </td>
          <td>
            <span class="urgency-badge ${escapeHtml(urgencyCls)}">${escapeHtml(item.urgency)}</span>
          </td>
          <td class="stage-cell">
            <div class="stage-badge-row">
              <span class="stage-badge ${stage.cls}">${escapeHtml(item.status)}</span>
              <span class="stage-pct">${stage.pct}%</span>
            </div>
            <div class="progress-track">
              <div class="progress-fill ${stage.cls}" style="width: ${stage.pct}%"></div>
            </div>
            <div class="updated-time">Updated: ${escapeHtml(item.updated_at)}</div>
          </td>
          <td>
            <select
              class="status-select ${item.status === "Solved" ? "is-solved" : ""}"
              data-ticket="${escapeHtml(item.ticket_no)}"
              aria-label="Update status for ticket ${escapeHtml(item.ticket_no)}"
            >
              ${optionsHtml}
            </select>
          </td>
        </tr>
      `;
    })
    .join("");

  // Bind status dropdowns
  el.tableBody.querySelectorAll(".status-select").forEach((select) => {
    select.addEventListener("change", () => {
      updateTicketStatus(select.dataset.ticket, select.value);
    });
  });

  // Bind evidence photo preview buttons
  el.tableBody.querySelectorAll(".photo-link-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      openImageModal(btn.dataset.img, btn.dataset.ticket);
    });
  });
}

// ---------- API Actions ----------
async function fetchAndRenderDashboard() {
  const params = new URLSearchParams();
  if (state.activeDepartment && state.activeDepartment !== "All Departments") {
    params.set("department", state.activeDepartment);
  }
  if (state.activeStatus && state.activeStatus !== "all") {
    params.set("status", state.activeStatus);
  }
  if (state.searchQuery.trim()) {
    params.set("search", state.searchQuery.trim());
  }

  const queryString = params.toString();
  const url = queryString ? `/api/complaints?${queryString}` : "/api/complaints";

  try {
    const res = await fetch(url);
    if (!res.ok) throw new Error("Failed to load complaints from backend.");
    const data = await res.json();
    renderStats(data.stats);
    renderDepartmentChart(data.department_counts);
    renderComplaintsTable(data.complaints);
  } catch (err) {
    showToast(err.message, true);
  }
}

async function updateTicketStatus(ticketNo, newStatus) {
  try {
    const res = await fetch(`/api/complaints/${encodeURIComponent(ticketNo)}/status`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: newStatus }),
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || "Unable to update complaint status.");
    }
    showToast(`${ticketNo} updated to "${newStatus}".`);
    await fetchAndRenderDashboard();
  } catch (err) {
    showToast(err.message, true);
    await fetchAndRenderDashboard();
  }
}

function setDepartmentFilter(department) {
  state.activeDepartment = department;
  el.filterBtns.forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.dept === department);
  });
  fetchAndRenderDashboard();
}

el.filterBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    setDepartmentFilter(btn.dataset.dept);
  });
});

let searchDebounce = null;
el.searchInput.addEventListener("input", () => {
  clearTimeout(searchDebounce);
  searchDebounce = setTimeout(() => {
    state.searchQuery = el.searchInput.value;
    fetchAndRenderDashboard();
  }, 220);
});

el.statusFilterSelect.addEventListener("change", () => {
  state.activeStatus = el.statusFilterSelect.value;
  fetchAndRenderDashboard();
});

el.refreshBtn.addEventListener("click", () => {
  fetchAndRenderDashboard();
  showToast("Dashboard synced with SQLite database.");
});

el.seedBtn.addEventListener("click", async () => {
  try {
    const res = await fetch("/api/complaints/seed", { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Could not load sample records.");
    showToast(data.message);
    await fetchAndRenderDashboard();
  } catch (err) {
    showToast(err.message, true);
  }
});

el.clearAllBtn.addEventListener("click", async () => {
  const confirmed = window.confirm(
    "Are you sure you want to permanently clear all complaint records from the SQLite database?"
  );
  if (!confirmed) return;

  try {
    const res = await fetch("/api/complaints/clear", { method: "DELETE" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to clear complaints.");
    el.submissionResult.classList.add("hidden");
    showToast(data.message);
    await fetchAndRenderDashboard();
  } catch (err) {
    showToast(err.message, true);
  }
});

// ---------- Evidence Photo Modal ----------
function openImageModal(imageUrl, ticketNo) {
  document.getElementById("modalTitle").textContent = `Evidence Photo – ${ticketNo}`;
  el.modalImage.src = imageUrl;
  el.imageModal.classList.remove("hidden");
}

function closeImageModal() {
  el.imageModal.classList.add("hidden");
  el.modalImage.src = "";
}

el.closeModalBtn.addEventListener("click", closeImageModal);
el.modalBackdrop.addEventListener("click", closeImageModal);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !el.imageModal.classList.contains("hidden")) {
    closeImageModal();
  }
});

// ---------- Initialize ----------
setupVoiceRecognition();
updateCharCounter();
fetchAndRenderDashboard();
