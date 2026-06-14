const CURRENCY_LOCALES = {
  INR: "en-IN",
  USD: "en-US",
  EUR: "de-DE",
  GBP: "en-GB",
  JPY: "ja-JP",
  AUD: "en-AU",
  CAD: "en-CA",
};

const CURRENCY_CODE = document.body.dataset.currency || "INR";
const CURRENCY_LOCALE = CURRENCY_LOCALES[CURRENCY_CODE] || "en-IN";

const addMonths = (date, months) => {
  const result = new Date(date);
  result.setMonth(result.getMonth() + months);
  return result;
};

const toDateInput = (date) => {
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 10);
};

let funds = [];

const elements = {
  fundGrid: document.querySelector("#fund-grid"),
  emptyState: document.querySelector("#empty-state"),
  renewalList: document.querySelector("#renewal-list"),
  categoryFilter: document.querySelector("#category-filter"),
  searchInput: document.querySelector("#search-input"),
  monthlyTarget: document.querySelector("#monthly-target"),
  targetCaption: document.querySelector("#target-caption"),
  totalSaved: document.querySelector("#total-saved"),
  annualCommitments: document.querySelector("#annual-commitments"),
  overallProgress: document.querySelector("#overall-progress"),
  nextRenewal: document.querySelector("#next-renewal"),
  fundDialog: document.querySelector("#fund-dialog"),
  fundForm: document.querySelector("#fund-form"),
  dialogTitle: document.querySelector("#dialog-title"),
  deleteFundButton: document.querySelector("#delete-fund-button"),
  depositDialog: document.querySelector("#deposit-dialog"),
  depositForm: document.querySelector("#deposit-form"),
  depositTitle: document.querySelector("#deposit-title"),
  quickDeposits: document.querySelector("#quick-deposits"),
  toast: document.querySelector("#toast"),
};

function currency(value) {
  return new Intl.NumberFormat(CURRENCY_LOCALE, {
    style: "currency",
    currency: CURRENCY_CODE,
    maximumFractionDigits: 0,
  }).format(Math.round(value || 0));
}

function parseDate(value) {
  return new Date(`${value}T00:00:00`);
}

function monthsUntil(dateString) {
  const due = parseDate(dateString);
  const now = new Date();
  const months = (due.getFullYear() - now.getFullYear()) * 12 + due.getMonth() - now.getMonth();
  return Math.max(1, months + (due.getDate() >= now.getDate() ? 1 : 0));
}

function targetWithBuffer(fund) {
  const cycles = fund.frequency === "monthly" ? 12 : fund.frequency === "half-yearly" ? 2 : 1;
  return fund.target * cycles * (1 + Number(fund.buffer || 0) / 100);
}

function monthlyNeeded(fund) {
  return Math.max(0, targetWithBuffer(fund) - fund.saved) / monthsUntil(fund.dueDate);
}

function daysUntil(dateString) {
  const due = parseDate(dateString);
  const now = new Date();
  now.setHours(0, 0, 0, 0);
  return Math.ceil((due - now) / 86400000);
}

function dueText(dateString) {
  const days = daysUntil(dateString);
  if (days < 0) return `${Math.abs(days)} days overdue`;
  if (days === 0) return "Due today";
  if (days === 1) return "Due tomorrow";
  return `Due in ${days} days`;
}

