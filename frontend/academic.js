(() => {
  const tokenKey = "smartcampus.accessToken";
  const navButtons = [...document.querySelectorAll(".nav-tab")];
  const loginForm = document.getElementById("loginForm");
  const registerForm = document.getElementById("registerForm");
  const registrationPanel = document.getElementById("registrationPanel");
  const grievanceView = document.getElementById("grievancesView");
  const academicShell = document.getElementById("academicShell");
  const content = document.getElementById("academicContent");
  const message = document.getElementById("academicMessage");
  let token = sessionStorage.getItem(tokenKey) || "";
  let user = null;
  let subjects = [];
  let accounts = [];
  let currentView = "grievances";

  const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);

  async function request(url, options = {}) {
    const headers = new Headers(options.headers || {});
    if (token) headers.set("Authorization", `Bearer ${token}`);
    if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    const response = await fetch(url, { ...options, headers });
    const type = response.headers.get("content-type") || "";
    const result = type.includes("application/json") ? await response.json() : null;
    if (!response.ok) {
      if (response.status === 401 && token) signOut(false);
      throw new Error(result?.detail || `Request failed (${response.status}).`);
    }
    return result;
  }

  function notify(text, isError = false) {
    message.textContent = text || "";
    message.classList.toggle("error", isError);
    if (window.showToast && text) window.showToast(text, isError);
  }

  function setIdentity(nextUser) {
    user = nextUser;
    const loginArea = document.getElementById("loginForm");
    const signedIn = document.getElementById("signedInState");
    loginArea.classList.toggle("hidden", Boolean(user));
    signedIn.classList.toggle("hidden", !user);
    document.getElementById("signedInLabel").textContent = user
      ? `${user.full_name} · ${user.role}` : "";
    document.querySelectorAll(".admin-only").forEach((item) => item.classList.toggle("hidden", user?.role !== "admin"));
    document.getElementById("registerToggle").classList.toggle("hidden", Boolean(user));
  }

  function signOut(showMessage = true) {
    sessionStorage.removeItem(tokenKey);
    token = "";
    setIdentity(null);
    if (currentView !== "grievances") showView("grievances");
    if (showMessage) notify("Signed out.");
  }

  function setActiveNav(view) {
    navButtons.forEach((button) => button.classList.toggle("active", button.dataset.view === view));
  }

  async function showView(view) {
    if (view !== "grievances" && !user) {
      notify("Sign in to access academic records.", true);
      document.getElementById("loginEmail").focus();
      return;
    }
    if (view === "users" && user?.role !== "admin") {
      notify("User Management is available to administrators only.", true);
      return;
    }
    currentView = view;
    setActiveNav(view);
    const isGrievances = view === "grievances";
    grievanceView.classList.toggle("hidden", !isGrievances);
    academicShell.classList.toggle("hidden", isGrievances);
    if (isGrievances) return;
    document.getElementById("academicTitle").textContent = ({
      dashboard: "Campus Dashboard",
      assignments: "Assignment Management",
      notes: "Study Notes",
      "question-papers": "Previous Year Question Papers",
      attendance: "Attendance Management",
      performance: "Academic Performance",
      users: "User Management",
    })[view] || "Academic Management";
    try {
      await loadView(view);
    } catch (error) {
      notify(error.message, true);
      content.innerHTML = `<div class="academic-panel empty-academic">${escapeHtml(error.message)}</div>`;
    }
  }

  async function loadSharedData() {
    const response = await request("/api/subjects");
    subjects = response.subjects || [];
    if (user?.role === "admin") {
      const result = await request("/api/users");
      accounts = result.users || [];
    }
  }

  function subjectOptions(selected = "") {
    return subjects.map((subject) => `<option value="${subject.id}" ${String(subject.id) === String(selected) ? "selected" : ""}>${escapeHtml(subject.code)} · ${escapeHtml(subject.name)} (Sem ${subject.semester})</option>`).join("");
  }

  function facultyOptions() {
    const faculty = accounts.filter((account) => account.role === "faculty");
    return `<option value="">Choose faculty</option>${faculty.map((account) => `<option value="${account.faculty_id || ""}">${escapeHtml(account.full_name)} · ${escapeHtml(account.department)}</option>`).join("")}`;
  }

  function panel(title, body, extra = "") {
    return `<section class="academic-panel ${extra}"><h3>${title}</h3>${body}</section>`;
  }

  function table(headers, rows, emptyText = "No records found.") {
    if (!rows.length) return `<div class="empty-academic">${escapeHtml(emptyText)}</div>`;
    return `<div class="academic-table-wrap"><table class="academic-table"><thead><tr>${headers.map((head) => `<th>${head}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
  }

  function chartRows(items, labelKey, valueKey, suffix = "") {
    const maximum = Math.max(1, ...items.map((item) => Number(item[valueKey]) || 0));
    if (!items.length) return `<div class="empty-academic">No data recorded yet.</div>`;
    return items.map((item) => {
      const value = Number(item[valueKey]) || 0;
      const width = Math.max(value ? 4 : 0, Math.round(value / maximum * 100));
      return `<div class="academic-chart-row"><span>${escapeHtml(item[labelKey])}</span><div class="academic-chart-track"><div class="academic-chart-fill" style="width:${width}%"></div></div><span class="academic-chart-value">${value}${suffix}</span></div>`;
    }).join("");
  }

  async function loadDashboard() {
    const data = await request("/api/academic/dashboard");
    const stats = data.stats || {};
    const values = [
      ["Total Students", stats.total_students], ["Total Faculty", stats.total_faculty],
      ["Total Assignments", stats.total_assignments], ["Pending Submissions", stats.pending_submissions],
      ["Average Attendance", `${stats.average_attendance || 0}%`], ["Study Materials", stats.total_study_materials],
      ["PYQ Papers", stats.total_question_papers], ["Active Grievances", stats.active_grievances],
    ];
    const kpis = `<div class="academic-kpis">${values.map(([label, value]) => `<div class="academic-kpi"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value ?? 0)}</strong></div>`).join("")}</div>`;
    const charts = `<div class="academic-charts">
      ${panel("Department-wise Student Distribution", chartRows(data.department_students || [], "department", "students"))}
      ${panel("Assignment Submission Status", chartRows(Object.entries(data.submission_statistics || {}).map(([status, count]) => ({ status, count })), "status", "count"))}
      ${panel("Attendance Overview", chartRows(data.attendance_overview || [], "subject_name", "percentage", "%"))}
      ${panel("Academic Performance", chartRows(data.academic_performance || [], "subject_name", "average_percent", "%"))}
      ${panel("Department-wise Grievances", chartRows(data.department_grievances || [], "department", "active", " active"))}
    </div>`;
    content.innerHTML = `${kpis}${charts}`;
  }

  async function loadAssignments() {
    await loadSharedData();
    const data = await request("/api/assignments");
    const facultyControls = user.role === "admin" ? `<label>Responsible faculty<select name="faculty_id" required>${facultyOptions()}</select></label>` : "";
    const uploadPanel = user.role !== "student" ? panel("Publish assignment", `<form class="academic-form" data-form="assignment">
      <label>Title<input name="title" required maxlength="180"></label>
      <label>Description<textarea name="description" maxlength="5000"></textarea></label>
      <label>Subject<select name="subject_id" required>${subjectOptions()}</select></label>
      <label>Semester<input name="semester" type="number" min="1" max="12" required></label>
      <label>Deadline<input name="deadline" type="datetime-local" required></label>
      <label>Instructions file (PDF, DOC, DOCX, ZIP)<input name="instructions" type="file" accept=".pdf,.doc,.docx,.zip"></label>
      ${facultyControls}<button class="btn-primary" type="submit">Publish assignment</button></form>`) : "";
    const rows = (data.assignments || []).map((item) => `<tr>
      <td><strong>${escapeHtml(item.title)}</strong><small>${escapeHtml(item.subject_code)} · ${escapeHtml(item.subject_name)}</small><small>${escapeHtml(item.description)}</small></td>
      <td>${escapeHtml(item.deadline)}<small>${escapeHtml(item.faculty_name || "")}</small></td>
      <td><span class="status-pill ${(item.submission_status || "pending").toLowerCase()}">${escapeHtml(item.submission_status || "")}</span>${item.marks != null ? `<small>${escapeHtml(item.marks)} marks</small>` : ""}${item.feedback ? `<small>${escapeHtml(item.feedback)}</small>` : ""}</td>
      <td><div class="academic-actions">${item.instructions_url ? `<button class="btn-small" data-download="${escapeHtml(item.instructions_url)}">Instructions</button>` : ""}
      ${user.role === "student" ? `<form class="inline-submit" data-form="submission" data-assignment="${item.id}"><input name="file" type="file" accept=".pdf,.doc,.docx,.zip" required aria-label="Select submission file"><button class="btn-small" type="submit">Submit</button></form>` : ""}
      ${user.role !== "student" ? `<button class="btn-small danger" data-delete="assignment" data-id="${item.id}">Delete</button>` : ""}</div></td></tr>`);
    const listPanel = panel("Available assignments", table(["Assignment", "Deadline", "My status", "Actions"], rows));
    let submissionsPanel = "";
    if (user.role !== "student") {
      const result = await request("/api/submissions");
      const submissionRows = (result.submissions || []).map((item) => `<tr><td>${escapeHtml(item.student_name)}<small>${escapeHtml(item.student_number)}</small></td><td>${escapeHtml(item.assignment_title)}<small>${escapeHtml(item.subject_name)}</small></td><td><span class="status-pill ${item.status.toLowerCase()}">${escapeHtml(item.status)}</span><small>${escapeHtml(item.submitted_at)}</small></td><td><div class="academic-actions"><button class="btn-small" data-download="${escapeHtml(item.download_url)}">Download</button><button class="btn-small" data-evaluate="${item.id}">Evaluate</button></div></td></tr>`);
      submissionsPanel = panel("Student submissions", table(["Student", "Assignment", "Status", "Review"], submissionRows));
    }
    content.innerHTML = `<div class="academic-layout"><div class="academic-column">${uploadPanel}</div><div class="academic-column">${listPanel}${submissionsPanel}</div></div>`;
  }

  async function loadNotes() {
    await loadSharedData();
    const data = await request("/api/notes");
    const facultyControls = user.role === "admin" ? `<label>Responsible faculty<select name="faculty_id" required>${facultyOptions()}</select></label>` : "";
    const uploadPanel = user.role !== "student" ? panel("Upload study notes", `<form class="academic-form" data-form="note">
      <label>Title<input name="title" required maxlength="180"></label><label>Description<textarea name="description"></textarea></label>
      <label>Subject<select name="subject_id" required>${subjectOptions()}</select></label><label>Semester<input name="semester" type="number" min="1" max="12" required></label>
      <label>Unit<input name="unit" type="number" min="1" required></label><label>Notes file (PDF or DOC)<input name="file" type="file" accept=".pdf,.doc" required></label>
      ${facultyControls}<button type="submit" class="btn-primary">Upload notes</button></form>`) : "";
    const filters = `<div class="academic-filter"><label>Subject<input id="notesSubject" type="search" placeholder="Search subject"></label><label>Semester<select id="notesSemester"><option value="">All semesters</option>${Array.from({ length: 12 }, (_, i) => `<option>${i + 1}</option>`).join("")}</select></label><label>Unit<input id="notesUnit" type="number" min="1" placeholder="Any unit"></label><button class="btn-small" data-action="filter-notes">Filter</button></div>`;
    const rows = (data.notes || []).map((item) => `<tr><td><strong>${escapeHtml(item.title)}</strong><small>${escapeHtml(item.description)}</small></td><td>${escapeHtml(item.subject_name)}<small>Semester ${item.semester} · Unit ${item.unit}</small></td><td>${escapeHtml(item.faculty_name)}<small>${escapeHtml(item.created_at)}</small></td><td><div class="academic-actions"><button class="btn-small" data-download="${escapeHtml(item.download_url)}">Download</button>${user.role !== "student" ? `<button class="btn-small" data-edit="note" data-id="${item.id}" data-title="${escapeHtml(item.title)}" data-description="${escapeHtml(item.description)}">Edit</button><button class="btn-small danger" data-delete="note" data-id="${item.id}">Delete</button>` : ""}</div></td></tr>`);
    content.innerHTML = `<div class="academic-layout"><div class="academic-column">${uploadPanel}</div><div class="academic-column">${panel("Notes library", `${filters}${table(["Resource", "Subject", "Uploaded by", "Actions"], rows)}`)}</div></div>`;
  }

  async function loadQuestionPapers() {
    await loadSharedData();
    const data = await request("/api/question-papers");
    const facultyControls = user.role === "admin" ? `<label>Responsible faculty<select name="faculty_id" required>${facultyOptions()}</select></label>` : "";
    const uploadPanel = user.role !== "student" ? panel("Upload question paper", `<form class="academic-form" data-form="question-paper">
      <label>Subject<select name="subject_id" required>${subjectOptions()}</select></label><label>Subject name<input name="subject_name" required maxlength="120"></label>
      <label>Semester<input name="semester" type="number" min="1" max="12" required></label><label>Examination year<input name="exam_year" type="number" min="1950" max="2200" required></label>
      <label>Examination type<select name="exam_type" required><option>Internal</option><option>Midterm</option><option>Semester End</option></select></label>
      <label>PDF question paper<input name="file" type="file" accept=".pdf" required></label>${facultyControls}<button type="submit" class="btn-primary">Upload paper</button></form>`) : "";
    const filters = `<div class="academic-filter"><label>Subject<input id="paperSubject" type="search" placeholder="Search subject"></label><label>Semester<select id="paperSemester"><option value="">All semesters</option>${Array.from({ length: 12 }, (_, i) => `<option>${i + 1}</option>`).join("")}</select></label><label>Exam year<input id="paperYear" type="number" placeholder="Any year"></label><button class="btn-small" data-action="filter-papers">Filter</button></div>`;
    const rows = (data.question_papers || []).map((item) => `<tr><td>${escapeHtml(item.subject_name)}<small>Semester ${item.semester} · ${escapeHtml(item.exam_type)}</small></td><td>${item.exam_year}</td><td>${escapeHtml(item.faculty_name)}<small>${escapeHtml(item.created_at)}</small></td><td><div class="academic-actions"><button class="btn-small" data-download="${escapeHtml(item.download_url)}">Preview / Download</button>${user.role !== "student" ? `<button class="btn-small" data-edit="paper" data-id="${item.id}" data-name="${escapeHtml(item.subject_name)}" data-year="${item.exam_year}" data-type="${escapeHtml(item.exam_type)}">Edit</button><button class="btn-small danger" data-delete="paper" data-id="${item.id}">Delete</button>` : ""}</div></td></tr>`);
    content.innerHTML = `<div class="academic-layout"><div class="academic-column">${uploadPanel}</div><div class="academic-column">${panel("Question paper archive", `${filters}${table(["Subject", "Year", "Uploaded by", "Actions"], rows)}`)}</div></div>`;
  }

  async function loadAttendance() {
    await loadSharedData();
    const summary = await request("/api/attendance/summary");
    const attendance = await request("/api/attendance");
    const form = user.role !== "student" ? panel("Mark attendance", `<form class="academic-form" data-form="attendance">
      <label>Subject<select name="subject_id" required>${subjectOptions()}</select></label><label>Student number<input name="student_number" required></label>
      <label>Date<input name="attendance_date" type="date" value="${new Date().toISOString().slice(0, 10)}" required></label>
      <label>Attendance<select name="status"><option>Present</option><option>Absent</option></select></label><button class="btn-primary" type="submit">Save attendance</button></form>`) : "";
    const summaryRows = (summary.summary || []).map((item) => `<tr><td>${escapeHtml(item.student_name)}<small>${escapeHtml(item.student_number)}</small></td><td>${escapeHtml(item.subject_name)}</td><td>${item.present}/${item.classes_held}</td><td><span class="status-pill ${item.below_threshold ? "absent" : "present"}">${item.percentage}%${item.below_threshold ? " · Below 75%" : ""}</span></td></tr>`);
    const attendanceRows = (attendance.attendance || []).map((item) => `<tr><td>${escapeHtml(item.attendance_date)}</td><td>${escapeHtml(item.student_name)}<small>${escapeHtml(item.student_number)}</small></td><td>${escapeHtml(item.subject_name)}</td><td><span class="status-pill ${item.status.toLowerCase()}">${escapeHtml(item.status)}</span></td></tr>`);
    content.innerHTML = `<div class="academic-layout"><div class="academic-column">${form}</div><div class="academic-column">${panel("Subject-wise attendance percentage", table(["Student", "Subject", "Present / Held", "Attendance"], summaryRows))}${panel("Attendance records", table(["Date", "Student", "Subject", "Status"], attendanceRows))}</div></div>`;
  }

  async function loadPerformance() {
    await loadSharedData();
    const [performance, marks] = await Promise.all([request("/api/performance"), request("/api/marks")]);
    const form = user.role !== "student" ? panel("Enter internal assessment marks", `<form class="academic-form" data-form="marks">
      <label>Subject<select name="subject_id" required>${subjectOptions()}</select></label><label>Student number<input name="student_number" required></label>
      <label>Assessment name<input name="assessment_name" required maxlength="120" placeholder="Internal Assessment 1"></label>
      <label>Score<input name="score" type="number" min="0" step="0.01" required></label><label>Maximum score<input name="max_score" type="number" min="0.01" step="0.01" value="25" required></label>
      <button type="submit" class="btn-primary">Save marks</button></form>`) : "";
    const progressRows = (performance.performance || []).map((item) => `<tr><td>${escapeHtml(item.student_name)}<small>${escapeHtml(item.student_number)}</small></td><td>${escapeHtml(item.subject_name)}</td><td>${item.assessment_count}</td><td>${item.average_percent}%</td><td>${item.completion_percent}%</td></tr>`);
    const markRows = (marks.marks || []).map((item) => `<tr><td>${escapeHtml(item.student_name)}<small>${escapeHtml(item.student_number)}</small></td><td>${escapeHtml(item.subject_name)}</td><td>${escapeHtml(item.assessment_name)}</td><td>${item.score} / ${item.max_score}</td><td>${escapeHtml(item.created_at)}</td></tr>`);
    content.innerHTML = `<div class="academic-layout"><div class="academic-column">${form}</div><div class="academic-column">${panel("Student progress", table(["Student", "Subject", "Assessments", "Average", "Assignment completion"], progressRows))}${panel("Assessment marks", table(["Student", "Subject", "Assessment", "Score", "Entered"], markRows))}</div></div>`;
  }

  async function loadUsers() {
    await loadSharedData();
    const users = accounts.map((item) => `<tr><td>${escapeHtml(item.full_name)}<small>${escapeHtml(item.email)}</small></td><td>${escapeHtml(item.role)}</td><td>${escapeHtml(item.student_number || "Faculty account")}</td><td>${escapeHtml(item.department)}${item.semester ? `<small>Semester ${item.semester}</small>` : ""}</td><td>${item.role === "admin" ? "Protected" : `<button class="btn-small ${item.active ? "danger" : ""}" data-user-active="${item.id}" data-active="${item.active ? "false" : "true"}">${item.active ? "Deactivate" : "Activate"}</button>`}</td></tr>`);
    const accountsPanel = panel("Create account", `<form class="academic-form" data-form="user">
      <label>Full name<input name="full_name" required></label><label>Email<input name="email" type="email" required></label>
      <label>Temporary password<input name="password" type="password" minlength="10" required></label>
      <label>Role<select name="role"><option value="student">Student</option><option value="faculty">Faculty</option><option value="admin">Admin</option></select></label>
      <label>Student number<input name="student_number"></label><label>Department<input name="department" required></label>
      <label>Semester (students)<input name="semester" type="number" min="1" max="12"></label>
      <button class="btn-primary" type="submit">Create account</button></form>`);
    const facultyIds = accounts.filter((item) => item.role === "faculty").map((item) => `<option value="${item.faculty_id || ""}">${escapeHtml(item.full_name)}</option>`).join("");
    const subjectPanel = panel("Manage subjects", `<form class="academic-form" data-form="subject">
      <label>Subject code<input name="code" required></label><label>Subject name<input name="name" required></label>
      <label>Department<input name="department" required></label><label>Semester<input name="semester" type="number" min="1" max="12" required></label>
      <label>Faculty<select name="faculty_id"><option value="">Unassigned</option>${facultyIds}</select></label><button type="submit" class="btn-primary">Add subject</button></form>
      <div class="academic-table-wrap">${table(["Code", "Subject", "Department", "Semester", "Faculty"], subjects.map((s) => `<tr><td>${escapeHtml(s.code)}</td><td>${escapeHtml(s.name)}</td><td>${escapeHtml(s.department)}</td><td>${s.semester}</td><td>${escapeHtml(s.faculty_name || "Unassigned")}<button class="btn-small danger" data-delete="subject" data-id="${s.id}">Delete</button></td></tr>`))}</div>`);
    content.innerHTML = `<div class="academic-layout"><div class="academic-column">${accountsPanel}${subjectPanel}</div><div class="academic-column">${panel("Campus accounts", table(["Account", "Role", "ID", "Department", "Access"], users))}</div></div>`;
  }

  async function loadView(view) {
    notify("");
    const loaders = {
      dashboard: loadDashboard, assignments: loadAssignments, notes: loadNotes,
      "question-papers": loadQuestionPapers, attendance: loadAttendance,
      performance: loadPerformance, users: loadUsers,
    };
    await loaders[view]?.();
  }

  function formDataObject(form) {
    return Object.fromEntries(new FormData(form).entries());
  }

  async function submitModuleForm(form) {
    const kind = form.dataset.form;
    const fields = formDataObject(form);
    let response;
    if (kind === "assignment" || kind === "note" || kind === "question-paper") {
      const payload = new FormData(form);
      for (const name of ["subject_id", "semester", "unit", "exam_year", "faculty_id"]) {
        if (payload.has(name) && payload.get(name) === "") payload.delete(name);
      }
      response = await request(`/api/${kind === "question-paper" ? "question-papers" : `${kind}s`}`, { method: "POST", body: payload });
    } else if (kind === "submission") {
      const payload = new FormData();
      payload.append("assignment_id", form.dataset.assignment);
      payload.append("file", form.elements.file.files[0]);
      response = await request("/api/submissions", { method: "POST", body: payload });
    } else if (kind === "attendance" || kind === "marks" || kind === "user" || kind === "subject") {
      for (const numeric of ["subject_id", "semester", "unit", "exam_year", "score", "max_score", "faculty_id"]) {
        if (fields[numeric] !== undefined && fields[numeric] !== "") fields[numeric] = Number(fields[numeric]);
      }
      if (fields.faculty_id === "") delete fields.faculty_id;
      if (kind === "user" && fields.semester === "") delete fields.semester;
      response = await request(`/api/${kind === "user" ? "users" : kind === "subject" ? "subjects" : kind}`, { method: "POST", body: JSON.stringify(fields) });
    }
    notify(response?.message || "Saved.");
    await loadView(currentView);
  }

  async function downloadFile(url) {
    const response = await fetch(url, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.detail || "Could not download file.");
    }
    const blobUrl = URL.createObjectURL(await response.blob());
    const anchor = document.createElement("a");
    anchor.href = blobUrl;
    anchor.download = decodeURIComponent(url.split("/").pop() || "download");
    anchor.click();
    URL.revokeObjectURL(blobUrl);
  }

  async function evaluateSubmission(id) {
    const marks = window.prompt("Marks (0 to 100):");
    if (marks === null) return;
    const feedback = window.prompt("Feedback for the student:") || "";
    await request(`/api/submissions/${id}/evaluate`, { method: "PATCH", body: JSON.stringify({ marks: Number(marks), feedback }) });
    notify("Submission evaluated.");
    await loadView("assignments");
  }

  async function editResource(kind, button) {
    if (kind === "note") {
      const title = window.prompt("Notes title:", button.dataset.title);
      if (title === null) return;
      const description = window.prompt("Description:", button.dataset.description || "");
      if (description === null) return;
      await request(`/api/notes/${button.dataset.id}`, { method: "PATCH", body: JSON.stringify({ title, description }) });
    } else {
      const subject_name = window.prompt("Subject name:", button.dataset.name);
      if (subject_name === null) return;
      const exam_year = Number(window.prompt("Examination year:", button.dataset.year));
      const exam_type = window.prompt("Examination type (Internal, Midterm, Semester End):", button.dataset.type);
      if (!exam_type) return;
      await request(`/api/question-papers/${button.dataset.id}`, { method: "PATCH", body: JSON.stringify({ subject_name, exam_year, exam_type }) });
    }
    notify("Resource updated.");
    await loadView(currentView);
  }

  async function handleAction(button) {
    if (button.dataset.download) return downloadFile(button.dataset.download);
    if (button.dataset.evaluate) return evaluateSubmission(button.dataset.evaluate);
    if (button.dataset.edit) return editResource(button.dataset.edit, button);
    if (button.dataset.userActive) {
      const active = button.dataset.active === "true";
      await request(`/api/users/${button.dataset.userActive}/active?active=${active}`, { method: "PATCH" });
      notify(`Account ${active ? "activated" : "deactivated"}.`);
      return loadView("users");
    }
    if (button.dataset.delete) {
      const routes = { assignment: "assignments", note: "notes", paper: "question-papers", subject: "subjects" };
      const kind = button.dataset.delete;
      if (!window.confirm(`Delete this ${kind.replace("-", " ")} and its linked records?`)) return;
      const result = await request(`/api/${routes[kind]}/${button.dataset.id}`, { method: "DELETE" });
      notify(result.message);
      return loadView(currentView);
    }
    if (button.dataset.action === "filter-notes") {
      const params = new URLSearchParams();
      for (const [id, key] of [["notesSubject", "subject"], ["notesSemester", "semester"], ["notesUnit", "unit"]]) {
        const value = document.getElementById(id).value;
        if (value) params.set(key, value);
      }
      const data = await request(`/api/notes?${params}`);
      const rows = (data.notes || []).map((item) => `<tr><td><strong>${escapeHtml(item.title)}</strong><small>${escapeHtml(item.description)}</small></td><td>${escapeHtml(item.subject_name)}<small>Semester ${item.semester} · Unit ${item.unit}</small></td><td>${escapeHtml(item.faculty_name)}<small>${escapeHtml(item.created_at)}</small></td><td><div class="academic-actions"><button class="btn-small" data-download="${escapeHtml(item.download_url)}">Download</button>${user.role !== "student" ? `<button class="btn-small" data-edit="note" data-id="${item.id}" data-title="${escapeHtml(item.title)}" data-description="${escapeHtml(item.description)}">Edit</button><button class="btn-small danger" data-delete="note" data-id="${item.id}">Delete</button>` : ""}</div></td></tr>`);
      const existing = content.querySelector(".academic-panel:last-child");
      existing.innerHTML = `<h3>Notes library</h3>${existing.querySelector(".academic-filter")?.outerHTML || ""}${table(["Resource", "Subject", "Uploaded by", "Actions"], rows)}`;
    }
    if (button.dataset.action === "filter-papers") {
      const params = new URLSearchParams();
      for (const [id, key] of [["paperSubject", "subject"], ["paperSemester", "semester"], ["paperYear", "exam_year"]]) {
        const value = document.getElementById(id).value;
        if (value) params.set(key, value);
      }
      const data = await request(`/api/question-papers?${params}`);
      const rows = (data.question_papers || []).map((item) => `<tr><td>${escapeHtml(item.subject_name)}<small>Semester ${item.semester} · ${escapeHtml(item.exam_type)}</small></td><td>${item.exam_year}</td><td>${escapeHtml(item.faculty_name)}<small>${escapeHtml(item.created_at)}</small></td><td><div class="academic-actions"><button class="btn-small" data-download="${escapeHtml(item.download_url)}">Preview / Download</button>${user.role !== "student" ? `<button class="btn-small" data-edit="paper" data-id="${item.id}" data-name="${escapeHtml(item.subject_name)}" data-year="${item.exam_year}" data-type="${escapeHtml(item.exam_type)}">Edit</button><button class="btn-small danger" data-delete="paper" data-id="${item.id}">Delete</button>` : ""}</div></td></tr>`);
      const existing = content.querySelector(".academic-panel:last-child");
      existing.innerHTML = `<h3>Question paper archive</h3>${existing.querySelector(".academic-filter")?.outerHTML || ""}${table(["Subject", "Year", "Uploaded by", "Actions"], rows)}`;
    }
  }

  navButtons.forEach((button) => button.addEventListener("click", () => showView(button.dataset.view)));
  loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      const result = await request("/api/login", { method: "POST", body: JSON.stringify({ email: loginForm.elements.loginEmail.value, password: loginForm.elements.loginPassword.value }) });
      token = result.access_token;
      sessionStorage.setItem(tokenKey, token);
      setIdentity(result.user);
      loginForm.reset();
      notify(`Signed in as ${result.user.role}.`);
      if (currentView !== "grievances") await showView(currentView);
    } catch (error) { notify(error.message, true); }
  });
  registerForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      const fields = formDataObject(registerForm);
      fields.semester = Number(fields.semester);
      const result = await request("/api/register", { method: "POST", body: JSON.stringify(fields) });
      registrationPanel.classList.add("hidden");
      document.getElementById("loginEmail").value = fields.email;
      notify(result.message);
      registerForm.reset();
    } catch (error) { notify(error.message, true); }
  });
  content.addEventListener("submit", async (event) => {
    const form = event.target.closest("form[data-form]");
    if (!form) return;
    event.preventDefault();
    try { await submitModuleForm(form); }
    catch (error) { notify(error.message, true); }
  });
  content.addEventListener("click", async (event) => {
    const button = event.target.closest("button");
    if (!button) return;
    try { await handleAction(button); }
    catch (error) { notify(error.message, true); }
  });
  document.getElementById("registerToggle").addEventListener("click", () => registrationPanel.classList.remove("hidden"));
  document.getElementById("cancelRegister").addEventListener("click", () => registrationPanel.classList.add("hidden"));
  document.getElementById("logoutBtn").addEventListener("click", () => signOut());
  document.getElementById("academicRefresh").addEventListener("click", async () => {
    try { await loadView(currentView); notify("Academic data refreshed."); }
    catch (error) { notify(error.message, true); }
  });

  setIdentity(null);
  setActiveNav("grievances");
  if (token) {
    request("/api/profile").then((result) => {
      setIdentity(result.user);
      if (currentView !== "grievances") showView(currentView);
    }).catch(() => signOut(false));
  }
})();