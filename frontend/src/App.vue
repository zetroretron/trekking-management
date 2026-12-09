<script setup>
import { ref, watch } from "vue";
import { useRouter } from "vue-router";
import { api, authState } from "./api.js";

const router = useRouter();
const message = ref("");
const error = ref("");
const notifications = ref([]);

async function loadNotifications() {
  if (!authState.user) {
    notifications.value = [];
    return;
  }
  try {
    const data = await api("/api/notifications");
    notifications.value = data.notifications;
  } catch {
    notifications.value = [];
  }
}

watch(() => authState.user, loadNotifications, { immediate: true });

async function dismissNotification(id) {
  await api(`/api/notifications/${id}/read`, { method: "POST" });
  notifications.value = notifications.value.filter((n) => n.id !== id);
}

function setMessage(msg) {
  error.value = "";
  message.value = msg;
}

function setError(err) {
  message.value = "";
  error.value = err;
}

function onLoggedIn(user) {
  message.value = "";
  error.value = "";
  authState.user = user;
  authState.checked = true;
  router.push(`/${user.role}`);
}

async function logout() {
  await api("/api/logout", { method: "POST" });
  authState.user = null;
  notifications.value = [];
  message.value = "";
  error.value = "";
  router.push("/login");
}
</script>

<template>
  <nav class="navbar navbar-expand-lg navbar-dark bg-dark mb-4">
    <div class="container" style="max-width: 1120px;">
      <span class="navbar-brand mb-0 h1">Trekking Management</span>
      <div v-if="authState.user" class="d-flex align-items-center gap-3 text-white">
        <span class="small">{{ authState.user.name }} ({{ authState.user.role }})</span>
        <button class="btn btn-outline-light btn-sm" @click="logout">Logout</button>
      </div>
    </div>
  </nav>

  <div class="container pb-5" style="max-width: 1120px;">
    <div
      v-for="n in notifications"
      :key="n.id"
      class="alert alert-warning alert-dismissible fade show"
      role="alert"
    >
      {{ n.message }}
      <button type="button" class="btn-close" @click="dismissNotification(n.id)"></button>
    </div>

    <div v-if="message" class="alert alert-success alert-dismissible fade show" role="alert">
      {{ message }}
      <button type="button" class="btn-close" @click="message = ''"></button>
    </div>
    <div v-if="error" class="alert alert-danger alert-dismissible fade show" role="alert">
      {{ error }}
      <button type="button" class="btn-close" @click="error = ''"></button>
    </div>

    <router-view
      :user="authState.user"
      @logged-in="onLoggedIn"
      @user-updated="authState.user = $event"
      @notify="setMessage"
      @error="setError"
    />
  </div>
</template>
