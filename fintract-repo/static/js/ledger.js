window.Ledger = (() => {
  const el = id => document.getElementById(id);
  const dialog = el("ledgerDialog"), panel = el("ledgerPanel"), note = el("ledgerNote");
  let ui;
  const amount = '<input name="amount" type="number" min="0" max="1000000000000" step=".01" aria-label="Amount in rupees" placeholder="INR">';
  const submit = '<button class="btn" type="submit">Save</button>';
  function action(element, task) {
    const event = element.tagName === "FORM" ? "onsubmit" : "onclick";
    element[event] = async e => {
      e.preventDefault();
      const button = element.querySelector("button") || element;
      if (button.disabled) return;
      button.disabled = true;
      note.textContent = "";
      try { await task(element); }
      catch (err) {
        if (dialog.open) note.textContent = err.message;
        else ui.toast(ui.escapeHTML(err.message));
      } finally { button.disabled = false; }
    };
  }
  function open(content) {
    panel.innerHTML = content;
    note.textContent = "";
    if (!dialog.open) dialog.showModal();
  }
  async function manage() {
    const data = await API.overview();
    open(`<h3>Income sources</h3>
      <form id="baseForm"><span>Base monthly income</span>${amount}${submit}</form>
      <p>Monthly sources repeat across all periods. One-off payments count only in their 30-day window and are excluded from forecasts.</p>
      <form id="sourceForm"><input name="source" maxlength="80" required placeholder="Source name" aria-label="Source name">${amount}
      <select name="frequency" aria-label="Frequency"><option>Monthly</option><option>One-off</option></select>
      <input name="received" type="date" required hidden aria-label="Date received"><button class="btn">Add source</button></form>
      ${data.sources.map(row=>`<div class="entry"><span>${ui.escapeHTML(row.source)} &middot; ${row.recurring?"Monthly":row.received}</span>
        <b>${ui.inr(row.amount)}</b><button class="btn" data-remove="${row.id}">Remove</button></div>`).join("")}`);
    const base = el("baseForm"), source = el("sourceForm");
    base.elements.amount.value = data.base_income;
    base.elements.amount.required = true;
    source.elements.amount.required = true;
    source.elements.amount.min = ".01";
    source.elements.received.value = new Date().toISOString().slice(0,10);
    source.elements.frequency.onchange = () => {
      source.elements.received.hidden = source.elements.frequency.value === "Monthly";
    };
    async function refresh() { await ui.loadOverview(); await manage(); }
    action(base, async () => {
      await API.updateMe({monthly_income: Number(base.elements.amount.value)});
      await refresh();
    });
    action(source, async () => {
      const {source, amount, frequency, received} = Object.fromEntries(new FormData(el("sourceForm")));
      await API.request("/api/budget/income",{method:"POST",body:{source,amount,recurring:frequency==="Monthly",received}});
      await refresh();
    });
    panel.querySelectorAll("[data-remove]").forEach(btn=>action(btn,async()=>{
      if (!confirm("Remove this income entry?")) return;
      await API.request("/api/budget/income/"+btn.dataset.remove,{method:"DELETE"});
      await refresh();
    }));
  }
  function limits(rows) {
    const container=el("limits");
    container.innerHTML=rows.map(row=>`<form><span>${ui.escapeHTML(row.category)} &middot; ${ui.inr(row.spent)} spent</span>
      <span class="${row.amount!=null && row.spent>row.amount?"over":""}">${row.amount==null?"No limit":ui.inr(Math.abs(row.amount-row.spent))+(row.spent>row.amount?" over":" left")}</span>
      ${amount}${submit}</form>`).join("");
    container.querySelectorAll("form").forEach((form,i)=>{
      const row=rows[i];
      form.elements.amount.value=row.amount ?? "";
      form.elements.amount.setAttribute("aria-label",row.category+" limit");
      action(form,async()=>{
        await API.request("/api/budget/limits/"+encodeURIComponent(row.category),{method:"PUT",body:{amount:form.elements.amount.value||null}});
        await Promise.all([ui.loadBudget(),ui.loadOverview()]);
        ui.toast("Limits updated");
      });
    });
  }
  function bank() {
    open(`<h3>Review bank statement</h3><p>Choose CSV or Excel with date, description and debit / credit columns. For a signed amount column, negative means expense. Use DD/MM/YYYY or YYYY-MM-DD.</p>
      <p>The file goes to FinTract for review. Credits and same-day matches with identical descriptions and amounts are skipped. Check transfers and repeated purchases before importing.</p>
      <input type="file" id="bankFile" accept=".csv,.xlsx,.xlsm"><div id="bankPreview"></div>`);
    const input=el("bankFile"), preview=el("bankPreview");
    input.onchange=async()=>{
      const file=input.files[0];
      preview.replaceChildren();
      if(!file)return;
      input.disabled=true;
      const upload=confirm=>{
        const form=new FormData();
        form.append("file",file);
        return API.request("/api/expenses/statement?confirm="+confirm,{method:"POST",form});
      };
      note.textContent="Checking transactions...";
      try {
        const {rows}=await upload(false);
        const count=key=>rows.filter(r=>r.status===key).length;
        note.textContent="";
        preview.innerHTML=`<p>${count("new")} new expenses &middot; ${count("match")} matches &middot; ${count("credit")} credits</p>
          <div id="bankRows">${rows.map(r=>`<div class="entry"><span>${r.date} &middot; ${ui.escapeHTML(r.description)}</span><b>${ui.inr(r.amount)}</b>${r.category||r.status}</div>`).join("")}</div>
          <button class="btn" id="confirmBank" ${count("new")?"":"disabled"}>Import new expenses</button>`;
        action(preview.querySelector("button"),async()=>{
          input.disabled=true;
          try {
            const {added}=await upload(true);
            dialog.close();
            await ui.refresh();
            ui.toast(added+" expenses imported");
          } finally {input.disabled=false;}
        });
      } catch(err){note.textContent=err.message;}
      finally{input.disabled=false;}
    };
  }
  function accuracy(x) {
    el("accuracy").textContent=x.windows?
      `Spending forecast error over ${x.windows} historical 30-day predictions. MAE ${ui.inr(x.mae)} / RMSE ${ui.inr(x.rmse)}. Lower is better.`:
      "Forecast error will appear after four 30-day periods of spending history.";
  }
  function setup(options){
    ui=options;
    el("ledgerClose").onclick=()=>dialog.close();
    action(el("editIncome"),manage);
    el("bankOpen").onclick=bank;
    dialog.onclose=()=>panel.replaceChildren();
  }
  return {setup,limits,accuracy};
})();
