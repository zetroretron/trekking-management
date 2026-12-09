<script setup>
import { onMounted, ref } from "vue";
import { api } from "../api.js";

const emit = defineEmits(["notify", "error"]);
const treks = ref([]);
const selected = ref(null);

async function loadTreks() {
  const data = await api("/api/staff/treks");
  treks.value = data.treks;
}

onMounted(loadTreks);

async function loadParticipants(trekId) {
  selected.value = await api(`/api/staff/treks/${trekId}/participants`);
}

async function saveTrek(t) {
  try {
    await api(`/api/staff/treks/${t.id}`, {
      method: "PUT",
      body: JSON.stringify({ available_slots: t.available_slots, status: t.status }),
    });
    emit("notify", "Trek updated");
    await loadTreks();
    if (selected.value?.trek.id === t.id) await loadParticipants(t.id);
  } catch (e) {
    emit("error", e.message);
  }
}

async function updateParticipant(bookingId, status) {
  try {
    await api(`/api/staff/bookings/${bookingId}`, {
      method: "PUT",
      body: JSON.stringify({ status }),
    });
    emit("notify", "Participant status updated");
    await loadTreks();
    if (selected.value) await loadParticipants(selected.value.trek.id);
  } catch (e) {
    emit("error", e.message);
  }
}
</script>

<template>
  <div>
    <h5 class="mb-3">Assigned Treks</h5>
    <div class="table-responsive mb-4">
      <table class="table table-bordered table-sm bg-white align-middle">
        <thead class="table-light">
          <tr><th>Trek</th><th>Location</th><th>Dates</th><th>Registered</th><th>Available Slots</th><th>Status</th><th>Actions</th></tr>
        </thead>
        <tbody>
          <tr v-for="t in treks" :key="t.id">
            <td>{{ t.name }}</td><td>{{ t.location }}</td><td class="small">{{ t.start_date }} to {{ t.end_date }}</td>
            <td>{{ t.registered_count }} booked / {{ t.completed_count }} done</td>
            <td style="width: 110px;"><input type="number" min="0" class="form-control form-control-sm" v-model.number="t.available_slots"></td>
            <td style="width: 140px;">
              <select class="form-select form-select-sm" v-model="t.status">
                <option>Open</option><option>Closed</option><option>Completed</option>
              </select>
            </td>
            <td class="d-flex gap-1">
              <button class="btn btn-primary btn-sm" @click="saveTrek(t)">Save</button>
              <button class="btn btn-outline-secondary btn-sm" @click="loadParticipants(t.id)">Participants</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="card" v-if="selected">
      <div class="card-header"><strong>Participants for {{ selected.trek.name }}</strong></div>
      <div class="card-body">
        <table class="table table-sm table-bordered mb-0">
          <thead><tr><th>Trekker</th><th>Email</th><th>Status</th><th>Actions</th></tr></thead>
          <tbody>
            <tr v-for="p in selected.participants" :key="p.id">
              <td>{{ p.user_name }}</td><td>{{ p.user_email }}</td>
              <td><span class="badge bg-secondary">{{ p.status }}</span></td>
              <td class="d-flex gap-1">
                <button class="btn btn-success btn-sm" :disabled="p.status === 'Completed'" @click="updateParticipant(p.id, 'Completed')">Mark Completed</button>
                <button class="btn btn-outline-danger btn-sm" :disabled="p.status === 'Cancelled'" @click="updateParticipant(p.id, 'Cancelled')">Cancel</button>
              </td>
            </tr>
            <tr v-if="selected.participants.length === 0">
              <td colspan="4" class="text-muted text-center">No participants yet.</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
