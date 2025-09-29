let bookings = [];
let drivers = [];
let filteredBookings = [];
let filteredDrivers = [];

// Chart references (to destroy before re-rendering)
let dashboardStatusChart = null;
let bookingsTrendChart = null;
let cabTypeChart = null;
let revenueChart = null;

// ================= API LOAD =================
async function loadData() {
  try {
    const driverRes = await fetch("/drivers_web");
    const driverData = await driverRes.json();
    drivers = driverData.drivers || [];

    const bookingRes = await fetch("/bookings_web");
    const bookingData = await bookingRes.json();
    bookings = bookingData.bookings || [];

    filteredBookings = [...bookings];
    filteredDrivers = [...drivers];

    refreshData();

    // Render charts once data is ready
    renderDashboardCharts();
    renderAnalyticsCharts();
  } catch (err) {
    console.error("API error:", err);
    showToast("Failed to load API data", "error");
  }
}

// ================= NAVIGATION =================
function initNavigation() {
  const navItems = document.querySelectorAll(".nav-item");
  const tabContents = document.querySelectorAll(".tab-content");
  const pageTitle = document.getElementById("page-title");

  navItems.forEach((item) => {
    item.addEventListener("click", () => {
      navItems.forEach((nav) => nav.classList.remove("active"));
      tabContents.forEach((tab) => tab.classList.remove("active"));

      item.classList.add("active");
      const tabId = item.dataset.tab;
      document.getElementById(tabId).classList.add("active");

      const titles = {
        dashboard: "Dashboard Overview",
        bookings: "Booking Management",
        drivers: "Driver Management",
        assignments: "Active Assignments",
        analytics: "Analytics & Reports",
      };
      pageTitle.textContent = titles[tabId] || "Dashboard";

      // Re-render charts only when needed
      if (tabId === "analytics") renderAnalyticsCharts();
      else if (tabId === "dashboard") renderDashboardCharts();
    });
  });
}

// ================= THEME TOGGLE =================
function toggleTheme() {
  const body = document.body;
  const themeIcon = document.querySelector(".theme-toggle i");

  body.classList.toggle("dark");

  if (body.classList.contains("dark")) {
    themeIcon.className = "fas fa-sun";
    localStorage.setItem("theme", "dark");
  } else {
    themeIcon.className = "fas fa-moon";
    localStorage.setItem("theme", "light");
  }
}

// ================= BOOKINGS =================
function renderBookings() {
  const list = document.getElementById("bookings-list");
  list.innerHTML = "";

  if (filteredBookings.length === 0) {
    list.innerHTML =
      '<div class="list-item"><div class="item-info">No bookings found</div></div>';
    return;
  }

  filteredBookings.forEach((booking) => {
    const driverInfo = booking.driver
      ? drivers.find((d) => d._id === booking.driver)
      : null;

    const listItem = document.createElement("div");
    listItem.className = "list-item";

    listItem.innerHTML = `
      <div class="item-info">
        <div class="item-title">${booking.pickup} → ${booking.dropoff}</div>
        <div class="item-subtitle">
          ${booking.cab_type} • $${booking.fare} • ${booking.phone}
          ${driverInfo ? ` • Driver: ${driverInfo.name}` : ""}
          <br>Payment: <strong>${booking.payment_status || "pending"}</strong>
        </div>
      </div>

      <div class="item-actions">
        <span class="badge badge-${booking.status}">${booking.status}</span>

        ${booking.status === "pending"
          ? `<select class="btn btn-sm btn-secondary" onchange="assignDriver('${booking._id}', this.value)">
              <option value="">Assign Driver</option>
              ${drivers
                .filter((d) => d.status === "available")
                .map((d) => `<option value="${d._id}">${d.name}</option>`)
                .join("")}
            </select>`
          : ""}

        ${booking.status === "assigned"
          ? `<button class="btn btn-sm btn-success" onclick="completeBooking('${booking._id}')"><i class="fas fa-check"></i> Complete</button>`
          : ""}

        <button class="btn btn-sm btn-info" onclick="viewTransaction('${booking._id}')">
          <i class="fas fa-receipt"></i> View Transaction
        </button>

        ${booking.payment_status !== "paid"
          ? `<button class="btn btn-sm btn-warning" onclick="markPaid('${booking._id}')"><i class="fas fa-dollar-sign"></i> Mark Paid</button>`
          : ""}

        ${(booking.status === "pending" || booking.status === "assigned")
          ? `<button class="btn btn-sm btn-danger" onclick="cancelBooking('${booking._id}')"><i class="fas fa-times"></i> Cancel</button>`
          : ""}
      </div>
    `;

    list.appendChild(listItem);
  });
}

