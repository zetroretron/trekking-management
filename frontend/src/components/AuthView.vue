<script setup>
import { computed, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "../api.js";

const emit = defineEmits(["logged-in", "notify", "error"]);
const route = useRoute();
const router = useRouter();

const isRegister = computed(() => route.path === "/register");
const loginForm = ref({ email: "", password: "" });
const registerForm = ref({ name: "", email: "", phone: "", password: "" });

async function login() {
  try {
    const data = await api("/api/login", {
      method: "POST",
      body: JSON.stringify(loginForm.value),
    });
    loginForm.value.password = "";
    emit("logged-in", data.user);
  } catch (e) {
    emit("error", e.message);
  }
}

async function register() {
  try {
    await api("/api/register", {
      method: "POST",
      body: JSON.stringify(registerForm.value),
    });
    registerForm.value = { name: "", email: "", phone: "", password: "" };
    emit("notify", "Registration successful. Please log in.");
    router.push("/login");
  } catch (e) {
    emit("error", e.message);
  }
}
</script>

<template>
  <div class="mx-auto" style="max-width: 460px;">
    <div class="card" v-if="!isRegister">
      <div class="card-header"><strong>Login</strong> (Admin / Staff / Trekker)</div>
      <div class="card-body">
        <form @submit.prevent="login">
          <div class="mb-3">
            <label class="form-label">Email</label>
            <input type="email" class="form-control" v-model="loginForm.email" required>
          </div>
          <div class="mb-3">
            <label class="form-label">Password</label>
            <input type="password" class="form-control" v-model="loginForm.password" required>
          </div>
          <button type="submit" class="btn btn-primary w-100">Login</button>
        </form>
        <div class="text-center mt-3 small">
          New trekker? <router-link to="/register">Create an account</router-link>
        </div>
      </div>
    </div>

    <div class="card" v-else>
      <div class="card-header"><strong>Trekker Registration</strong></div>
      <div class="card-body">
        <form @submit.prevent="register">
          <div class="mb-2">
            <label class="form-label">Full Name</label>
            <input type="text" class="form-control" v-model="registerForm.name" required>
          </div>
          <div class="mb-2">
            <label class="form-label">Email</label>
            <input type="email" class="form-control" v-model="registerForm.email" required>
          </div>
          <div class="mb-2">
            <label class="form-label">Phone (optional)</label>
            <input type="text" class="form-control" v-model="registerForm.phone">
          </div>
          <div class="mb-3">
            <label class="form-label">Password (min 8 characters)</label>
            <input type="password" class="form-control" v-model="registerForm.password" minlength="8" required>
          </div>
          <button type="submit" class="btn btn-success w-100">Register</button>
        </form>
        <div class="text-center mt-3 small">
          Already registered? <router-link to="/login">Back to Login</router-link>
        </div>
      </div>
    </div>
  </div>
</template>
