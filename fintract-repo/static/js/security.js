/* Password recovery and account sessions. Keep codes and passwords out of storage. */
(() => {
  const byId = id => document.getElementById(id);
  const recovery = byId("recoveryDialog");
  const form = byId("recoveryForm");
  const email = byId("recoveryEmail");
  const code = byId("recoveryCode");
  const password = byId("newPassword");
  const repeat = byId("repeatPassword");
  const submit = byId("recoverySubmit");
  const resend = byId("recoveryResend");
  const error = byId("recoveryError");
  const fields = byId("recoveryFields");
  const hint = byId("recoveryHint");
  const intro = hint.textContent;
  let timer, generation = 0, pending = false;

  function showStep(checking) {
    clearInterval(timer);
    fields.disabled = fields.hidden = !checking;
    byId("recoveryAddress").hidden = checking;
    email.readOnly = checking;
    error.hidden = true;
    hint.textContent = checking
      ? "If " + email.value + " has a password account, we’ll send a code. It expires in 10 minutes."
      : intro;
    byId("recoveryTitle").textContent = checking ? "Check your email" : "Reset password";
    submit.textContent = checking ? "Reset password" : "Send reset code";
    code.value = "";
    if (checking) {
      const until = Date.now() + 60000;
      const tick = () => {
        const left = Math.ceil((until - Date.now()) / 1000);
        resend.disabled = left > 0 || pending;
        resend.textContent = left > 0 ? "Resend in " + left + "s" : "Resend code";
        if (left <= 0 && !pending) clearInterval(timer);
      };
      timer = setInterval(tick, 1000);
      tick();
      code.focus();
    } else {
      password.value = repeat.value = "";
      email.focus();
    }
  }

  byId("forgotPassword").onclick = () => {
    if (byId("authSubmit").disabled) return;
    byId("authPassword").value = "";
    byId("authError").classList.add("hidden");
    email.value = byId("authEmail").value.trim();
    showStep(false);
    recovery.showModal();
    email.focus();
  };
  byId("recoveryBack").onclick = byId("closeRecovery").onclick = () => recovery.close();
  recovery.addEventListener("close", () => {
    generation++;
    clearInterval(timer);
    pending = submit.disabled = byId("recoveryChange").disabled = false;
    form.reset();
    hint.textContent = intro;
  });
  byId("recoveryChange").onclick = () => showStep(false);

  async function recover(resending) {
    if (pending) return;
    const attempt = generation;
    const reset = !fields.disabled && !resending;
    const address = email.value.trim();
    error.hidden = true;
    pending = submit.disabled = byId("recoveryChange").disabled = true;
    resend.disabled = true;
    const original = submit.textContent;
    submit.textContent = reset ? "Updating…" : "Sending…";
    try {
      if (reset) {
        if (password.value !== repeat.value) {
          repeat.focus();
          throw new Error("The passwords don’t match.");
        }
        if ([...password.value].length < 10 || new TextEncoder().encode(password.value).length > 72) {
          password.focus();
          throw new Error("Use at least 10 characters and no more than 72 bytes.");
        }
        await API.resetPassword(address, code.value, password.value);
        if (attempt !== generation || !recovery.open) return;
        byId("authEmail").value = address;
        byId("authEmail").dispatchEvent(new Event("input"));
        byId("authSub").textContent = "Password updated. All devices are signed out. Log in with your new password.";
        recovery.close();
        byId("authPassword").focus();
      } else {
        await API.forgotPassword(address);
        if (attempt === generation && recovery.open) showStep(true);
      }
    } catch (err) {
      if (attempt !== generation) return;
      submit.textContent = original;
      if (resending) resend.disabled = false;
      error.textContent = err.message.startsWith("[") ? "Please check your email address, code and password." : err.message;
      error.hidden = false;
    } finally {
      if (attempt === generation) pending = submit.disabled = byId("recoveryChange").disabled = false;
    }
  }
  form.onsubmit = event => { event.preventDefault(); recover(false); };
  resend.onclick = () => recover(true);

  const dialog = byId("devicesDialog");
  const status = byId("devicesStatus");
  const others = byId("endOthers");
  const retry = byId("retryDevices");
  const deviceHint = byId("devicesHint");
  const normalHint = deviceHint.textContent;
  const stamp = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "medium" });
  let version = 0;

  function row(item) {
    const li = document.createElement("li");
    li.className = "device-row";
    const description = document.createElement("div");
    const name = document.createElement("strong");
    const when = document.createElement("small");
    name.textContent = item.device;
    when.textContent = item.method + " · " + stamp.format(new Date(item.signed_in_at * 1000));
    description.append(name, when);
    li.append(description);
    if (!item.current && item.status === "Active") {
      const end = document.createElement("button");
      end.className = "security-link";
      end.textContent = "Sign out";
      end.setAttribute("aria-label", "Sign out " + item.device + ", " + when.textContent);
      end.onclick = () => revoke(item.id, "Sign out " + item.device + "?", end);
      li.append(end);
    } else {
      const label = document.createElement("span");
      label.className = item.current ? "device-state current-device" : "device-state";
      label.textContent = item.current ? "This device" : item.status;
      li.append(label);
    }
    return li;
  }

  async function refresh(message = "") {
    const request = ++version;
    retry.hidden = true;
    status.textContent = "Checking sign-ins…";
    try {
      const data = await API.sessions();
      if (version !== request || !dialog.open) return;
      deviceHint.textContent = data.demo ? "For privacy, the shared demo shows only your current browser." : normalHint;
      const active = data.active.sort((a, b) => Number(b.current) - Number(a.current));
      byId("activeDevices").replaceChildren(...active.map(row));
      byId("pastDevices").replaceChildren(...data.history.map(row));
      byId("deviceHistory").hidden = data.demo;
      if (!data.history.length && !data.demo) {
        const empty = document.createElement("li");
        empty.className = "device-row device-state";
        empty.textContent = "Signed-out and expired sessions will appear here.";
        byId("pastDevices").append(empty);
      }
      others.hidden = data.demo || active.length < 2;
      status.textContent = message;
      byId("devicesList").hidden = false;
    } catch {
      if (version !== request) return;
      status.textContent = "Couldn’t load sign-ins. Check your connection.";
      retry.hidden = false;
    }
  }

  async function revoke(id, question, button) {
    if (!window.confirm(question + " This browser will stay signed in.")) return;
    const request = version;
    button.disabled = true;
    try {
      await API.revoke(id);
      if (version === request) await refresh(id === "others" ? "All other devices signed out." : "Device signed out.");
    } catch {
      if (version === request) {
        status.textContent = "Couldn’t confirm sign-out. Refresh the list and try again.";
        retry.hidden = false;
      }
    } finally { button.disabled = false; }
  }
  others.onclick = () => revoke("others", "Sign out all other devices?", others);
  byId("openDevices").onclick = () => {
    dialog.showModal();
    refresh();
  };
  byId("devicesClose").onclick = () => dialog.close();
  retry.onclick = () => refresh();
  dialog.addEventListener("close", () => {
    version++;
    byId("devicesList").hidden = true;
    byId("activeDevices").replaceChildren();
    byId("pastDevices").replaceChildren();
  });
})();