// ================= TRANSACTION HANDLERS =================
function viewTransaction(bookingId) {
  const booking = bookings.find((b) => b._id === bookingId);
  if (!booking) {
    showToast("Booking not found", "error");
    return;
  }

  const details = `
    <p><strong>Booking ID:</strong> ${booking.booking_id || booking._id}</p>
    <p><strong>Transaction ID:</strong> ${booking.transaction_id || "N/A"}</p>
    <p><strong>Stripe Session:</strong> ${booking.stripe_session_id || "N/A"}</p>
    <p><strong>Amount:</strong> $${booking.fare || "N/A"}</p>
    <p><strong>Status:</strong> ${booking.payment_status || "N/A"}</p>
    <p><strong>Paid At:</strong> ${booking.paid_at ? new Date(booking.paid_at).toLocaleString() : "N/A"}</p>
  `;

  document.getElementById("transaction-details").innerHTML = details;
  document.getElementById("transaction-modal").style.display = "flex";
}

function closeTransactionModal() {
  document.getElementById("transaction-modal").style.display = "none";
}

// ================= BOOKING ACTIONS =================
async function assignDriver(bookingId, driverId) {
  if (!driverId) return;
  const res = await fetch(`/bookings/${bookingId}/assign_web`, {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": getCsrfToken(),
    },
    body: JSON.stringify({ driverId }),
  });
  const data = await res.json();
  showToast(data.success ? "Driver assigned" : data.error, data.success ? "success" : "error");
  if (data.success) loadData();
}

async function completeBooking(bookingId) {
  const res = await fetch(`/bookings/${bookingId}/complete_web`, {
    method: "PUT",
    headers: { "X-CSRFToken": getCsrfToken() },
  });
  const data = await res.json();
  showToast(data.success ? "Booking completed" : data.error, data.success ? "success" : "error");
  if (data.success) loadData();
}

async function cancelBooking(bookingId) {
  if (!confirm("Cancel this booking?")) return;
  const res = await fetch(`/bookings/${bookingId}/cancel_web`, {
    method: "PUT",
    headers: { "X-CSRFToken": getCsrfToken() },
  });
  const data = await res.json();
  showToast(data.success ? "Booking cancelled" : data.error, data.success ? "success" : "error");
  if (data.success) loadData();
}

async function markPaid(bookingId) {
  const res = await fetch(`/bookings/${bookingId}/mark_paid_web`, {
    method: "PUT",
    headers: { "X-CSRFToken": getCsrfToken() },
  });
  const data = await res.json();
  showToast(data.success ? "Payment marked as paid" : data.error, data.success ? "success" : "error");
  if (data.success) loadData();
}

// ================= DRIVERS =================
function renderDrivers() {
  const list = document.getElementById("drivers-list");
  list.innerHTML = "";

  if (filteredDrivers.length === 0) {
    list.innerHTML =
      '<div class="list-item"><div class="item-info">No drivers found</div></div>';
    return;
  }

  filteredDrivers.forEach((driver) => {
    const listItem = document.createElement("div");
    listItem.className = "list-item";
    listItem.innerHTML = `
      <div class="item-info">
        <div class="item-title">${driver.name}</div>
        <div class="item-subtitle">
          ${driver.vehicle_type} • ${driver.license_plate} • ${driver.phone}
          <br>★ ${driver.rating} • ${driver.total_rides} rides • $${driver.earnings}
        </div>
      </div>
      <div class="item-actions">
        <span class="badge badge-${driver.status}">${driver.status}</span>
      </div>`;
    list.appendChild(listItem);
  });
}

function filterDrivers() {
  const searchTerm = document.getElementById("driver-search").value.toLowerCase();
  const statusFilter = document.getElementById("driver-status-filter").value;

  filteredDrivers = drivers.filter((driver) => {
    const matchesSearch =
      driver.name.toLowerCase().includes(searchTerm) ||
      driver.phone.includes(searchTerm) ||
      driver.license_plate.toLowerCase().includes(searchTerm) ||
      (driver._id && driver._id.toLowerCase().includes(searchTerm));

    const matchesStatus = !statusFilter || driver.status === statusFilter;
    return matchesSearch && matchesStatus;
  });

  renderDrivers();
}

// ================= ASSIGNMENTS =================
function renderAssignments() {
  const list = document.getElementById("assignments-list");
  const activeBookings = bookings.filter((b) => b.status === "assigned");

  document.getElementById("active-count").textContent =
    activeBookings.length + " Active";
  list.innerHTML = "";

  if (activeBookings.length === 0) {
    list.innerHTML =
      '<div class="list-item"><div class="item-info">No active assignments</div></div>';
    return;
  }

  activeBookings.forEach((booking) => {
    const driver = drivers.find((d) => d._id === booking.driver);
    const listItem = document.createElement("div");
    listItem.className = "list-item";
    listItem.innerHTML = `
      <div class="item-info">
        <div class="item-title">${booking.pickup} → ${booking.dropoff}</div>
        <div class="item-subtitle">
          Driver: ${driver ? driver.name : "Unknown"} • ${booking.cab_type} • $${booking.fare}
        </div>
      </div>
      <div class="item-actions">
        <span class="badge badge-assigned">In Progress</span>
        <button class="btn btn-sm btn-success" onclick="completeBooking('${booking._id}')">
          <i class="fas fa-check"></i> Complete
        </button>
      </div>`;
    list.appendChild(listItem);
  });
}

