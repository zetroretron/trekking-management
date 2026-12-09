<script setup>
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { api } from "../api.js";

const emit = defineEmits(["notify", "error"]);

function emptyTrekForm() {
  return {
    id: null, name: "", location: "", difficulty: "Easy", duration: 1,
    available_slots: 10, start_date: "", end_date: "", status: "Open",
    staff_id: null, instructions: "",
  };
}

const tab = ref("treks");
const stats = ref(null);
const treks = ref([]);
const staff = ref([]);
const users = ref([]);
const bookings = ref([]);
const reports = ref(null);
const searchQuery = ref("");
const searchResults = ref(null);
const trekForm = ref(emptyTrekForm());
const staffForm = ref({ name: "", email: "", phone: "", password: "" });
const chartCanvas = ref(null);
let chartInstance = null;

async function renderChart() {
  if (tab.value !== "search" || !reports.value?.popular_treks?.length) return;
  await nextTick();
  if (!chartCanvas.value || !window.Chart) return;
  if (chartInstance) chartInstance.destroy();
  chartInstance = new window.Chart(chartCanvas.value, {
    type: "bar",
    data: {
      labels: reports.value.popular_treks.map((p) => p.name),
      datasets: [{
        label: "Total Bookings",
        data: reports.value.popular_treks.map((p) => p.bookings),
        backgroundColor: "#0d6efd",
      }],
    },
    options: { responsive: true, scales: { y: { beginAtZero: true, ticks: { stepSize: 1 } } } },
  });
}

watch([tab, reports], renderChart);

const computedDuration = computed(() => {
  if (!trekForm.value.start_date || !trekForm.value.end_date) return "";
  const start = new Date(trekForm.value.start_date);
  const end = new Date(trekForm.value.end_date);
  const days = Math.round((end - start) / 86400000) + 1;
  return days >= 1 ? days : "";
});

async function loadAll() {
  const [s, t, st, u, b, r] = await Promise.all([
    api("/api/admin/dashboard"),
    api("/api/admin/treks"),
    api("/api/admin/staff"),
    api("/api/admin/users"),
    api("/api/admin/bookings"),
    api("/api/admin/reports"),
  ]);
  stats.value = s;
  treks.value = t.treks;
  staff.value = st.staff;
  users.value = u.users;
  bookings.value = b.bookings;
  reports.value = r;
}

onMounted(loadAll);

async function saveTrek() {
  try {
    const isEdit = Boolean(trekForm.value.id);
    const url = isEdit ? `/api/admin/treks/${trekForm.value.id}` : "/api/admin/treks";
    await api(url, { method: isEdit ? "PUT" : "POST", body: JSON.stringify(trekForm.value) });
    emit("notify", isEdit ? "Trek updated" : "Trek created");
    trekForm.value = emptyTrekForm();
    await loadAll();
  } catch (e) {
    emit("error", e.message);
  }
}

async function deleteTrek(id) {
  try {
    await api(`/api/admin/treks/${id}`, { method: "DELETE" });
    emit("notify", "Trek deleted");
    await loadAll();
  } catch (e) {
    emit("error", e.message);
  }
}

async function createStaff() {
  try {
    await api("/api/admin/staff", { method: "POST", body: JSON.stringify(staffForm.value) });
    staffForm.value = { name: "", email: "", phone: "", password: "" };
    emit("notify", "Staff member added");
    await loadAll();
  } catch (e) {
    emit("error", e.message);
  }
}

async function toggleBlacklist(u) {
  try {
    await api(`/api/admin/users/${u.id}/blacklist`, {
      method: "PUT",
      body: JSON.stringify({ is_blacklisted: !u.is_blacklisted }),
    });
    await loadAll();
  } catch (e) {
    emit("error", e.message);
  }
}

async function runSearch() {
  try {
    searchResults.value = await api(`/api/admin/search?q=${encodeURIComponent(searchQuery.value)}`);
  } catch (e) {
    emit("error", e.message);
  }
}
</script>