function dateText(dateString) {
  return parseDate(dateString).toLocaleDateString(CURRENCY_LOCALE, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

function frequencyText(frequency) {
  return {
    monthly: "Monthly",
    yearly: "Yearly",
    "half-yearly": "Every 6 months",
    "one-time": "One-time",
  }[frequency];
}

function escapeHtml(value) {
  const div = document.createElement("div");
  div.textContent = value;
  return div.innerHTML;
}

function render() {
  renderSummary();
  renderFilters();
  renderFunds();
  renderRenewals();
}

function renderSummary() {
  const totals = funds.reduce(
    (result, fund) => {
      result.saved += Number(fund.saved);
      result.target += targetWithBuffer(fund);
      result.monthly += monthlyNeeded(fund);
      return result;
    },
    { saved: 0, target: 0, monthly: 0 },
  );

  const next = [...funds].sort((a, b) => parseDate(a.dueDate) - parseDate(b.dueDate))[0];
  elements.monthlyTarget.textContent = currency(totals.monthly);
  elements.targetCaption.textContent = `Across ${funds.length} active fund${funds.length === 1 ? "" : "s"}`;
  elements.totalSaved.textContent = currency(totals.saved);
  elements.annualCommitments.textContent = currency(totals.target);
  elements.overallProgress.textContent = totals.target
    ? `${Math.min(100, Math.round((totals.saved / totals.target) * 100))}%`
    : "0%";
  elements.nextRenewal.textContent = next ? dateText(next.dueDate) : "None";
}

function renderFilters() {
  const current = elements.categoryFilter.value || "all";
  const categories = [...new Set(funds.map((fund) => fund.category))].sort();
  elements.categoryFilter.innerHTML = [
    '<option value="all">All categories</option>',
    ...categories.map((category) => `<option value="${escapeHtml(category)}">${escapeHtml(category)}</option>`),
  ].join("");
  elements.categoryFilter.value = categories.includes(current) ? current : "all";
}

function renderFunds() {
  const search = elements.searchInput.value.trim().toLowerCase();
  const category = elements.categoryFilter.value;
  const filtered = funds.filter((fund) => {
    const matchesSearch = `${fund.name} ${fund.category} ${fund.note}`.toLowerCase().includes(search);
    return matchesSearch && (category === "all" || fund.category === category);
  });

  elements.emptyState.classList.toggle("hidden", filtered.length > 0);
  elements.fundGrid.classList.toggle("hidden", filtered.length === 0);
  elements.fundGrid.innerHTML = filtered
    .map((fund) => {
      const target = targetWithBuffer(fund);
      const progress = target ? Math.min(100, Math.round((fund.saved / target) * 100)) : 0;
      return `
        <article class="fund-card">
          <div class="fund-top">
            <span class="fund-badge">${escapeHtml(fund.category)}</span>
            <button class="icon-button edit-fund" data-id="${fund.id}" aria-label="Edit ${escapeHtml(fund.name)}">⋯</button>
          </div>
          <h3>${escapeHtml(fund.name)}</h3>
          <span class="due-label">${frequencyText(fund.frequency)} · ${dueText(fund.dueDate)}</span>
          <p class="note">${escapeHtml(fund.note || "No note added")}</p>
          <div class="fund-numbers">
            <div>
              <strong>${currency(fund.saved)}</strong>
              <span class="fund-detail">saved</span>
            </div>
            <div>
              <strong>${progress}%</strong>
              <span class="fund-detail">of ${currency(target)}</span>
            </div>
          </div>
          <div class="progress-track" aria-label="${progress}% funded">
            <div class="progress-bar" style="width: ${progress}%"></div>
          </div>
          <div class="fund-actions">
            <div class="monthly-needed">
              <span>Suggested monthly</span>
              ${currency(monthlyNeeded(fund))}
            </div>
            <button class="button primary add-deposit" data-id="${fund.id}">Add money</button>
          </div>
        </article>
      `;
    })
    .join("");
}

function renderRenewals() {
  const ordered = [...funds].sort((a, b) => parseDate(a.dueDate) - parseDate(b.dueDate));
  elements.renewalList.innerHTML = ordered.length
    ? ordered
        .map(
          (fund) => `
            <div class="renewal-item">
              <div class="renewal-name">
                <strong>${escapeHtml(fund.name)}</strong>
                <span>${escapeHtml(fund.category)} · ${frequencyText(fund.frequency)}</span>
              </div>
              <div class="renewal-date">
                <strong>${dateText(fund.dueDate)}</strong>
                <span>${dueText(fund.dueDate)}</span>
              </div>
              <strong class="renewal-amount">${currency(targetWithBuffer(fund))}</strong>
            </div>
          `,
        )
        .join("")
    : '<p class="fund-detail">No upcoming renewals yet.</p>';
}

function openFundDialog(id) {
  elements.fundForm.reset();
  document.querySelector("#fund-id").value = "";
  document.querySelector("#fund-saved").value = "0";
  document.querySelector("#fund-due-date").value = toDateInput(addMonths(new Date(), 12));
  elements.dialogTitle.textContent = "Add a new fund";
  elements.deleteFundButton.classList.add("hidden");

  if (id) {
    const fund = funds.find((item) => item.id === id);
    if (!fund) return;
    elements.dialogTitle.textContent = "Edit fund";
    elements.deleteFundButton.classList.remove("hidden");
    document.querySelector("#fund-id").value = fund.id;
    document.querySelector("#fund-name").value = fund.name;
    document.querySelector("#fund-category").value = fund.category;
    document.querySelector("#fund-frequency").value = fund.frequency;
    document.querySelector("#fund-target").value = fund.target;
    document.querySelector("#fund-saved").value = fund.saved;
    document.querySelector("#fund-due-date").value = fund.dueDate;
    document.querySelector("#fund-buffer").value = fund.buffer || 0;
    document.querySelector("#fund-note").value = fund.note || "";
  }
  elements.fundDialog.showModal();
}

function openDepositDialog(id) {
  const fund = funds.find((item) => item.id === id);
  if (!fund) return;
  const suggestion = Math.max(1, Math.ceil(monthlyNeeded(fund)));
  document.querySelector("#deposit-fund-id").value = id;
  document.querySelector("#deposit-amount").value = suggestion;
  elements.depositTitle.textContent = `Add money to ${fund.name}`;
  elements.quickDeposits.innerHTML = [suggestion, 1000, 5000]
    .filter((amount, index, values) => values.indexOf(amount) === index)
    .map((amount) => `<button type="button" data-amount="${amount}">${currency(amount)}</button>`)
    .join("");
  elements.depositDialog.showModal();
}

function showToast(message, isError = false) {
  elements.toast.textContent = message;
  elements.toast.classList.toggle("error", Boolean(isError));
  elements.toast.classList.add("show");
  clearTimeout(showToast.timeout);
  showToast.timeout = setTimeout(() => elements.toast.classList.remove("show"), 2600);
}

function handleApiError(err) {
  if (err.status === 401) {
    window.location.href = "/login";
    return;
  }
  showToast(err.message || "Something went wrong", true);
}

document.querySelector("#add-fund-button").addEventListener("click", () => openFundDialog());
document.querySelector("#empty-add-button").addEventListener("click", () => openFundDialog());
elements.searchInput.addEventListener("input", renderFunds);
elements.categoryFilter.addEventListener("change", renderFunds);
document.querySelectorAll(".close-dialog").forEach((button) => {
  button.addEventListener("click", () => button.closest("dialog").close());
});

elements.fundGrid.addEventListener("click", (event) => {
  const editButton = event.target.closest(".edit-fund");
  const depositButton = event.target.closest(".add-deposit");
  if (editButton) openFundDialog(editButton.dataset.id);
  if (depositButton) openDepositDialog(depositButton.dataset.id);
});

elements.quickDeposits.addEventListener("click", (event) => {
  const button = event.target.closest("[data-amount]");
  if (button) document.querySelector("#deposit-amount").value = button.dataset.amount;
});

elements.fundForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const id = document.querySelector("#fund-id").value;
  const payload = {
    name: document.querySelector("#fund-name").value.trim(),
    category: document.querySelector("#fund-category").value,
    frequency: document.querySelector("#fund-frequency").value,
    target: Number(document.querySelector("#fund-target").value),
    saved: Number(document.querySelector("#fund-saved").value),
    dueDate: document.querySelector("#fund-due-date").value,
    buffer: Number(document.querySelector("#fund-buffer").value),
    note: document.querySelector("#fund-note").value.trim(),
  };

  try {
    if (id) {
      const updated = await window.api.put(`/api/funds/${id}`, payload);
      const index = funds.findIndex((item) => item.id === id);
      if (index >= 0) funds[index] = updated;
    } else {
      const created = await window.api.post("/api/funds", payload);
      funds.push(created);
    }
    elements.fundDialog.close();
    render();
    showToast(id ? "Fund updated" : "Fund created");
  } catch (err) {
    handleApiError(err);
  }
});

