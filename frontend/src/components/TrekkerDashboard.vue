<script setup>
import { onMounted, ref } from "vue";
import { api } from "../api.js";

const props = defineProps(["user"]);
const emit = defineEmits(["user-updated", "notify", "error"]);

const tab = ref("browse");
const treks = ref([]);
const bookings = ref([]);
const filter = ref({ q: "", location: "", difficulty: "", max_duration: "" });
const profileForm = ref({ name: props.user?.name || "", phone: props.user?.phone || "", password: "" });
const exporting = ref(false);

async function loadTreks() {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(filter.value)) {
    if (v) params.set(k, v);
  }
  const data = await api(`/api/trekker/treks?${params.toString()}`);
  treks.value = data.treks;
}

async function loadBookings() {
  const data = await api("/api/trekker/bookings");
  bookings.value = data.bookings;
}

function activeBooking(trekId) {
  return bookings.value.find((b) => b.trek_id === trekId && b.status === "Booked");
}

onMounted(() => {
  loadTreks();
  loadBookings();
});

async function bookTrek(trekId) {
  try {
    await api("/api/trekker/bookings", { method: "POST", body: JSON.stringify({ trek_id: trekId }) });
    emit("notify", "Trek booked successfully");
    await Promise.all([loadTreks(), loadBookings()]);
  } catch (e) {
    emit("error", e.message);
  }
}

async function cancelBooking(bookingId) {
  try {
    await api(`/api/trekker/bookings/${bookingId}/cancel`, { method: "POST" });
    emit("notify", "Booking cancelled");
    await Promise.all([loadTreks(), loadBookings()]);
  } catch (e) {
    emit("error", e.message);
  }
}

async function saveProfile() {
  try {
    const data = await api("/api/trekker/profile", { method: "PUT", body: JSON.stringify(profileForm.value) });
    profileForm.value.password = "";
    emit("user-updated", data.user);
    emit("notify", "Profile updated");
  } catch (e) {
    emit("error", e.message);
  }
}

async function exportCsv() {
  exporting.value = true;
  try {
    const start = await api("/api/trekker/exports", { method: "POST" });
    for (let i = 0; i < 20; i++) {
      await new Promise((r) => setTimeout(r, 500));
      const st = await api(`/api/trekker/exports/${start.task_id}`);
      if (st.status === "SUCCESS") {
        emit("notify", "CSV export is ready and downloading.");
        window.location.href = `/api/trekker/exports/${start.task_id}/download`;
        return;
      }
      if (st.status === "FAILURE") throw new Error(st.error || "CSV export failed");
    }
    throw new Error("CSV export timed out. Make sure Celery worker is running.");
  } catch (e) {
    emit("error", e.message);
  } finally {
    exporting.value = false;
  }
}
</script>

<template>
  <div>
    <ul class="nav nav-tabs mb-3">
      <li class="nav-item" v-for="t in ['browse', 'bookings', 'profile']" :key="t">
        <button class="nav-link" :class="{ active: tab === t }" @click="tab = t">
          {{ t === 'browse' ? 'Available Treks' : t === 'bookings' ? 'My Bookings & History' : 'Profile' }}
        </button>
      </li>
    </ul>

    <div v-if="tab === 'browse'">
      <form @submit.prevent="loadTreks" class="row g-2 mb-3">
        <div class="col-md-3"><input type="text" class="form-control" v-model="filter.q" placeholder="Search trek or location..."></div>
        <div class="col-md-3"><input type="text" class="form-control" v-model="filter.location" placeholder="Filter by location"></div>
        <div class="col-md-2"><select class="form-select" v-model="filter.difficulty"><option value="">All Difficulties</option><option>Easy</option><option>Moderate</option><option>Hard</option></select></div>
        <div class="col-md-2"><input type="number" min="1" class="form-control" v-model="filter.max_duration" placeholder="Max days"></div>
        <div class="col-md-2"><button type="submit" class="btn btn-primary w-100">Filter</button></div>
      </form>
      <div class="table-responsive">
        <table class="table table-bordered table-sm bg-white align-middle">
          <thead class="table-light"><tr><th>Name</th><th>Location</th><th>Difficulty</th><th>Days</th><th>Slots</th><th>Dates</th><th>Action</th></tr></thead>
          <tbody>
            <tr v-for="t in treks" :key="t.id">
              <td>{{ t.name }}</td><td>{{ t.location }}</td><td>{{ t.difficulty }}</td><td>{{ t.duration }}</td>
              <td>{{ t.available_slots }}</td><td class="small">{{ t.start_date }} to {{ t.end_date }}</td>
              <td>
                <div v-if="activeBooking(t.id)" class="d-flex gap-1">
                  <button class="btn btn-secondary btn-sm" disabled>Booked</button>
                  <button class="btn btn-outline-danger btn-sm" @click="cancelBooking(activeBooking(t.id).id)">Cancel</button>
                </div>
                <button v-else class="btn btn-success btn-sm" :disabled="t.available_slots <= 0" @click="bookTrek(t.id)">Book</button>
              </td>
            </tr>
            <tr v-if="treks.length === 0"><td colspan="7" class="text-center text-muted">No open treks match your filters.</td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <div v-if="tab === 'bookings'">
      <div class="d-flex justify-content-between align-items-center mb-3">
        <h5 class="mb-0">My Bookings & Trekking History</h5>
        <button class="btn btn-outline-primary btn-sm" :disabled="exporting" @click="exportCsv">
          {{ exporting ? 'Exporting CSV...' : 'Export Booking History (CSV)' }}
        </button>
      </div>
      <div class="table-responsive">
        <table class="table table-bordered table-sm bg-white align-middle">
          <thead class="table-light"><tr><th>Trek</th><th>Location</th><th>Dates</th><th>Booking Status</th><th>Action</th></tr></thead>
          <tbody>
            <tr v-for="b in bookings" :key="b.id">
              <td>{{ b.trek_name }}</td><td>{{ b.trek_location }}</td><td class="small">{{ b.trek_start_date }} to {{ b.trek_end_date }}</td>
              <td><span class="badge bg-secondary">{{ b.status }}</span></td>
              <td><button v-if="b.status === 'Booked'" class="btn btn-outline-danger btn-sm" @click="cancelBooking(b.id)">Cancel</button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div v-if="tab === 'profile'" class="card" style="max-width: 480px;">
      <div class="card-header"><strong>Edit Profile</strong></div>
      <div class="card-body">
        <form @submit.prevent="saveProfile">
          <div class="mb-2"><label class="form-label">Name</label><input type="text" class="form-control" v-model="profileForm.name" required></div>
          <div class="mb-2"><label class="form-label">Phone</label><input type="text" class="form-control" v-model="profileForm.phone"></div>
          <div class="mb-3"><label class="form-label">New Password (leave blank to keep current)</label><input type="password" class="form-control" minlength="8" v-model="profileForm.password"></div>
          <button type="submit" class="btn btn-primary btn-sm">Update Profile</button>
        </form>
      </div>
    </div>
  </div>
</template>
