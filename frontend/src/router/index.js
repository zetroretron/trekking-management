import { createRouter, createWebHistory } from "vue-router";
import { api, authState } from "../api.js";
import AuthView from "../components/AuthView.vue";
import AdminDashboard from "../components/AdminDashboard.vue";
import StaffDashboard from "../components/StaffDashboard.vue";
import TrekkerDashboard from "../components/TrekkerDashboard.vue";

const routes = [
  { path: "/", redirect: "/login" },
  { path: "/login", component: AuthView },
  { path: "/register", component: AuthView },
  { path: "/admin", component: AdminDashboard, meta: { role: "admin" } },
  { path: "/staff", component: StaffDashboard, meta: { role: "staff" } },
  { path: "/trekker", component: TrekkerDashboard, meta: { role: "trekker" } },
];

const router = createRouter({
  history: createWebHistory(),
  routes,
});

router.beforeEach(async (to) => {
  if (!authState.checked) {
    try {
      const data = await api("/api/me");
      authState.user = data.user;
    } catch {
      authState.user = null;
    }
    authState.checked = true;
  }

  if (to.meta.role) {
    if (!authState.user) return "/login";
    if (authState.user.role !== to.meta.role) return `/${authState.user.role}`;
  }

  if ((to.path === "/login" || to.path === "/register") && authState.user) {
    return `/${authState.user.role}`;
  }
});

export default router;