<template>
  <div>
    <div class="row g-3 mb-4" v-if="stats">
      <div class="col-6 col-md-3" v-for="[label, val] in [
        ['Total Treks', stats.total_treks],
        ['Trekkers', stats.total_trekkers],
        ['Trek Staff', stats.total_staff],
        ['Total Bookings', stats.total_bookings],
      ]" :key="label">
        <div class="card text-center p-3">
          <div class="text-muted small">{{ label }}</div>
          <div class="fs-4 fw-bold">{{ val }}</div>
        </div>
      </div>
    </div>

    <ul class="nav nav-tabs mb-3">
      <li class="nav-item" v-for="t in ['treks', 'users', 'bookings', 'search']" :key="t">
        <button class="nav-link text-capitalize" :class="{ active: tab === t }" @click="tab = t">
          {{ t === 'search' ? 'Search & Reports' : t }}
        </button>
      </li>
    </ul>

    <div v-if="tab === 'treks'">
      <div class="card mb-4">
        <div class="card-header"><strong>{{ trekForm.id ? 'Edit Trek #' + trekForm.id : 'Create New Trek' }}</strong></div>
        <div class="card-body">
          <form @submit.prevent="saveTrek" class="row g-2">
            <div class="col-md-4"><label class="form-label">Trek Name</label><input type="text" class="form-control" v-model="trekForm.name" required></div>
            <div class="col-md-4"><label class="form-label">Location</label><input type="text" class="form-control" v-model="trekForm.location" required></div>
            <div class="col-md-2"><label class="form-label">Difficulty</label><select class="form-select" v-model="trekForm.difficulty"><option>Easy</option><option>Moderate</option><option>Hard</option></select></div>
            <div class="col-md-2"><label class="form-label">Duration (days)</label><input type="text" class="form-control" :value="computedDuration || '-'" readonly disabled></div>
            <div class="col-md-2"><label class="form-label">Slots</label><input type="number" min="0" class="form-control" v-model.number="trekForm.available_slots" required></div>
            <div class="col-md-3"><label class="form-label">Start Date</label><input type="date" class="form-control" v-model="trekForm.start_date" required></div>
            <div class="col-md-3"><label class="form-label">End Date</label><input type="date" class="form-control" v-model="trekForm.end_date" required></div>
            <div class="col-md-2"><label class="form-label">Status</label><select class="form-select" v-model="trekForm.status"><option>Pending</option><option>Approved</option><option>Open</option><option>Closed</option><option>Completed</option></select></div>
            <div class="col-md-2">
              <label class="form-label">Assign Staff</label>
              <select class="form-select" v-model="trekForm.staff_id">
                <option :value="null">Unassigned</option>
                <option v-for="s in staff" :key="s.id" :value="s.id">{{ s.name }}</option>
              </select>
            </div>
            <div class="col-12"><label class="form-label">Instructions</label><input type="text" class="form-control" v-model="trekForm.instructions" placeholder="Optional trek instructions"></div>
            <div class="col-12 mt-2 d-flex gap-2">
              <button type="submit" class="btn btn-primary btn-sm">{{ trekForm.id ? 'Update Trek' : 'Create Trek' }}</button>
              <button v-if="trekForm.id" type="button" class="btn btn-secondary btn-sm" @click="trekForm = emptyTrekForm()">Cancel Edit</button>
            </div>
          </form>
        </div>
      </div>

      <div class="table-responsive">
        <table class="table table-bordered table-sm bg-white align-middle">
          <thead class="table-light"><tr><th>Name</th><th>Location</th><th>Difficulty</th><th>Days</th><th>Slots</th><th>Dates</th><th>Status</th><th>Staff</th><th>Actions</th></tr></thead>
          <tbody>
            <tr v-for="t in treks" :key="t.id">
              <td>{{ t.name }}</td><td>{{ t.location }}</td><td>{{ t.difficulty }}</td><td>{{ t.duration }}</td>
              <td>{{ t.available_slots }}</td><td class="small">{{ t.start_date }} to {{ t.end_date }}</td>
              <td><span class="badge bg-secondary">{{ t.status }}</span></td><td>{{ t.staff_name || 'Unassigned' }}</td>
              <td class="d-flex gap-1">
                <button class="btn btn-outline-primary btn-sm" @click="trekForm = { ...t }">Edit</button>
                <button class="btn btn-outline-danger btn-sm" @click="deleteTrek(t.id)">Delete</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div v-if="tab === 'users'">
      <div class="card mb-4">
        <div class="card-header"><strong>Add Trek Staff</strong></div>
        <div class="card-body">
          <form @submit.prevent="createStaff" class="row g-2">
            <div class="col-md-3"><input type="text" class="form-control" placeholder="Name" v-model="staffForm.name" required></div>
            <div class="col-md-3"><input type="email" class="form-control" placeholder="Email" v-model="staffForm.email" required></div>
            <div class="col-md-2"><input type="text" class="form-control" placeholder="Phone" v-model="staffForm.phone"></div>
            <div class="col-md-2"><input type="password" class="form-control" placeholder="Password (8+)" minlength="8" v-model="staffForm.password" required></div>
            <div class="col-md-2"><button type="submit" class="btn btn-primary w-100">Add Staff</button></div>
          </form>
        </div>
      </div>
      <div class="table-responsive">
        <table class="table table-bordered table-sm bg-white align-middle">
          <thead class="table-light"><tr><th>ID</th><th>Name</th><th>Email</th><th>Role</th><th>Phone</th><th>Status</th><th>Action</th></tr></thead>
          <tbody>
            <tr v-for="u in users" :key="u.id">
              <td>{{ u.id }}</td><td>{{ u.name }}</td><td>{{ u.email }}</td>
              <td><span class="badge bg-info text-dark">{{ u.role }}</span></td><td>{{ u.phone || '-' }}</td>
              <td><span class="badge" :class="u.is_blacklisted ? 'bg-danger' : 'bg-success'">{{ u.is_blacklisted ? 'Blacklisted' : 'Active' }}</span></td>
              <td><button class="btn btn-sm" :class="u.is_blacklisted ? 'btn-outline-success' : 'btn-outline-danger'" @click="toggleBlacklist(u)">{{ u.is_blacklisted ? 'Activate' : 'Blacklist' }}</button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div v-if="tab === 'bookings'">
      <div class="table-responsive">
        <table class="table table-bordered table-sm bg-white align-middle">
          <thead class="table-light"><tr><th>ID</th><th>Trekker</th><th>Trek</th><th>Location</th><th>Dates</th><th>Status</th></tr></thead>
          <tbody>
            <tr v-for="b in bookings" :key="b.id">
              <td>{{ b.id }}</td><td>{{ b.user_name }} ({{ b.user_email }})</td><td>{{ b.trek_name }}</td>
              <td>{{ b.trek_location }}</td><td class="small">{{ b.trek_start_date }} to {{ b.trek_end_date }}</td>
              <td><span class="badge bg-secondary">{{ b.status }}</span></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div v-if="tab === 'search'">
      <div class="card mb-4">
        <div class="card-header"><strong>Search Users, Staff & Treks</strong></div>
        <div class="card-body">
          <form @submit.prevent="runSearch" class="d-flex gap-2 mb-3">
            <input type="text" class="form-control" v-model="searchQuery" placeholder="Search by name, email, location, or difficulty...">
            <button type="submit" class="btn btn-primary">Search</button>
          </form>
          <div v-if="searchResults" class="row g-3">
            <div class="col-md-4"><h6>Trekkers ({{ searchResults.users.length }})</h6><ul class="list-group list-group-flush"><li class="list-group-item small" v-for="u in searchResults.users" :key="u.id">{{ u.name }} - {{ u.email }}</li></ul></div>
            <div class="col-md-4"><h6>Staff ({{ searchResults.staff.length }})</h6><ul class="list-group list-group-flush"><li class="list-group-item small" v-for="s in searchResults.staff" :key="s.id">{{ s.name }} - {{ s.email }}</li></ul></div>
            <div class="col-md-4"><h6>Treks ({{ searchResults.treks.length }})</h6><ul class="list-group list-group-flush"><li class="list-group-item small" v-for="t in searchResults.treks" :key="t.id">{{ t.name }} ({{ t.location }})</li></ul></div>
          </div>
        </div>
      </div>
      <div class="card" v-if="reports">
        <div class="card-header"><strong>Trekking Statistics</strong></div>
        <div class="card-body">
          <p class="mb-2"><strong>Treks by Status:</strong> <span v-for="(cnt, st) in reports.treks_by_status" :key="st" class="badge bg-secondary me-2">{{ st }}: {{ cnt }}</span></p>
          <table class="table table-sm table-bordered mb-3">
            <thead><tr><th>Trek</th><th>Location</th><th>Bookings</th></tr></thead>
            <tbody><tr v-for="p in reports.popular_treks" :key="p.name"><td>{{ p.name }}</td><td>{{ p.location }}</td><td>{{ p.bookings }}</td></tr></tbody>
          </table>
          <div style="max-width: 600px;" v-if="reports.popular_treks.length">
            <canvas ref="chartCanvas"></canvas>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