elements.deleteFundButton.addEventListener("click", async () => {
  const id = document.querySelector("#fund-id").value;
  const fund = funds.find((item) => item.id === id);
  if (!fund || !confirm(`Delete "${fund.name}"?`)) return;

  try {
    await window.api.del(`/api/funds/${id}`);
    funds = funds.filter((item) => item.id !== id);
    elements.fundDialog.close();
    render();
    showToast("Fund deleted");
  } catch (err) {
    handleApiError(err);
  }
});

elements.depositForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const id = document.querySelector("#deposit-fund-id").value;
  const amount = Number(document.querySelector("#deposit-amount").value);
  const fund = funds.find((item) => item.id === id);
  if (!fund || amount <= 0) return;

  try {
    const updated = await window.api.post(`/api/funds/${id}/deposit`, { amount });
    const index = funds.findIndex((item) => item.id === id);
    if (index >= 0) funds[index] = updated;
    elements.depositDialog.close();
    render();
    showToast(`${currency(amount)} added to ${fund.name}`);
  } catch (err) {
    handleApiError(err);
  }
});

document.querySelector("#export-button").addEventListener("click", async () => {
  try {
    const data = await window.api.get("/api/funds/export");
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `fundflow-backup-${toDateInput(new Date())}.json`;
    link.click();
    URL.revokeObjectURL(link.href);
    showToast("Backup exported");
  } catch (err) {
    handleApiError(err);
  }
});

document.querySelector("#import-input").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  if (!file) return;

  try {
    const imported = JSON.parse(await file.text());
    if (!Array.isArray(imported)) throw new Error("That file doesn't look like a SteadyJar backup.");
    funds = await window.api.post("/api/funds/import", imported);
    render();
    showToast("Backup imported");
  } catch (err) {
    if (err.status) handleApiError(err);
    else showToast(err.message || "Could not import that backup", true);
  }
  event.target.value = "";
});

async function init() {
  try {
    funds = await window.api.get("/api/funds");
  } catch (err) {
    handleApiError(err);
  }
  render();
}

init();
