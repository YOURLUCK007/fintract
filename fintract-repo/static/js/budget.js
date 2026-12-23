window.drawBudget = async function({$, charts, inr, destroy, baseLineOpts, cssVar}) {
    const b = await API.budget();
    Ledger.limits(b.limits);
    $("#budgetKpis").innerHTML = [
      { label: "Monthly income", value: inr(b.monthly_income), note: "including one-offs" },
      { label: "Current spend", value: inr(b.current_spend), note: "last 30 days" },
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
  };
