/* ===================== FinTract app (API-driven) ===================== */
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const inr = (n) => "₹" + Number(n).toLocaleString("en-IN", {maximumFractionDigits:2});
  const charts = {};
  const state = { user: null, plan: "balanced", risk: 3, filter: "All", ws: null, overview: null };

  /* ---------- theme ---------- */
  const glyph = name => `<svg class="glyph" aria-hidden="true"><use href="icons.svg#${name}"></use></svg>`;
  const escapeHTML = value => {
    const el = document.createElement("span");
    el.textContent = value;
    return el.innerHTML;
  };
  const cssVar = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();

  /* ---------- toast ---------- */
  const toast = (msg) => {
    const el = document.createElement("div");
    el.className = "toast"; el.innerHTML = msg;
    $("#toastWrap").appendChild(el);
    setTimeout(() => { el.style.opacity = "0"; el.style.transform = "translateX(30px)"; }, 3400);
    setTimeout(() => el.remove(), 3800);
  };

  /* ===================== AUTH ===================== */
  let signupMode = false;
  const authOverlay = $("#authOverlay");
  const showAuth = () => {
    if (!authOverlay.open) authOverlay.showModal();
    (signupMode ? $("#authName") : $("#authEmail")).focus();
  };
  const hideAuth = () => authOverlay.close();
  authOverlay.addEventListener("click", e => { if (e.target === authOverlay) hideAuth(); });
  let resendTimer;
  const emailInput = $("#authEmail");
  const emailHint = $("#emailHint");
  function validateAddress(show) {
    const value = emailInput.value.trim();
    const incomplete = !!value && (emailInput.validity.typeMismatch || !/^[^@\s]+@[^@\s.]+(?:\.[^@\s.]+)+$/.test(value));
    emailInput.setCustomValidity(incomplete ? emailHint.textContent : "");
    emailHint.hidden = !(show && incomplete);
    emailInput.setAttribute("aria-invalid", String(!emailHint.hidden));
  }
  emailInput.addEventListener("input", () => {
    validateAddress(!emailHint.hidden);
    $("#authError").classList.add("hidden");
  });
  emailInput.addEventListener("blur", () => validateAddress(true));
  emailInput.addEventListener("invalid", () => validateAddress(true));
  const codeInput = $("#inboxCode");
  const resend = $("#resendCode");
  function resetCheck() {
    clearInterval(resendTimer);
    $(".auth-card").classList.remove("checking-inbox");
    $("#inboxCheck").hidden = true;
    $("#hasAccount").hidden = true;
    validateAddress(false);
    codeInput.disabled = true;
    codeInput.value = "";
    $("#authError").classList.add("hidden");
  }
  function showCheck(wait) {
    resetCheck();
    $(".auth-card").classList.add("checking-inbox");
    $("#inboxCheck").hidden = false;
    codeInput.disabled = false;
    $("#authTitle").textContent = "Check your inbox";
    $("#hasAccount").hidden = !signupMode;
    const address = emailInput.value.trim();
    $("#authSub").textContent = signupMode
      ? "If " + address + " is new to FinTract, enter the six-digit code we sent there. It expires in 10 minutes."
      : "Enter the code sent to " + address + " to verify your email. It expires in 10 minutes.";
    const until = Date.now() + wait * 1000;
    const tick = () => {
      const left = Math.ceil((until - Date.now()) / 1000);
      resend.disabled = left > 0;
      resend.textContent = left > 0 ? "Resend in " + left + "s" : "Resend code";
      if (left <= 0) clearInterval(resendTimer);
    };
    resendTimer = setInterval(tick, 1000);
    tick();
    codeInput.focus();
  }
  authOverlay.addEventListener("close", () => {
    resetCheck();
    $("#authPassword").value = "";
  });
  const setAuthMode = (signup) => {
    resetCheck();
    signupMode = signup;
    $("#forgotPassword").hidden = signup;
    $("#authError").classList.add("hidden");
    $$(".signup-only").forEach((e) => e.classList.toggle("hidden", !signup));
    $("#authTitle").textContent = signup ? "Create your account" : "Welcome back";
    $("#authSub").textContent = signup
      ? "We’ll email you a six-digit code to verify your address."
      : "Log in with your registered email and password.";
    $("#authSubmit").textContent = signup ? "Create account" : "Log in";
    $("#authSwitchText").textContent = signup ? "Already have an account?" : "New to FinTract?";
    $("#authSwitch").textContent = signup ? "Log in" : "Create an account";
    $("#authPassword").autocomplete = signup ? "new-password" : "current-password";
  };
  $("#authSwitch").onclick = (e) => { e.preventDefault(); setAuthMode(!signupMode); };
  $("#codeLogin").onclick = event => {
    event.preventDefault();
    setAuthMode(false);
    $("#authPassword").value = "";
    $("#authPassword").focus();
  };
  $("#authClose").onclick = hideAuth;

  const authError = (msg) => { const el = $("#authError"); el.textContent = msg; el.classList.remove("hidden"); };

  $("#changeEmail").onclick = () => {
    setAuthMode(signupMode);
    $("#authEmail").focus();
  };
  resend.onclick = () => submitCredentials(true);
  $("#authForm").onsubmit = (e) => {
    e.preventDefault();
    validateAddress(true);
    if (!emailInput.reportValidity()) return;
    submitCredentials(false);
  };
  async function submitCredentials(resending) {
    const submit = $("#authSubmit");
    if (submit.disabled) return;
    submit.disabled = true;
    $("#changeEmail").disabled = true;
    emailInput.readOnly = true;
    $("#authError").classList.add("hidden");
    submit.textContent = resending ? "Sending…" : "Please wait…";
    const email = $("#authEmail").value.trim();
    const password = $("#authPassword").value;
    const verification_code = !resending && !codeInput.disabled ? codeInput.value : undefined;
    try {
      const user = signupMode
        ? await API.register({
            email, password, verification_code,
            full_name: $("#authName").value.trim(),
            monthly_income: Number($("#authIncome").value),
            risk_tolerance: +$("#authRisk").value || 3,
          })
        : await API.login(email, password, verification_code);
      if (user.verification_required) {
        if (authOverlay.open) showCheck(user.resend_after);
        return;
      }
      await launchApp(user);
    } catch (err) {
      authError(err.message?.startsWith("[")
        ? "Check your email address and password, then try again."
        : err.message || "Something went wrong");
      if (!codeInput.disabled) codeInput.select();
    } finally {
      submit.disabled = false;
      $("#changeEmail").disabled = false;
      emailInput.readOnly = false;
      submit.textContent = !codeInput.disabled ? "Verify and continue" : signupMode ? "Create account" : "Log in";
    }
  }

  const demoButtons = [$("#authDemo"), $("#watchDemo")];
  async function enterDemo(e) {
    if (API.isAuthed()) return bootFromToken();
    const button = e.currentTarget;
    button.querySelector(".press-wave")?.remove();
    const label = button.innerHTML;
    button.textContent = "Opening demo…";
    demoButtons.forEach(btn => btn.disabled = true);
    $("#authError").classList.add("hidden");
    try {
      let user;
      try {
        user = await API.login("demo@fintract.app", "demo1234");
      } catch (loginErr) {
        // Account doesn't exist yet — create it.
        const result = await API.register({ email: "demo@fintract.app", password: "demo1234", full_name: "Demo User", monthly_income: 95000, risk_tolerance: 3 });
        user = result;
      }
      if (!user) throw new Error("Unable to open the demo. Please try again.");
      await launchApp(user);
    } catch (err) {
      if (!authOverlay.open) { setAuthMode(false); showAuth(); }
      authError(err.message);
    } finally {
      button.innerHTML = label;
      demoButtons.forEach(btn => btn.disabled = false);
    }
  }
  demoButtons.forEach(button => button.onclick = enterDemo);
  for (const id of ["enterApp", "joinTop", "joinBottom"]) {
    $("#" + id).onclick = () => {
      if (API.isAuthed()) return bootFromToken();
      setAuthMode(id !== "enterApp");
      showAuth();
    };
  }

  async function bootFromToken() {
    try { const user = await API.me(); await launchApp(user); }
    catch { API.clearToken(); setAuthMode(false); showAuth(); }
  }

  function updateLanding() {
    const signedIn = API.isAuthed();
    $("#enterApp").textContent = signedIn ? "Dashboard" : "Log in";
    $("#enterApp").hidden = signedIn;
    $("#joinTop").hidden = signedIn;
    $("#watchDemo").innerHTML = (signedIn ? "Open dashboard" : "Explore demo") + glyph("arrow-right");
    $("#joinBottom").innerHTML = (signedIn ? "Open dashboard" : "Get started free") + glyph("arrow-right");
    window.scrollTo(0, 0);
  }

  $("#backHome").onclick = () => {
    toggleDrawer(false);
    updateLanding();
    $("#app").classList.add("hidden");
    $("#landing").classList.remove("hidden");
    Scenes.show("landing");
    if (state.ws) { state.ws.close(); state.ws = null; }
  };

  /* ===================== APP LAUNCH ===================== */
  async function launchApp(user) {
    state.user = user;
    $("#authPassword").value = "";
    state.risk = user.risk_tolerance || 3;
    hideAuth();
    $("#landing").classList.add("hidden");
    $("#app").classList.remove("hidden");
    Scenes.show($(".nav-item.active").dataset.view);
    window.scrollTo(0, 0);

    $("#today").textContent = new Date().toLocaleDateString("en-IN", { weekday:"long", day:"numeric", month:"long", year:"numeric" });
    $("#greeting").textContent = (user.full_name || user.email).trim().split(/[\s@]/)[0];
    // personalize sidebar
    const initials = (user.full_name || user.email).split(/[\s@.]/).filter(Boolean).slice(0, 2).map((s) => s[0].toUpperCase()).join("");
    $(".user-chip .avatar").textContent = initials || "U";
    $(".user-chip strong").textContent = user.full_name || user.email.split("@")[0];
    $(".user-chip span").textContent = user.email;

    earned=null;
    setupNav();
    drawRecent([]);
    connectRealtime();
    await Promise.all([loadOverview(), loadExpenses(), loadGoals(), syncBadges()]);
    initChat();
  }

  /* ---------- realtime ---------- */
  function connectRealtime() {
    if (state.ws) return;
    state.ws = API.connectWs((msg) => {
      if (msg.type === "notification") {
        toast(`<strong>${msg.title}</strong><br>${msg.body}`);
        $("#notifBtn").classList.add("has-new");
      } else if (msg.type === "expense_added") {
        loadOverview();
      }
    });
  }

  /* ---------- nav ---------- */
  const titles = { overview: "Overview", analytics: "Analytics", coach: "Money Coach", expenses: "Expenses", forecast: "Savings Forecast", invest: "Investments", budget: "Budget", simulator: "Simulator", networth: "Net Worth", subscriptions: "Subscriptions", goals: "Goals", planner: "Planner", lab: "Portfolio Lab", twin: "Financial Twin", achievements: "Achievements", reports: "Reports", assistant: "AI Assistant" };
  function toggleDrawer(open) {
    const sidebar = $("#sidebar");
    const restoreFocus = sidebar.classList.contains("open");
    sidebar.classList.toggle("open", open);
    $("#menuToggle").setAttribute("aria-expanded", String(open));
    $(".content").inert = open;
    if (open) $("#closeMenu").focus();
    else if (restoreFocus) $("#menuToggle").focus({ preventScroll: true });
  }
  let navSetup = false;
  function setupNav() {
    if (navSetup) return; navSetup = true;
    $$(".nav-item").forEach((btn) => btn.onclick = async () => {
      $$(".nav-item").forEach(b => {
        b.classList.remove("active");
        b.removeAttribute("aria-current");
      });
      btn.setAttribute("aria-current", "page");
      window.scrollTo({top: 0, behavior: "instant"});
      btn.classList.add("active");
      const v = btn.dataset.view;
      $$(".view").forEach((s) => s.classList.remove("active"));
      $("#view-" + v).classList.add("active");
      $("#viewTitle").textContent = titles[v];
      $("#app").classList.toggle("orbit-theme", v === "analytics");
      Scenes.show(v);
      if (v === "analytics" && state.overview) drawTrend(state.overview);
      toggleDrawer(false);
      if (v === "coach") await loadCoach();
      if (v === "forecast") await loadForecast();
      if (v === "invest") await loadInvest();
      if (v === "budget") await loadBudget();
      if (v === "simulator") await loadSimulator();
      if (v === "networth") await loadNetworth();
      if (v === "subscriptions") await loadSubscriptions();
      if (v === "reports") await loadReports();
      if (v === "planner") await loadPlanner();
      if (v === "lab") await loadLab();
      if (v === "twin") loadTwin();
      if (v === "achievements") await loadAchievements();
    });
    $("#menuToggle").onclick = () => toggleDrawer(true);
    $("#closeMenu").onclick = $("#drawerScrim").onclick = () => toggleDrawer(false);
    document.addEventListener("keydown", e => {
      if (e.key === "Escape" && $("#sidebar").classList.contains("open")) toggleDrawer(false);
    });
    matchMedia("(max-width: 960px)").addEventListener("change", () => toggleDrawer(false));
    $("#allTx").onclick = () => viewActivity();
    $("#categoryActivity").onclick = () => viewActivity(Scenes.category());
    $("#openAnalytics").onclick = () => $(".nav-item[data-view=analytics]").click();
    $("#quickAdd").onclick = () => {
      $(".nav-item[data-view=expenses]").click();
      $("#exDesc").focus({ preventScroll: true });
    };
    $("#openCoach").onclick = () => $(".nav-item[data-view=coach]").click();
    $("#notifBtn").onclick = async () => {
      const notifs = await API.notifications();
      $("#notifBtn").classList.remove("has-new");
      if (!notifs.length) return toast("No notifications yet");
      notifs.slice(0, 3).forEach((n, i) => setTimeout(() => toast(`<strong>${n.title}</strong><br>${n.body}`), i * 500));
    };
  }

  /* ===================== MONEY COACH ===================== */
  async function loadCoach() {
    const d = await API.coach();
    $("#coachHeadline").textContent = d.headline;
    $("#coachSummary").textContent = d.summary;
    $("#coachScore").textContent = d.score;
    $("#coachRing").style.setProperty("--score", d.score);
    $("#coachKpis").innerHTML = [
      { label: "Focus area", value: d.focus.label, note: `${d.focus.score}/100 today` },
      { label: "Monthly upside", value: inr(d.monthly_upside), note: "if you follow the plan" },
      { label: "Emergency target", value: inr(d.emergency.target), note: `${d.emergency.progress_pct}% funded` },
      { label: "Recommended transfer", value: inr(d.emergency.suggested_monthly_contribution), note: "per month" },
    ].map((k) => `<div class="kpi"><div class="k-label">${k.label}</div><div class="k-val coach-kpi-val">${k.value}</div><div class="k-delta up">${k.note}</div></div>`).join("");

    const done = JSON.parse(localStorage.getItem("ft-coach-done") || "{}");
    $("#coachActions").innerHTML = d.actions.map((action, index) => {
      const isDone = !!done[action.id];
      return `<button class="coach-action ${isDone ? "is-done" : ""}" data-action-id="${action.id}">
        <span class="coach-step">${isDone ? "" : index + 1}</span>
        <span class="coach-action-copy"><strong>${action.title}</strong><small>${action.why}</small></span>
        <span class="coach-impact">${action.label}</span>
      </button>`;
    }).join("");
    $$("#coachActions .coach-action").forEach((button, index) => {
      button.onclick = () => {
        const id = button.dataset.actionId;
        const next = JSON.parse(localStorage.getItem("ft-coach-done") || "{}");
        next[id] = !next[id];
        localStorage.setItem("ft-coach-done", JSON.stringify(next));
        button.classList.toggle("is-done", !!next[id]);
        button.querySelector(".coach-step").textContent = next[id] ? "" : index + 1;
        toast(next[id] ? "Action marked complete" : "Action moved back to your plan");
      };
    });

    const e = d.emergency;
    $("#coachEmergency").innerHTML = `<div class="coach-runway">
      <div class="row"><span>Current cover</span><strong>${inr(e.current)}</strong></div>
      <div class="coach-progress"><span style="width:${e.progress_pct}%"></span></div>
      <div class="row muted"><span>${e.progress_pct}% funded</span><span>${inr(Math.max(e.target - e.current, 0))} remaining</span></div>
      <p class="hint">At ${inr(e.suggested_monthly_contribution)}/month, your safety net becomes a real milestone instead of a vague intention.</p>
    </div>`;
    const goalButton = $("#createEmergencyGoal");
    goalButton.hidden = e.has_goal;
    goalButton.onclick = async () => {
      try {
        const emergency = await API.addGoal({
          name: "Emergency Fund",
          emoji: "🛡️",
          target_amount: e.target,
          saved_amount: e.current,
          monthly_contribution: e.suggested_monthly_contribution,
        });
        await Promise.all([renderGoals(),syncBadges(funded(emergency)?emergency:null)]);
        goalButton.hidden = true;
        toast("Emergency fund goal created");
      } catch (err) { toast(`${err.message}`); }
    };
  }

  /* ===================== OVERVIEW ===================== */
  async function loadOverview() {
    const d = await API.overview();
    state.overview = d;

    Scenes.update(d);
    const income = d.income.at(-1) || 0;
    const spent = d.spending.at(-1) || 0;
    const left = Number((income - spent).toFixed(2));
    $("#balanceTitle").textContent = !income ? "Spent in 30 days" : left < 0 ? "Over monthly income" : "Income left";
    $("#incomeLeft").textContent = inr(Math.abs(left));
    $("#studioIncome").textContent = inr(income);
    $("#studioOut").textContent = inr(spent);
    $("#savedPct").textContent = !income ? "No income set" : Math.abs(d.health.savings_rate) + (left < 0 ? "% above income" : "% of income left");
    $("#savedPct").classList.toggle("over",left < 0);

    // health
    const score = d.health.score;
    $("#healthScore").textContent = score;
    $(".ring.big").style.setProperty("--score", score);
    $$(".ring.mini").forEach((r) => r.style.setProperty("--score", r.dataset.score));
    $("#healthBreakdown").innerHTML = d.health.breakdown.map((b) => `<li><div class="row"><span>${b.label}</span><strong>${b.pct}</strong></div><div class="bar"><span style="width:${b.pct}%"></span></div></li>`).join("");

    $("#insightsList").innerHTML = d.insights.map((i) => `<li><span class="em">${glyph("sparkles")}</span><span>${i.text}</span></li>`).join("");
    renderHeatmap(d.heatmap);
    drawOverviewCharts(d);
  }

  function renderHeatmap(vals) {
    $("#heatmap").innerHTML = vals.map((v) => {
      const op = (0.12 + v * 0.88).toFixed(2);
      const c = v > 0.66 ? cssVar("--danger") : v > 0.33 ? cssVar("--primary") : cssVar("--accent");
      return `<div class="cell" title="intensity ${(v * 100).toFixed(0)}%" style="background:${c};opacity:${op}"></div>`;
    }).join("");
  }

  const gridColor = () => cssVar("--border");
  const tickColor = () => cssVar("--text-dim");
  function baseLineOpts() {
    return {
      responsive: true, maintainAspectRatio: true,
      plugins: { legend: { position: "bottom", labels: { color: tickColor(), usePointStyle: true, pointStyle: "circle", boxHeight: 7, boxWidth: 9, padding: 17 } } },
      scales: {
        x: { grid: { display: false }, ticks: { color: tickColor() } },
        y: { grid: { color: gridColor() }, ticks: { color: tickColor(), callback: (v) => "₹" + (v / 1000) + "k" } },
      },
    };
  }
  const destroy = (k) => { if (charts[k]) { charts[k].destroy(); charts[k] = null; } };

  function drawOverviewCharts(d) {
    destroy("incomeSpend");
    charts.incomeSpend = new Chart($("#chartIncomeSpend"), {
      type: "line",
      data: { labels: d.months, datasets: [
        { label: "Income", data: d.income, borderColor: cssVar("--accent"), backgroundColor: "rgba(231,194,142,.12)", fill: true, tension: .4, pointRadius: 3 },
        { label: "Spending", data: d.spending, borderColor: cssVar("--danger"), backgroundColor: "rgba(195,123,87,.12)", fill: true, tension: .4, pointRadius: 3 },
      ] },
      options: { ...baseLineOpts(), maintainAspectRatio: false },
    });

    if ($("#view-analytics").classList.contains("active")) drawTrend(d);
  }
  function drawTrend(d) {
    destroy("trend");
    const opts = baseLineOpts();
    opts.maintainAspectRatio = false;
    opts.plugins.legend.display = false;
    for (const axis of Object.values(opts.scales)) {
      axis.ticks.color = tickColor();
      axis.grid.color = gridColor();
    }
    charts.trend = new Chart($("#chartTrend"), {
      type: "bar",
      data: {labels:d.months, datasets:[{ label:"Spend", data:d.trend, backgroundColor:cssVar("--primary"), borderRadius:7, maxBarThickness:52 }]},
      options:opts
    });
  }

  /* Studio's short activity list always shows the latest entries across categories. */
  function drawRecent(rows) {
    const icons = { Food:"coffee", Shopping:"shopping-bag", Travel:"train-front", Bills:"lightbulb", Healthcare:"heart-pulse", Education:"graduation-cap", Entertainment:"gamepad-2", Investments:"banknote" };
    $("#recentList").innerHTML = rows.slice(0,3).map(t => {
      const date = new Date(t.spent_on + "T12:00:00").toLocaleDateString("en-IN",{day:"numeric",month:"short"});
      return `<div class="recent-tx"><span>${glyph(icons[t.category] || "receipt-text")}</span>
        <b>${escapeHTML(t.description)}</b><span>${escapeHTML(t.category)}</span>
        <time>${date}</time><strong>−${inr(t.amount)}</strong></div>`;
    }).join("") || '<p class="empty">Your first expense will appear here.</p>';
  }
  async function viewActivity(category = "All") {
    $("#searchTx").value = "";
    $(".nav-item[data-view=expenses]").click();
    const filter = $$("#catFilters .chip").find(btn => btn.dataset.cat === category);
    if (filter) filter.click();
    $("#searchTx").scrollIntoView({block:"center",behavior:"instant"});
    $("#searchTx").focus({preventScroll:true});
  }

  /* ===================== EXPENSES ===================== */
  async function loadExpenses() {
    await renderFilters();
    await renderTx();
    await renderAnomalies();
    setupExpenseForm();
  }

  async function renderFilters() {
    const cats = ["All", "Food", "Travel", "Shopping", "Bills", "Healthcare", "Entertainment", "Education", "Investments", "Others"];
    $("#catFilters").innerHTML = cats.map((c) => `<button class="chip ${c === state.filter ? "active" : ""}" data-cat="${c}">${c}</button>`).join("");
    $$("#catFilters .chip").forEach((b) => b.onclick = async () => {
      state.filter = b.dataset.cat;
      $$("#catFilters .chip").forEach((x) => x.classList.toggle("active", x.dataset.cat === state.filter));
      await renderTx();
    });
  }

  let transactions = [];
  let editId = null, requestNumber = 0, searchTimer;
  $("#editIncome").onclick = async () => {
    const input = prompt("Monthly income in INR", state.overview.income.at(-1));
    if (input === null) return;
    if (!/^\d+(\.\d{1,2})?$/.test(input.trim()) || !Number.isFinite(+input)) return toast("Enter a non-negative income");
    try {
      await API.updateMe({monthly_income: Number(input)});
      await loadOverview();
    } catch (err) { toast(escapeHTML(err.message)); }
  };
  $("#searchTx").addEventListener("input", () => {
    requestNumber++;
    $("#moreTx").hidden = true;
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => renderTx().catch(err => toast(escapeHTML(err.message))), 220);
  });
  $("#moreTx").onclick = () => renderTx(true).catch(err => toast(escapeHTML(err.message)));
  async function renderTx(append = false) {
    const seq = ++requestNumber;
    const data = await API.expenses(state.filter, $("#searchTx").value.trim(), append ? transactions.length : 0, 51);
    if (seq !== requestNumber) return;
    transactions = (append ? transactions : []).concat(data.slice(0, 50));
    $("#moreTx").hidden = data.length <= 50;
    drawTx();
    if (!append) drawRecent(await API.expenses("All", "", 0, 5));
  }
  function resetExpense() {
    editId = null;
    $("#addForm").reset();
    $("#cancelEdit").hidden = true;
    $("#addForm button[type=submit]").textContent = "Add";
    $("#nlpHint").textContent = "";
  }
  $("#cancelEdit").onclick = resetExpense;
  function drawTx() {
    const query = $("#searchTx").value.trim();
    const rows = transactions;
    $("#txBody").innerHTML = rows.length ? rows.map((t) => {
      const flags = [t.is_anomaly ? `<span title="Unusual amount" aria-label="Unusual amount">${glyph("triangle-alert")}</span>` : "",
        t.is_duplicate ? `<span title="Possible duplicate" aria-label="Possible duplicate">${glyph("copy")}</span>` : ""].join(" ");
      return `<tr><td>${t.spent_on}</td><td>${escapeHTML(t.description)} ${flags}</td><td><span class="cat-tag">${escapeHTML(t.category)}</span></td><td class="r">${inr(t.amount)}</td><td class="r"><button type="button" class="btn tx-edit" data-id="${t.id}">Edit</button> <button class="tx-del" data-id="${t.id}" title="Delete" aria-label="Delete">${glyph("trash-2")}</button></td></tr>`;
    }).join("") : `<tr><td colspan="5" class="empty">${query ? "No transactions match your search." : "No transactions in this category."}</td></tr>`;
    $$("#txBody .tx-edit").forEach(b => b.onclick = () => {
      const t = transactions.find(row => row.id === +b.dataset.id);
      editId = t.id;
      $("#exDesc").value = t.description;
      $("#exAmt").value = t.amount;
      $("#exCat").value = t.category;
      $("#exDate").value = t.spent_on;
      $("#cancelEdit").hidden = false;
      $("#addForm button[type=submit]").textContent = "Save changes";
      $("#nlpHint").textContent = "Editing transaction";
      $("#exDesc").focus();
    });
    $$("#txBody .tx-del").forEach((b) => b.onclick = async () => {
      await API.deleteExpense(+b.dataset.id);
      if (editId === +b.dataset.id) resetExpense();
      await Promise.all([renderTx(), renderAnomalies(), loadOverview(), syncBadges()]);
      toast("Transaction deleted");
    });
  }

  async function renderAnomalies() {
    const { anomalies } = await API.anomalies();
    $("#anomalyList").innerHTML = anomalies.length
      ? anomalies.map((a) => `<li class="${a.type === "dup" ? "dup" : ""}"><span>${glyph(a.type === "dup" ? "copy" : "triangle-alert")}</span><span>${a.text}</span></li>`).join("")
      : `<li class="empty" style="border:none;background:none">No anomalies detected — your spending looks consistent. </li>`;
  }

  let expenseFormReady = false;
  function setupExpenseForm() {
    if (expenseFormReady) return; expenseFormReady = true;
    $("#addForm").onsubmit = async (e) => {
      e.preventDefault();
      const submit = e.currentTarget.querySelector("button[type=submit]");
      if (submit.disabled) return;
      submit.disabled = true;
      const description = $("#exDesc").value.trim();
      const amount = +$("#exAmt").value;
      const catSel = $("#exCat").value;
      try {
        const body = {description, amount, category: catSel === "auto" ? null : catSel,
          spent_on: $("#exDate").value || null};
        if (editId) await API.editExpense(editId, body);
        else await API.addExpense(body);
        toast(editId ? "Changes saved" : "Expense added");
        resetExpense();
        await Promise.all([renderTx(), renderAnomalies(), loadOverview(), syncBadges()]);
      } catch (err) { toast(`${err.message}`); }
      finally { submit.disabled = false; }
    };

    let nlpTimer;
    $("#exDesc").oninput = (e) => {
      clearTimeout(nlpTimer);
      const v = e.target.value.trim();
      if (!v || $("#exCat").value !== "auto") { $("#nlpHint").textContent = ""; return; }
      nlpTimer = setTimeout(async () => {
        try {
          const prediction = await API.categorize(v);
          if ($("#exDesc").value.trim() === v && $("#exCat").value === "auto") {
            $("#nlpHint").innerHTML = `${glyph("tag")} Suggested category · <strong>${escapeHTML(prediction.category)}</strong>`;
          }
        }
        catch {}
      }, 350);
    };

    $("#exCat").onchange = () => $("#exDesc").dispatchEvent(new Event("input"));

    $$(".import-row label[for]").forEach(label => {
      label.onkeydown = event => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          label.click();
        }
      };
    });
    $("#csvInput").onchange = async (e) => {
      const file = e.target.files[0]; if (!file) return;
      try {
        const created = await API.importCsv(file);
        toast(`Imported <strong>${created.length}</strong> transactions`);
        await Promise.all([renderTx(), renderAnomalies(), loadOverview(), syncBadges()]);
      } catch (err) { toast(`Import failed: ${err.message}`); }
      e.target.value = "";
    };

    setupVoiceEntry();
    setupReceiptOcr();
  }

  /* ---------- voice expense entry (Web Speech API) ---------- */
  function setupVoiceEntry() {
    const btn = $("#voiceBtn");
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { btn.onclick = () => toast("Voice input needs Chrome/Edge"); return; }
    btn.onclick = () => {
      const rec = new SR();
      rec.lang = "en-IN"; rec.interimResults = false;
      btn.textContent = "Listening…";
      $("#smartHint").textContent = 'Say something like "450 rupees swiggy dinner"';
      rec.onresult = (ev) => {
        const text = ev.results[0][0].transcript;
        const m = text.match(/(\d[\d,]*(?:\.\d+)?)/);
        if (m) $("#exAmt").value = m[1].replace(/,/g, "");
        const desc = text.replace(/(\d[\d,]*(?:\.\d+)?)/, "").replace(/rupees?|rs\.?|₹/gi, "").trim();
        if (desc) { $("#exDesc").value = desc; $("#exDesc").dispatchEvent(new Event("input")); }
        $("#smartHint").textContent = `Heard: “${text}” — review & click Add`;
      };
      rec.onerror = (e) => { $("#smartHint").textContent = `Voice error: ${e.error}`; };
      rec.onend = () => { btn.innerHTML = glyph("mic") + " Voice entry"; };
      rec.start();
    };
  }

  /* ---------- OCR receipt scanning (Tesseract.js, lazy-loaded) ---------- */
  let tesseractLoading = null;
  function loadTesseract() {
    if (window.Tesseract) return Promise.resolve();
    if (!tesseractLoading) tesseractLoading = new Promise((res, rej) => {
      const s = document.createElement("script");
      s.src = "https://cdn.jsdelivr.net/npm/tesseract.js@5/dist/tesseract.min.js";
      s.onload = res; s.onerror = () => rej(new Error("Could not load OCR engine"));
      document.head.appendChild(s);
    });
    return tesseractLoading;
  }
  function setupReceiptOcr() {
    $("#receiptInput").onchange = async (e) => {
      const file = e.target.files[0]; if (!file) return;
      try {
        $("#smartHint").textContent = "Reading receipt… (first scan downloads the OCR engine)";
        await loadTesseract();
        const { data } = await Tesseract.recognize(file, "eng");
        const text = data.text || "";
        // Amount: prefer a line with total/amount, else the largest number found.
        let amount = null;
        const totalLine = text.split("\n").find((l) => /total|amount|grand/i.test(l) && /\d/.test(l));
        const nums = (totalLine || text).match(/\d[\d,]*(?:\.\d{1,2})?/g) || [];
        const parsed = nums.map((n) => parseFloat(n.replace(/,/g, ""))).filter((n) => n > 0 && n < 10000000);
        if (parsed.length) amount = totalLine ? parsed[parsed.length - 1] : Math.max(...parsed);
        const firstLine = text.split("\n").map((l) => l.trim()).find((l) => l.length > 2 && !/^\d/.test(l));
        if (amount) $("#exAmt").value = amount;
        if (firstLine) { $("#exDesc").value = firstLine.slice(0, 60); $("#exDesc").dispatchEvent(new Event("input")); }
        $("#smartHint").textContent = amount
          ? `Found ${inr(amount)}${firstLine ? ` at “${firstLine.slice(0, 30)}”` : ""} — review & click Add`
          : "Couldn't find an amount on that receipt — enter it manually.";
      } catch (err) { $("#smartHint").textContent = `OCR failed: ${err.message}`; }
      e.target.value = "";
    };
  }

  /* ===================== FORECAST ===================== */
  let forecastNavReady = false;
  async function loadForecast() {
    if (!forecastNavReady) {
      forecastNavReady = true;
      $$("#scenarioTabs .chip").forEach((b) => b.onclick = async () => {
        state.plan = b.dataset.plan;
        $$("#scenarioTabs .chip").forEach((x) => x.classList.toggle("active", x.dataset.plan === state.plan));
        await drawForecast();
      });
    }
    $$("#scenarioTabs .chip").forEach((x) => x.classList.toggle("active", x.dataset.plan === state.plan));
    await drawForecast();
    const { recommendations } = await API.recommendations();
    $("#recList").innerHTML = recommendations.map((r) => `<li><div class="rec-txt"><strong>${r.title}</strong><span>${r.why}</span></div><div class="rec-amt">${inr(r.save)}</div></li>`).join("");
  }

  async function drawForecast() {
    const p = await API.savings(state.plan);
    $("#forecastKpis").innerHTML = [
      { label: "Weekly savings", value: inr(p.weekly), note: "projected" },
      { label: "Monthly savings", value: inr(p.monthly), note: "projected" },
      { label: "Yearly savings", value: inr(p.yearly), note: "12-month" },
      { label: "Plan", value: state.plan[0].toUpperCase() + state.plan.slice(1), note: `${(p.growth * 100).toFixed(0)}% growth assumption` },
    ].map((k) => `<div class="kpi"><div class="k-label">${k.label}</div><div class="k-val">${k.value}</div><div class="k-delta up">${k.note}</div></div>`).join("");

    destroy("forecast");
    charts.forecast = new Chart($("#chartForecast"), {
      type: "line",
      data: { labels: p.labels, datasets: [
        { label: "Upper", data: p.upper, borderColor: "transparent", backgroundColor: "rgba(231,194,142,.10)", fill: "+1", pointRadius: 0, tension: .4 },
        { label: "Projected savings", data: p.projection, borderColor: cssVar("--primary"), fill: false, pointRadius: 2, tension: .4, borderWidth: 3 },
        { label: "Lower", data: p.lower, borderColor: "transparent", backgroundColor: "rgba(231,194,142,.10)", fill: "-1", pointRadius: 0, tension: .4 },
      ] },
      options: baseLineOpts(),
    });

    const cf = await API.cashflow();
    destroy("cashflow");
    charts.cashflow = new Chart($("#chartCashflow"), {
      type: "bar",
      data: { labels: cf.labels, datasets: [
        { label: "Inflow", data: cf.inflow, backgroundColor: cssVar("--accent"), borderRadius: 5 },
        { label: "Outflow", data: cf.outflow, backgroundColor: cssVar("--danger"), borderRadius: 5 },
      ] },
      options: baseLineOpts(),
    });
  }

  /* ===================== INVEST ===================== */
  const RISK_NAMES = { 1: "Very safe", 2: "Conservative", 3: "Balanced", 4: "Growth", 5: "Aggressive" };
  let investNavReady = false;
  async function loadInvest() {
    if (!investNavReady) {
      investNavReady = true;
      $("#riskSlider").value = state.risk;
      $("#riskSlider").oninput = async (e) => {
        state.risk = +e.target.value;
        $("#riskReadout").textContent = RISK_NAMES[state.risk];
        await drawInvest();
      };
    }
    $("#riskSlider").value = state.risk;
    $("#riskReadout").textContent = RISK_NAMES[state.risk];
    await drawInvest();
  }

  async function drawInvest() {
    const d = await API.invest(state.risk);
    $("#allocGrid").innerHTML = d.allocation.map((a, i) => {
      const color = Scenes.swatches[i % Scenes.swatches.length];
      return `<div class="alloc-item" style="border-left-color:${color}"><div class="a-name">${escapeHTML(a.name)}</div><div class="a-pct">${a.percent}%</div><div class="a-amt">${inr(a.monthly)}/mo</div></div>`;
    }).join("");

    const colors = d.allocation.map((_, i) => Scenes.swatches[i % Scenes.swatches.length]);
    destroy("allocation");
    charts.allocation = new Chart($("#chartAllocation"), {
      type: "polarArea",
      data: { labels: d.allocation.map((a) => a.name), datasets: [{ data: d.allocation.map((a) => a.percent), backgroundColor: colors }] },
      options: { plugins: { legend: { position: "right", labels: { color: tickColor(), boxWidth: 10, font: { size: 10 } } } }, scales: { r: { grid: { color: gridColor() }, ticks: { display: false } } }, responsive: true, maintainAspectRatio: true },
    });

    destroy("growth");
    charts.growth = new Chart($("#chartGrowth"), {
      type: "line",
      data: { labels: d.growth.labels, datasets: [{ label: `Projected @ ${d.growth.rate}%/yr`, data: d.growth.values, borderColor: cssVar("--primary-2"), backgroundColor: "rgba(231,194,142,.12)", fill: true, tension: .35, pointRadius: 2 }] },
      options: { ...baseLineOpts(), scales: { x: { grid: { display: false }, ticks: { color: tickColor() } }, y: { grid: { color: gridColor() }, ticks: { color: tickColor(), callback: (v) => "₹" + (v / 100000).toFixed(1) + "L" } } } },
    });
  }

  /* ===================== GOALS ===================== */
  let earned = null;
  let rewardQueue = Promise.resolve();
  function syncBadges(goal = null) {
    const owner = state.user;
    rewardQueue = rewardQueue.then(async () => {
      if(!owner || state.user !== owner) return;
      let unlocked = [];
      try {
        const data = await API.gamification();
        if(state.user !== owner) return;
        const badges = data.badges.filter(b=>b.earned);
        if (earned) unlocked = badges.filter(b=>!earned.has(b.name));
        earned = new Set(badges.map(b=>b.name));
        if ($("#view-achievements").classList.contains("active")) await loadAchievements(data);
      } catch { /* Goal confirmation remains available offline. */ }
      if(goal || unlocked.length) {
        document.dispatchEvent(new CustomEvent("fintract:award",{detail:{goal,badges:unlocked}}));
      }
    });
    return rewardQueue;
  }
  const funded = g => Math.round(g.saved_amount*100)>=Math.round(g.target_amount*100);
  const amountText = n => "₹"+Number(n).toLocaleString("en-IN",{maximumFractionDigits:2});
  const badgeIcons = {"First Steps":"receipt-text","Habit Builder":"chart-column","Goal Setter":"target",
    "Saver":"piggy-bank","Wealth Tracker":"landmark","Safety Net":"shield-check",
    "On a Streak":"trending-up","Debt Aware":"wallet","Goal Crusher":"award"};

  let savingGoal;
  const savingDialog = $("#savingDialog");
  function openSaving(g) {
    savingGoal=g;
    const left=(Math.round(g.target_amount*100)-Math.round(g.saved_amount*100))/100;
    $("#savingName").textContent=g.name;
    $("#savingSummary").textContent=amountText(left)+" left to reach "+amountText(g.target_amount)+".";
    $("#savingError").textContent="";
    $("#savingAmount").max=left;
    $("#savingAmount").value=g.monthly_contribution?Math.min(g.monthly_contribution,left):"";
    $("#remainingBtn").textContent="Use remaining "+amountText(left);
    $("#remainingBtn").onclick=()=>{ $("#savingAmount").value=left; $("#savingAmount").focus(); };
    savingDialog.showModal();
    $("#savingAmount").select();
  }
  $("#cancelSaving").onclick=()=>savingDialog.close();
  $("#savingForm").onsubmit=async e=>{
    e.preventDefault();
    const button=$("#confirmSaving");
    if (button.disabled || !savingGoal) return;
    button.disabled=true;
    try {
      const updated=await API.contributeGoal(savingGoal.id,+$("#savingAmount").value);
      savingDialog.close();
      if(!funded(updated))toast("Savings recorded");
      await Promise.all([renderGoals(),syncBadges(funded(updated)?updated:null)]);
      const next=$('#goalsGrid .goal[data-id="'+updated.id+'"]');
      if(next)next.focus({preventScroll:true});
    } catch (err) {
      if (savingDialog.open) $("#savingError").textContent=err.message;
      else toast("Refresh to see your latest balance.");
    } finally {button.disabled=false;}
  };

  async function loadGoals() {
    await renderGoals();
    if (!$("#goalForm").dataset.ready) {
      $("#goalForm").dataset.ready = "1";
      $("#goalForm").onsubmit = async (e) => {
        e.preventDefault();
        try {
          const created = await API.addGoal({
            name: $("#goalName").value.trim(),
            target_amount: +$("#goalTarget").value,
            saved_amount: +$("#goalSaved").value || 0,
            monthly_contribution: +$("#goalMonthly").value,
          });
          e.target.reset();
          await Promise.all([renderGoals(),syncBadges(funded(created)?created:null)]);
          if (!funded(created)) toast("Goal added");
        } catch (err) { toast(`${err.message}`); }
      };
    }
  }

  async function renderGoals() {
    const goals = await API.goals();
    $("#goalsGrid").innerHTML = goals.length ? goals.map(goalCard).join("") : `<div class="empty">No goals yet — add one above.</div>`;
    $$("#goalsGrid .g-record").forEach(btn=>btn.onclick=()=>openSaving(goals.find(g=>g.id===+btn.dataset.id)));
    $$("#goalsGrid .g-del").forEach((b) => b.onclick = async () => {
      await API.deleteGoal(+b.dataset.id);
      await Promise.all([renderGoals(),syncBadges()]);
      toast("Goal removed");
    });
  }

  function goalCard(g) {
    const complete=funded(g);
    const icon=complete?"circle-check":/emergency/i.test(g.name)?"shield-check":/travel|trip|vacation/i.test(g.name)?"train-front":/laptop|computer/i.test(g.name)?"computer":/home|house/i.test(g.name)?"home":"target";
    return `<div tabindex="-1" data-id="${g.id}" class="goal ${complete?"complete":""}">
      <button class="g-del" data-id="${g.id}" title="Delete" aria-label="Delete">${glyph("trash-2")}</button>
      <div class="g-top"><span class="g-emoji">${glyph(icon)}</span><h4>${escapeHTML(g.name)}</h4></div>
      <div class="g-meta"><span>${amountText(g.saved_amount)} saved</span><span>${amountText(g.target_amount)} goal</span></div>
      <div class="g-bar"><span style="width:${g.percent}%"></span></div>
      <div class="g-meta"><span>${complete?"100":Math.min(99.9,g.percent)}% funded</span><span>${complete?"":inr(g.monthly_contribution)+"/mo"}</span></div>
      <div class="g-eta">${complete?"You reached your target.":"Estimated finish · <strong>"+escapeHTML(g.eta)+"</strong>"}</div>
      ${complete?`<div class="g-finish">${glyph("award")} Fully funded</div>`:`<button type="button" class="g-record btn" data-id="${g.id}">${glyph("plus")} Record savings</button>`}
    </div>`;
  }

  /* ===================== BUDGET ===================== */
  async function loadBudget() {
    const b = await API.budget();
    $("#budgetKpis").innerHTML = [
      { label: "Monthly income", value: inr(b.monthly_income), note: "profile" },
      { label: "Current spend", value: inr(b.current_spend), note: `${b.months_analyzed} mo avg` },
      { label: "Recommended spend", value: inr(b.recommended_spend), note: "AI plan" },
      { label: "Projected savings", value: inr(b.projected_savings), note: "if followed" },
    ].map((k) => `<div class="kpi"><div class="k-label">${k.label}</div><div class="k-val">${k.value}</div><div class="k-delta up">${k.note}</div></div>`).join("");

    $("#budgetBody").innerHTML = b.categories.map((c) => {
      const cls = c.delta < 0 ? "down" : (c.delta > 0 ? "up" : "");
      const sign = c.delta > 0 ? "+" : "";
      return `<tr><td>${c.category}</td><td><span class="cat-tag">${c.bucket}</span></td><td class="r">${inr(c.current)}</td><td class="r">${inr(c.recommended)}</td><td class="r"><span class="k-delta ${cls}">${sign}${inr(c.delta)}</span></td></tr>`;
    }).join("");

    destroy("budgetSplit");
    charts.budgetSplit = new Chart($("#chartBudgetSplit"), {
      type: "bar",
      data: {
        labels: ["Needs", "Wants", "Savings"],
        datasets: [
          { label: "Target", data: [b.split.needs.target, b.split.wants.target, b.split.savings.target], backgroundColor: "#85766a", borderRadius: 5 },
          { label: "Current", data: [b.split.needs.current, b.split.wants.current, b.split.savings.projected], backgroundColor: cssVar("--primary"), borderRadius: 5 },
        ],
      },
      options: baseLineOpts(),
    });

    destroy("budgetBars");
    charts.budgetBars = new Chart($("#chartBudgetBars"), {
      type: "bar",
      data: {
        labels: b.categories.map((c) => c.category),
        datasets: [
          { label: "Current", data: b.categories.map((c) => c.current), backgroundColor: cssVar("--danger"), borderRadius: 4 },
          { label: "Recommended", data: b.categories.map((c) => c.recommended), backgroundColor: cssVar("--accent"), borderRadius: 4 },
        ],
      },
      options: baseLineOpts(),
    });
  }

  /* ===================== SIMULATOR ===================== */
  let simReady = false;
  async function loadSimulator() {
    if (!simReady) {
      simReady = true;
      $$(".sim-tabs .chip").forEach((b) => b.onclick = () => {
        $$(".sim-tabs .chip").forEach((x) => x.classList.toggle("active", x === b));
        const which = b.dataset.sim;
        $("#sim-savings").classList.toggle("hidden", which !== "savings");
        $("#sim-whatif").classList.toggle("hidden", which !== "whatif");
      });
      $("#simExtra").oninput = () => runSavingsSim();
      buildWhatIf();
    }
    // Build category sliders from current spend (overview categories).
    const d = state.overview || (await API.overview());
    const cats = (d.categories || []).slice(0, 6);
    $("#simSliders").innerHTML = cats.map((c) => `
      <div class="sim-row">
        <label>${c.name} <span class="muted">${inr(c.value)}</span></label>
        <input type="range" class="sim-slider" data-cat="${c.name}" min="0" max="50" value="0" />
        <span class="sim-pct" data-for="${c.name}">0%</span>
      </div>`).join("");
    $$(".sim-slider").forEach((s) => s.oninput = () => {
      $(`.sim-pct[data-for="${s.dataset.cat}"]`).textContent = s.value + "%";
      runSavingsSim();
    });
    await runSavingsSim();
  }

  async function runSavingsSim() {
    const adjustments = {};
    $$(".sim-slider").forEach((s) => { if (+s.value > 0) adjustments[s.dataset.cat] = +s.value; });
    const extra = +$("#simExtra").value || 0;
    const r = await API.simulateSavings({ adjustments, extra_investment: extra });
    $("#simResult").innerHTML = `
      <div class="sim-stat"><span>Base savings</span><strong>${inr(r.base_monthly_savings)}/mo</strong></div>
      <div class="sim-stat"><span>New savings</span><strong>${inr(r.new_monthly_savings)}/mo</strong></div>
      <div class="sim-stat hi"><span>Monthly gain</span><strong>+${inr(r.monthly_gain)}</strong></div>
      <div class="sim-stat"><span>Yearly gain</span><strong>+${inr(r.annual_gain)}</strong></div>`;
    destroy("simProjection");
    charts.simProjection = new Chart($("#chartSimProjection"), {
      type: "line",
      data: { labels: r.projection_5yr.map((p) => "Yr " + p.year), datasets: [{ label: "Balance @8%", data: r.projection_5yr.map((p) => p.balance), borderColor: cssVar("--primary"), backgroundColor: "rgba(231,194,142,.12)", fill: true, tension: .35, pointRadius: 3 }] },
      options: { ...baseLineOpts(), scales: { x: { grid: { display: false }, ticks: { color: tickColor() } }, y: { grid: { color: gridColor() }, ticks: { color: tickColor(), callback: (v) => "₹" + (v / 100000).toFixed(1) + "L" } } } },
    });
  }

  const WHATIF = [
    { scenario: "extra_savings", label: "Save ₹10,000 more/month", params: { amount: 10000 } },
    { scenario: "purchase", label: "Can I afford a ₹1,20,000 laptop?", params: { amount: 120000 } },
    { scenario: "salary_change", label: "Salary increases 20%", params: { percent: 20 } },
    { scenario: "loan_prepay", label: "Prepay a ₹3,00,000 loan", params: { balance: 300000, rate: 10, emi: 10000 } },
    { scenario: "inflation", label: "Inflation rises to 6%/yr", params: { rate: 6 } },
  ];
  function buildWhatIf() {
    $("#whatifButtons").innerHTML = WHATIF.map((w, i) => `<button class="chip whatif-btn" data-i="${i}">${w.label}</button>`).join("");
    $$("#whatifButtons .whatif-btn").forEach((b) => b.onclick = async () => {
      const w = WHATIF[+b.dataset.i];
      const r = await API.whatIf(w.scenario, w.params);
      $("#whatifResultCard").style.display = "block";
      $("#whatifTitle").textContent = r.headline || "Result";
      const rows = [];
      if (r.monthly_savings != null) rows.push(["Monthly savings", inr(r.monthly_savings)]);
      if (r.annual_savings != null) rows.push(["Annual savings", inr(r.annual_savings)]);
      if (r.new_income != null) rows.push(["New income", inr(r.new_income) + "/mo"]);
      if (r.months_to_afford != null) rows.push(["Months to afford", r.months_to_afford]);
      if (r.affordable != null) rows.push(["Affordable soon", r.affordable ? "Yes " : "Not yet "]);
      if (r.interest_saved != null) rows.push(["Interest saved", inr(r.interest_saved)]);
      if (r.spend_in_5yr != null) rows.push(["Spend in 5 yrs", inr(r.spend_in_5yr) + "/mo"]);
      $("#whatifResult").innerHTML = rows.map(([k, v]) => `<div class="sim-stat"><span>${k}</span><strong>${v}</strong></div>`).join("") + `<p class="muted" style="margin-top:8px">${r.summary || ""}</p>`;
      destroy("whatif");
      if (r.projection_5yr) {
        charts.whatif = new Chart($("#chartWhatIf"), {
          type: "line",
          data: { labels: r.projection_5yr.map((p) => "Yr " + p.year), datasets: [{ label: "Balance @8%", data: r.projection_5yr.map((p) => p.balance), borderColor: cssVar("--primary-2"), backgroundColor: "rgba(231,194,142,.12)", fill: true, tension: .35, pointRadius: 3 }] },
          options: { ...baseLineOpts(), scales: { x: { grid: { display: false }, ticks: { color: tickColor() } }, y: { grid: { color: gridColor() }, ticks: { color: tickColor(), callback: (v) => "₹" + (v / 100000).toFixed(1) + "L" } } } },
        });
      }
    });
  }

  /* ===================== NET WORTH ===================== */
  let networthReady = false;
  async function loadNetworth() {
    if (!networthReady) {
      networthReady = true;
      $("#assetForm").onsubmit = async (e) => {
        e.preventDefault();
        try {
          await API.addAsset({ name: $("#assetName").value.trim(), kind: $("#assetKind").value, value: +$("#assetValue").value });
          e.target.reset(); await Promise.all([loadNetworth(),loadOverview(),syncBadges()]); toast("Asset added");
        } catch (err) { toast(`${err.message}`); }
      };
      $("#liabForm").onsubmit = async (e) => {
        e.preventDefault();
        try {
          await API.addLiability({ name: $("#liabName").value.trim(), balance: +$("#liabBalance").value, monthly_payment: +$("#liabPay").value || 0 });
          e.target.reset(); await Promise.all([loadNetworth(),loadOverview(),syncBadges()]); toast("Liability added");
        } catch (err) { toast(`${err.message}`); }
      };
    }
    const d = await API.networth();
    $("#networthKpis").innerHTML = [
      { label: "Net worth", value: inr(d.net_worth), note: d.net_worth >= 0 ? "positive" : "negative", dir: d.net_worth >= 0 ? "up" : "down" },
      { label: "Total assets", value: inr(d.total_assets), note: `${d.assets.length} items`, dir: "up" },
      { label: "Total liabilities", value: inr(d.total_liabilities), note: `${d.liabilities.length} items`, dir: "down" },
      { label: "In 5 years", value: inr(d.projection[d.projection.length - 1].net_worth), note: "projected", dir: "up" },
    ].map((k) => `<div class="kpi"><div class="k-label">${k.label}</div><div class="k-val">${k.value}</div><div class="k-delta ${k.dir}">${k.note}</div></div>`).join("");

    $("#assetList").innerHTML = d.assets.map((a) => `<li><span>${escapeHTML(a.name)} <em class="muted">(${a.kind})</em></span><span>${inr(a.value)} <button type="button" class="btn tx-edit" data-id="${t.id}">Edit</button> <button class="tx-del" data-t="a" data-id="${a.id}" aria-label="Delete">${glyph("trash-2")}</button></span></li>`).join("") || `<li class="empty">No assets yet.</li>`;
    $("#liabList").innerHTML = d.liabilities.map((l) => `<li><span>${escapeHTML(l.name)} <em class="muted">(${l.kind})</em></span><span>${inr(l.balance)} <button type="button" class="btn tx-edit" data-id="${t.id}">Edit</button> <button class="tx-del" data-t="l" data-id="${l.id}" aria-label="Delete">${glyph("trash-2")}</button></span></li>`).join("") || `<li class="empty">No liabilities — debt free! </li>`;
    $$("#assetList .tx-del, #liabList .tx-del").forEach((b) => b.onclick = async () => {
      if (b.dataset.t === "a") await API.deleteAsset(+b.dataset.id); else await API.deleteLiability(+b.dataset.id);
      await Promise.all([loadNetworth(),loadOverview(),syncBadges()]);
    });

    destroy("networth");
    charts.networth = new Chart($("#chartNetworth"), {
      type: "doughnut",
      data: { labels: ["Assets", "Liabilities"], datasets: [{ data: [d.total_assets, d.total_liabilities], backgroundColor: [cssVar("--accent"), cssVar("--danger")], borderWidth: 0 }] },
      options: { plugins: { legend: { position: "bottom", labels: { color: tickColor(), boxWidth: 12 } } }, cutout: "60%", responsive: true, maintainAspectRatio: true },
    });
    destroy("networthProj");
    charts.networthProj = new Chart($("#chartNetworthProj"), {
      type: "line",
      data: { labels: d.projection.map((p) => "Yr " + p.year), datasets: [{ label: "Net worth", data: d.projection.map((p) => p.net_worth), borderColor: cssVar("--primary"), backgroundColor: "rgba(231,194,142,.12)", fill: true, tension: .35, pointRadius: 3 }] },
      options: { ...baseLineOpts(), scales: { x: { grid: { display: false }, ticks: { color: tickColor() } }, y: { grid: { color: gridColor() }, ticks: { color: tickColor(), callback: (v) => "₹" + (v / 100000).toFixed(1) + "L" } } } },
    });
  }

  /* ===================== SUBSCRIPTIONS ===================== */
  async function loadSubscriptions() {
    const d = await API.subscriptions();
    $("#subsKpis").innerHTML = [
      { label: "Subscriptions found", value: d.count, note: "recurring" },
      { label: "Monthly cost", value: inr(d.total_monthly), note: "estimated" },
      { label: "Yearly cost", value: inr(d.total_annual), note: "estimated" },
    ].map((k) => `<div class="kpi"><div class="k-label">${k.label}</div><div class="k-val">${k.value}</div><div class="k-delta up">${k.note}</div></div>`).join("");
    $("#subsBody").innerHTML = d.subscriptions.length ? d.subscriptions.map((s) => `<tr><td>${s.name}</td><td><span class="cat-tag">${s.category}</span></td><td>${s.cadence}</td><td class="r">${inr(s.amount)}</td><td class="r">${inr(s.monthly_cost)}</td><td class="r">${inr(s.annual_cost)}</td></tr>`).join("") : `<tr><td colspan="6" class="empty">No recurring payments detected yet.</td></tr>`;
  }

  /* ===================== REPORTS ===================== */
  let reportsReady = false;
  async function loadReports() {
    if (!reportsReady) {
      reportsReady = true;
      $("#dlPdf").onclick = () => downloadReport("pdf");
      $("#dlExcel").onclick = () => downloadReport("excel");
    }
    const r = await API.reportSummary();
    $("#reportPreview").innerHTML = `
      <div class="rep-grid">
        <div class="rep-stat"><span>Monthly income</span><strong>${inr(r.monthly_income)}</strong></div>
        <div class="rep-stat"><span>Spend (30 days)</span><strong>${inr(r.monthly_spend)}</strong></div>
        <div class="rep-stat"><span>Savings (30 days)</span><strong>${inr(r.monthly_savings)}</strong></div>
        <div class="rep-stat"><span>Savings rate (30 days)</span><strong>${r.savings_rate == null ? "N/A" : r.savings_rate + "%"}</strong></div>
        <div class="rep-stat"><span>Health score</span><strong>${r.health_score}/100</strong></div>
        <div class="rep-stat"><span>Subscriptions</span><strong>${r.subscriptions.count} · ${inr(r.subscriptions.total_monthly)}/mo</strong></div>
      </div>
      <h4 style="margin:14px 0 6px">Top categories (30 days)</h4>
      <ul class="rep-list">${r.categories.slice(0, 6).map((c) => `<li><span>${c.category}</span><strong>${inr(c.monthly)}</strong></li>`).join("")}</ul>
      <h4 style="margin:14px 0 6px">Recommendations</h4>
      <ul class="rep-list">${r.recommendations.map((x) => `<li><span>${x.title}</span><strong>${inr(x.save)}/mo</strong></li>`).join("")}</ul>`;
  }

  async function downloadReport(format) {
    try {
      toast(`Generating ${format.toUpperCase()}…`);
      const blob = await API.reportDownload(format);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `fintract-report.${format === "excel" ? "xlsx" : "pdf"}`;
      document.body.appendChild(a); a.click(); a.remove();
      URL.revokeObjectURL(url);
    } catch (err) { toast(`${err.message}`); }
  }

  /* ===================== PLANNER ===================== */
  async function loadPlanner() {
    const [em, ru, dv, su] = await Promise.all([API.emergency(), API.roundup(), API.diversification(), API.sustainability()]);

    $("#emergencyBody").innerHTML = `
      <div class="sim-stat"><span>Target (${em.months_cover} mo)</span><strong>${inr(em.target)}</strong></div>
      <div class="sim-stat"><span>Current</span><strong>${inr(em.current)}</strong></div>
      <div class="sim-stat hi"><span>Progress</span><strong>${em.progress_pct}%</strong></div>
      <div class="sim-stat"><span>Suggested/mo</span><strong>${inr(em.suggested_monthly_contribution)}</strong></div>
      <div class="g-bar" style="margin-top:10px"><span style="width:${em.progress_pct}%"></span></div>
      <p class="muted" style="margin-top:8px">${em.summary}</p>`;

    $("#roundupBody").innerHTML = `
      <div class="sim-stat"><span>Saved so far</span><strong>${inr(ru.total_roundups)}</strong></div>
      <div class="sim-stat"><span>Monthly avg</span><strong>${inr(ru.monthly_average)}</strong></div>
      <div class="sim-stat hi"><span>Yearly estimate</span><strong>${inr(ru.yearly_estimate)}</strong></div>
      <div class="sim-stat"><span>5-year estimate</span><strong>${inr(ru.five_year_estimate)}</strong></div>
      <p class="muted" style="margin-top:8px">${ru.summary}</p>`;

    destroy("diversify");
    if (dv.allocation.length) {
      charts.diversify = new Chart($("#chartDiversify"), {
        type: "doughnut",
        data: { labels: dv.allocation.map((a) => a.kind), datasets: [{ data: dv.allocation.map((a) => a.value), backgroundColor: Scenes.swatches, borderWidth: 0 }] },
        options: { plugins: { legend: { position: "bottom", labels: { color: tickColor(), boxWidth: 10, font: { size: 10 } } } }, cutout: "60%", responsive: true, maintainAspectRatio: true },
      });
    }
    const dvItems = [
      ...(dv.score != null ? [`Diversification score: <strong>${dv.score}/100</strong>`] : []),
      ...dv.warnings.map((w) => `${w}`),
      ...dv.suggestions.map((s) => `${s}`),
    ];
    $("#diversifyList").innerHTML = dvItems.map((t) => `<li><span>${t}</span></li>`).join("");

    $("#carbonKpis").innerHTML = `
      <div class="sim-stat"><span>Monthly footprint</span><strong>${su.monthly_kg_co2} kg CO₂e</strong></div>
      <div class="sim-stat"><span>Yearly footprint</span><strong>${su.yearly_kg_co2} kg CO₂e</strong></div>
      <div class="sim-stat hi"><span>Trees to offset/yr</span><strong>${su.trees_equivalent_per_year}</strong></div>`;
    $("#carbonList").innerHTML = su.by_category.length
      ? su.by_category.slice(0, 5).map((r) => `<li><span>${r.category}: <strong>${r.monthly_kg_co2} kg/mo</strong>${r.tip ? ` — ${r.tip}` : ""}</span></li>`).join("")
      : `<li><span>${su.summary}</span></li>`;
  }

  /* ===================== PORTFOLIO LAB ===================== */
  const QUIZ = [
    ["If your portfolio dropped 20% in a month, you would…", ["Sell everything", "Sell some", "Do nothing", "Buy a little more", "Buy a lot more"]],
    ["Your investment horizon is…", ["< 1 year", "1–3 years", "3–5 years", "5–10 years", "10+ years"]],
    ["How stable is your income?", ["Very unstable", "Somewhat unstable", "Average", "Stable", "Very stable"]],
    ["What matters more to you?", ["Never losing money", "Mostly safety", "A balance", "Mostly growth", "Maximum growth"]],
    ["Your experience with investing?", ["None", "Beginner", "Some experience", "Experienced", "Expert"]],
  ];
  let labReady = false;
  async function loadLab() {
    if (!labReady) {
      labReady = true;
      $("#mcForm").onsubmit = async (e) => { e.preventDefault(); await runMonteCarlo(); };
      $("#quizBody").innerHTML = QUIZ.map(([q, opts], qi) => `
        <div class="quiz-q"><strong>${qi + 1}. ${q}</strong>
          <div class="filters">${opts.map((o, oi) => `<button type="button" class="chip quiz-opt" data-q="${qi}" data-v="${oi + 1}">${o}</button>`).join("")}</div>
        </div>`).join("");
      $$(".quiz-opt").forEach((b) => b.onclick = () => {
        $$(`.quiz-opt[data-q="${b.dataset.q}"]`).forEach((x) => x.classList.toggle("active", x === b));
      });
      $("#quizSubmit").onclick = async () => {
        const answers = QUIZ.map((_, qi) => { const sel = $(`.quiz-opt.active[data-q="${qi}"]`); return sel ? +sel.dataset.v : 0; });
        if (answers.some((a) => !a)) return toast("Answer all 5 questions first");
        const r = await API.riskQuiz(answers);
        state.risk = r.risk_tolerance;
        $("#mcRisk").value = r.risk_tolerance;
        $("#quizResult").innerHTML = `${r.summary}`;
        toast(`Risk profile set: <strong>${r.profile}</strong>`);
        await runMonteCarlo();
      };
    }
    $("#mcRisk").value = state.risk;
    await runMonteCarlo();
  }

  async function runMonteCarlo() {
    const r = await API.monteCarlo({ monthly_investment: +$("#mcMonthly").value || 0, years: +$("#mcYears").value || 10, risk: +$("#mcRisk").value || 3 });
    $("#mcResult").innerHTML = `
      <div class="sim-stat"><span>Total invested</span><strong>${inr(r.total_invested)}</strong></div>
      <div class="sim-stat hi"><span>Median outcome</span><strong>${inr(r.final_median)}</strong></div>
      <div class="sim-stat"><span>In today's money</span><strong>${inr(r.final_median_real)}</strong></div>
      <div class="sim-stat"><span>Beats inflation in</span><strong>${r.prob_beating_inflation}% of runs</strong></div>`;
    destroy("montecarlo");
    charts.montecarlo = new Chart($("#chartMonteCarlo"), {
      type: "line",
      data: { labels: r.yearly.map((y) => "Yr " + y.year), datasets: [
        { label: "Optimistic (90th pct)", data: r.yearly.map((y) => y.optimistic), borderColor: "transparent", backgroundColor: "rgba(231,194,142,.10)", fill: "+1", pointRadius: 0, tension: .35 },
        { label: "Median", data: r.yearly.map((y) => y.median), borderColor: cssVar("--primary"), borderWidth: 3, fill: false, pointRadius: 2, tension: .35 },
        { label: "Pessimistic (10th pct)", data: r.yearly.map((y) => y.pessimistic), borderColor: "transparent", backgroundColor: "rgba(231,194,142,.10)", fill: "-1", pointRadius: 0, tension: .35 },
        { label: "Median (inflation-adj.)", data: r.yearly.map((y) => y.median_inflation_adjusted), borderColor: cssVar("--warning") || "#d1ad77", borderDash: [6, 4], fill: false, pointRadius: 0, tension: .35 },
      ] },
      options: { ...baseLineOpts(), scales: { x: { grid: { display: false }, ticks: { color: tickColor() } }, y: { grid: { color: gridColor() }, ticks: { color: tickColor(), callback: (v) => "₹" + (v / 100000).toFixed(1) + "L" } } } },
    });
  }

  /* ===================== FINANCIAL TWIN ===================== */
  const TWIN = [
    { scenario: "buy_car", label: "Buy a ₹8,00,000 car", params: { price: 800000 } },
    { scenario: "home_loan", label: "₹50L home on a 20-yr loan", params: { price: 5000000, years: 20 } },
    { scenario: "rent_vs_buy", label: "Rent ₹20,000/mo vs buy ₹50L", params: { price: 5000000, rent: 20000 } },
    { scenario: "job_loss", label: "What if I lose my job?", params: {} },
    { scenario: "salary_change", label: "Salary increases 20%", params: { percent: 20 } },
    { scenario: "marriage", label: "Getting married", params: { spend_increase_pct: 40 } },
    { scenario: "start_business", label: "Start a ₹5L business", params: { capital: 500000 } },
  ];
  let twinReady = false;
  function loadTwin() {
    if (twinReady) return; twinReady = true;
    $("#twinButtons").innerHTML = TWIN.map((t, i) => `<button class="chip whatif-btn" data-i="${i}">${t.label}</button>`).join("");
    $$("#twinButtons .whatif-btn").forEach((b) => b.onclick = async () => {
      const t = TWIN[+b.dataset.i];
      const r = await API.twin(t.scenario, t.params);
      $("#twinResultCard").style.display = "block";
      $("#twinTitle").textContent = r.headline || "Result";
      const skip = new Set(["headline", "summary", "verdict"]);
      const label = (k) => k.replace(/_/g, " ").replace(/\bpct\b/i, "%").replace(/^./, (c) => c.toUpperCase());
      const rows = Object.entries(r).filter(([k, v]) => !skip.has(k) && v !== null && typeof v !== "object")
        .map(([k, v]) => [label(k), typeof v === "number" && !/pct|months|runway/i.test(k) ? inr(v) : (typeof v === "boolean" ? (v ? "Yes " : "No ") : v)]);
      $("#twinResult").innerHTML =
        rows.map(([k, v]) => `<div class="sim-stat"><span>${k}</span><strong>${v}</strong></div>`).join("") +
        (r.verdict ? `<div class="sim-stat hi"><span>Verdict</span><strong>${r.verdict}</strong></div>` : "") +
        `<p class="muted" style="margin-top:8px">${r.summary || ""}</p>`;
    });
  }

  /* ===================== ACHIEVEMENTS ===================== */
  async function loadAchievements(snapshot) {
    const g = snapshot || await API.gamification();
    $("#gameKpis").innerHTML = [
      { label: "Level", value: `${g.level} · ${g.level_name}`, note: "current level", dir: "up" },
      { label: "Points", value: g.points, note: "earned", dir: "up" },
      { label: "Saving streak", value: `${g.saving_streak_months} mo`, note: "spending under income", dir: "up" },
      { label: "Badges", value: `${g.badges_earned}/${g.badges.length}`, note: "unlocked", dir: "up" },
    ].map((k) => `<div class="kpi"><div class="k-label">${k.label}</div><div class="k-val">${k.value}</div><div class="k-delta ${k.dir}">${k.note}</div></div>`).join("");
    $("#badgeCount").textContent = `${g.badges_earned} of ${g.badges.length} earned`;
    $("#badgeGrid").innerHTML = g.badges.map((b) => `
      <div class="badge-card ${b.earned ? "earned" : "locked"}">
        <span class="badge-icon">${glyph(b.earned?(badgeIcons[b.name] || "award"):"lock")}</span>
        <strong>${escapeHTML(b.name)}</strong><span class="muted">${escapeHTML(b.desc)}</span>
      </div>`).join("");
    const ch = g.weekly_challenge;
    $("#challengeBody").innerHTML = `
      <div class="sim-stat"><span>${ch.name}</span><strong>${ch.on_track ? "On track " : "Over budget "}</strong></div>
      <div class="sim-stat"><span>This week</span><strong>${inr(ch.this_week)}</strong></div>
      <div class="sim-stat"><span>Last week</span><strong>${inr(ch.last_week)}</strong></div>`;
  }

  /* ===================== CHAT ===================== */
  let chatReady = false;
  function initChat() {
    if (chatReady) return; chatReady = true;
    const suggestions = ["Where did I spend the most this month?", "How can I save ₹5,000 next month?", "Can I afford a ₹50,000 purchase?", "Suggest an investment plan based on my finances."];
    $("#chatSuggestions").innerHTML = suggestions.map((s) => `<button class="chip" type="button">${s}</button>`).join("");
    $$("#chatSuggestions .chip").forEach((b) => b.onclick = () => { $("#chatText").value = b.textContent; sendChat(); });
    if (!$("#chatLog").childElementCount)
      pushMsg("bot", "Hi! I'm your FinTract assistant, ready to answer questions about your spending. Ask me anything or tap a suggestion.");
    $("#chatForm").onsubmit = (e) => { e.preventDefault(); sendChat(); };
  }
  function pushMsg(who, html) {
    const el = document.createElement("div"); el.className = "msg " + who; el.innerHTML = html;
    $("#chatLog").appendChild(el); $("#chatLog").scrollTop = $("#chatLog").scrollHeight; return el;
  }
  async function sendChat() {
    const t = $("#chatText").value.trim(); if (!t) return;
    pushMsg("user", t.replace(/</g, "&lt;")); $("#chatText").value = "";
    const typing = pushMsg("bot", `<span class="typing"><span></span><span></span><span></span></span>`);
    try { const r = await API.chat(t); typing.innerHTML = r.reply; }
    catch (err) { typing.innerHTML = `${err.message}`; }
    $("#chatLog").scrollTop = $("#chatLog").scrollHeight;
  }
  $("#logoutBtn").onclick = async () => {
    const previous = API.getToken();
    $("#logoutBtn").disabled = true;
    if (state.ws) { state.ws.close(); state.ws = null; }
    let note = "You’ve logged out.";
    try {
      await API.logout();
    } catch {
      note = "Signed out locally. We couldn’t confirm sign-out on the server.";
    }
    if (previous !== API.getToken()) return;
    API.clearToken();
    sessionStorage.setItem("ft-login-note", note);
    // Discard financial data, open dialogs, charts and pending requests together.
    location.reload();
  };

  /* ---------- Firebase Google sign-in ---------- */
  let _fbAuth = null;
  fetch(API.base + "/api/auth/firebase-config")
    .then(r => r.json())
    .then(async cfg => {
      if (!cfg.apiKey) return; // Firebase not configured — hide Google button
      for (const module of ["app", "auth"]) {
        await new Promise((resolve, reject) => {
          const script = document.createElement("script");
          script.onload = resolve;
          script.onerror = reject;
          script.src = `https://www.gstatic.com/firebasejs/10.12.0/firebase-${module}-compat.js`;
          document.head.append(script);
        });
      }
      firebase.initializeApp(cfg);
      _fbAuth = firebase.auth();
      // FinTract owns the session. Keep Firebase sign-in in memory during the exchange.
      await _fbAuth.setPersistence(firebase.auth.Auth.Persistence.NONE);
      $("#authGoogle").hidden = false;
    })
    .catch(() => {
      const btn = $("#authGoogle");
      if (btn) btn.style.display = "none";
    });

  $("#authGoogle").onclick = async () => {
    if (!_fbAuth) { authError("Google sign-in not available. Please try again in a moment."); return; }
    const btn = $("#authGoogle");
    btn.querySelector(".press-wave")?.remove();
    const origText = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = btn.innerHTML.replace("Continue with Google", "Opening Google…");
    try {
      const provider = new firebase.auth.GoogleAuthProvider();
      const result = await _fbAuth.signInWithPopup(provider);
      if (result.user.emailVerified !== true || !result.user.email) {
        authError("Please sign in with a verified Google email address.");
        return;
      }
      const idToken = await result.user.getIdToken();
      const user = await API.googleAuth(idToken);
      await launchApp(user);
    } catch (err) {
      if (err.code !== "auth/popup-closed-by-user") {
        authError(err.message || "Google sign-in failed. Please try again.");
      }
    } finally {
      await _fbAuth.signOut().catch(() => {});
      btn.disabled = false;
      btn.innerHTML = origText;
    }
  };

  /* ---------- auto-login if token present ---------- */
  const note = sessionStorage.getItem("ft-login-note");
  sessionStorage.removeItem("ft-login-note");
  if (API.isAuthed()) {
    bootFromToken();
  } else if (note) {
    setAuthMode(false);
    $("#authSub").textContent = note;
    showAuth();
  }
})();