// ================= DASHBOARD =================
function updateDashboardStats() {
  const totalBookings = bookings.length;
  const activeDrivers = drivers.filter(
    (d) => d.status === "available" || d.status === "busy"
  ).length;
  const pendingBookings = bookings.filter((b) => b.status === "pending").length;
  const totalEarnings = drivers.reduce((sum, d) => sum + (d.earnings || 0), 0);

  document.getElementById("total-bookings").textContent = totalBookings;
  document.getElementById("active-drivers").textContent = activeDrivers;
  document.getElementById("pending-bookings").textContent = pendingBookings;
  document.getElementById("total-earnings").textContent = "$" + totalEarnings;
}

// ================= CHARTS =================
function renderDashboardCharts() {
  // Booking Status Chart
  const statusCtx = document.getElementById("dashboardStatusChart").getContext("2d");
  const statusCounts = bookings.reduce((acc, b) => {
    acc[b.status] = (acc[b.status] || 0) + 1;
    return acc;
  }, {});

  if (dashboardStatusChart) dashboardStatusChart.destroy();
  dashboardStatusChart = new Chart(statusCtx, {
    type: "doughnut",
    data: {
      labels: Object.keys(statusCounts),
      datasets: [{
        data: Object.values(statusCounts),
        backgroundColor: ["#f59e0b", "#3b82f6", "#10b981", "#ef4444"],
      }],
    },
    options: { plugins: { legend: { position: "bottom" } } },
  });

  // Daily Bookings Trend Chart
  const trendCtx = document.getElementById("bookingsTrendChart").getContext("2d");
  const dailyCounts = {};
  bookings.forEach((b) => {
    const day = new Date(b.created_at).toLocaleDateString();
    dailyCounts[day] = (dailyCounts[day] || 0) + 1;
  });

  if (bookingsTrendChart) bookingsTrendChart.destroy();
  bookingsTrendChart = new Chart(trendCtx, {
    type: "line",
    data: {
      labels: Object.keys(dailyCounts),
      datasets: [{
        label: "Bookings",
        data: Object.values(dailyCounts),
        borderColor: "#3b82f6",
        backgroundColor: "rgba(59,130,246,0.2)",
        fill: true,
        tension: 0.3,
      }],
    },
    options: { plugins: { legend: { display: false } } },
  });
}

function renderAnalyticsCharts() {
  // Cab Type Distribution
  const cabCtx = document.getElementById("cabTypeChart").getContext("2d");
  const cabCounts = bookings.reduce((acc, b) => {
    acc[b.cab_type] = (acc[b.cab_type] || 0) + 1;
    return acc;
  }, {});

  if (cabTypeChart) cabTypeChart.destroy();
  cabTypeChart = new Chart(cabCtx, {
    type: "bar",
    data: {
      labels: Object.keys(cabCounts),
      datasets: [{ data: Object.values(cabCounts), backgroundColor: "#3b82f6" }],
    },
    options: { plugins: { legend: { display: false } } },
  });

  // Revenue Analytics
  const revCtx = document.getElementById("revenueChart").getContext("2d");
  const monthlyRevenue = {};
  bookings.forEach((b) => {
    const month = new Date(b.created_at).toLocaleString("default", { month: "short" });
    monthlyRevenue[month] = (monthlyRevenue[month] || 0) + (b.fare || 0);
  });

  if (revenueChart) revenueChart.destroy();
  revenueChart = new Chart(revCtx, {
    type: "line",
    data: {
      labels: Object.keys(monthlyRevenue),
      datasets: [{
        label: "Revenue",
        data: Object.values(monthlyRevenue),
        borderColor: "#10b981",
        backgroundColor: "rgba(16,185,129,0.2)",
        fill: true,
        tension: 0.3,
      }],
    },
    options: { plugins: { legend: { position: "bottom" } } },
  });
}

// ================= UTILITIES =================
function showToast(message, type = "success") {
  const toast = document.createElement("div");
  toast.className = "toast";
  toast.style.background = type === "error" ? "var(--error)" : "var(--success)";
  toast.innerHTML = message;
  document.body.appendChild(toast);
  setTimeout(() => toast.remove(), 3000);
}

function refreshData() {
  updateDashboardStats();
  renderBookings();
  renderDrivers();
  renderAssignments();
}

// ================= CSRF HELPER =================
function getCsrfToken() {
  const meta = document.querySelector('meta[name="csrf-token"]');
  return meta ? meta.getAttribute("content") : "";
}

// ================= INIT =================
function init() {
  const savedTheme = localStorage.getItem("theme");
  if (savedTheme === "dark") {
    document.body.classList.add("dark");
    document.querySelector(".theme-toggle i").className = "fas fa-sun";
  }
  initNavigation();
  loadData();
}

document.addEventListener("DOMContentLoaded", init);
