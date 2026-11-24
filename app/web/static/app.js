(() => {
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

  // ---------- Toast ----------
  const toastEl = $("#toast");
  let toastTimer;
  function toast(message, isError = false) {
    toastEl.textContent = message;
    toastEl.classList.toggle("is-error", isError);
    toastEl.classList.add("is-visible");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove("is-visible"), 2600);
  }

  // Mensaje que sobrevive a una redirección (ej: "Entry publicada").
  try {
    const flash = sessionStorage.getItem("flash");
    if (flash) { sessionStorage.removeItem("flash"); setTimeout(() => toast(flash), 150); }
  } catch (e) {}
  function redirectWithFlash(url, message) {
    try { sessionStorage.setItem("flash", message); } catch (e) {}
    window.location.href = url;
  }

  // ---------- Sesión ----------
  // La sesión es una cookie httpOnly que setea el server: el JS no la toca.
  // Si una llamada devuelve 401 (sesión vencida), mandamos a /login y volvemos acá.
  function goToLogin() {
    const next = window.location.pathname + window.location.search;
    redirectWithFlash(`/login?next=${encodeURIComponent(next)}`, "Tu sesión venció, volvé a entrar");
  }

  async function api(url, { method = "GET", json, form } = {}) {
    const options = { method, headers: {} };
    if (json !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(json);
    } else if (form !== undefined) {
      options.body = new URLSearchParams(form);
    }
    const res = await fetch(url, options);
    const body = res.status === 204 ? {} : await res.json().catch(() => ({}));
    return { res, body };
  }

  $$("[data-logout]").forEach((btn) =>
    btn.addEventListener("click", async () => {
      await api("/api/v1/auth/logout", { method: "POST" });
      redirectWithFlash("/", "Sesión cerrada");
    })
  );

  // Cerrar el menú de usuario al hacer click afuera o con Escape.
  const userMenu = $(".user-menu");
  if (userMenu) {
    document.addEventListener("click", (e) => { if (!userMenu.contains(e.target)) userMenu.open = false; });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") userMenu.open = false; });
  }

  // ---------- Errores de formularios ----------
  function clearErrors(form) {
    $$(".field.has-error", form).forEach((f) => f.classList.remove("has-error"));
    $$("[data-error-for]", form).forEach((p) => (p.textContent = ""));
    const general = $("#form-error", form);
    if (general) general.textContent = "";
  }
  function showError(form, field, message) {
    const p = $(`[data-error-for="${field}"]`, form);
    if (!p) return false;
    p.textContent = message;
    p.closest(".field").classList.add("has-error");
    return true;
  }
  function humanize(err) {
    const msg = err.msg.replace(/^Value error, /, "");
    const map = {
      string_too_short: `Muy corto (mínimo ${err.ctx?.min_length} caracteres)`,
      string_too_long: `Muy largo (máximo ${err.ctx?.max_length} caracteres)`,
      url_parsing: "No parece una URL válida (tiene que empezar con http:// o https://)",
      url_scheme: "La URL tiene que empezar con http:// o https://",
      missing: "Este campo es obligatorio",
      value_error: msg.includes("email") ? "No parece un email válido" : msg,
    };
    return map[err.type] || msg;
  }
  /** Muestra los errores de la API en los campos. Devuelve true si pudo ubicarlos. */
  function showApiErrors(form, res, body) {
    // 422 de Pydantic: [{loc: ["body", "campo"], msg, type}, ...]
    if (res.status === 422 && Array.isArray(body.detail)) {
      let first = null;
      body.detail.forEach((err) => {
        const field = err.loc?.[err.loc.length - 1];
        if (showError(form, field, humanize(err)) && !first) first = field;
      });
      if (first) form.elements[first]?.focus?.();
      return Boolean(first);
    }
    // Errores propios: {detail: {field, msg}}
    if (body.detail && typeof body.detail === "object" && body.detail.field) {
      showError(form, body.detail.field, body.detail.msg);
      form.elements[body.detail.field]?.focus?.();
      return true;
    }
    return false;
  }
  function generalError(form, message) {
    const general = $("#form-error", form);
    if (general) general.textContent = message;
    else toast(message, true);
  }
  function detailText(body, fallback) {
    return typeof body.detail === "string" ? body.detail : fallback;
  }

  // ---------- Login / registro ----------
  const authForm = $("#auth-form");
  if (authForm) {
    const isLogin = authForm.dataset.mode === "login";
    const preview = $("#username-preview");
    if (preview) {
      authForm.elements.username.addEventListener("input", (e) => {
        e.target.value = e.target.value.toLowerCase().replace(/\s/g, "");
        preview.textContent = e.target.value || "tu_usuario";
      });
    }
    authForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearErrors(authForm);
      const data = Object.fromEntries(new FormData(authForm));
      const submit = $('button[type="submit"]', authForm);
      submit.disabled = true;
      try {
        const { res, body } = isLogin
          ? await api("/api/v1/auth/login", { method: "POST", form: { username: data.username, password: data.password } })
          : await api("/api/v1/auth/register", {
              method: "POST",
              json: { ...data, display_name: data.display_name || null },
            });
        if (res.ok) {
          const name = body.user?.display_name || body.user?.username;
          redirectWithFlash(authForm.dataset.next || "/", isLogin ? `¡Hola de nuevo, ${name}!` : `¡Bienvenido, ${name}!`);
          return;
        }
        if (!showApiErrors(authForm, res, body)) generalError(authForm, detailText(body, "Algo salió mal"));
      } catch (err) {
        generalError(authForm, "No se pudo conectar con el servidor");
      }
      submit.disabled = false;
    });
  }

  // ---------- Ajustes ----------
  const profileForm = $("#profile-form");
  profileForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearErrors(profileForm);
    const data = Object.fromEntries(new FormData(profileForm));
    const { res, body } = await api("/api/v1/users/me", { method: "PATCH", json: data });
    if (res.ok) return redirectWithFlash(window.location.pathname, "Perfil actualizado");
    if (res.status === 401) return goToLogin();
    if (!showApiErrors(profileForm, res, body)) toast(detailText(body, "No se pudo guardar"), true);
  });

  const passwordForm = $("#password-form");
  passwordForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearErrors(passwordForm);
    const data = Object.fromEntries(new FormData(passwordForm));
    const { res, body } = await api("/api/v1/users/me/password", { method: "PUT", json: data });
    if (res.ok) { passwordForm.reset(); return toast("Contraseña actualizada"); }
    if (res.status === 401) return goToLogin();
    if (!showApiErrors(passwordForm, res, body)) toast(detailText(body, "No se pudo cambiar"), true);
  });

  // ---------- Tema claro / oscuro ----------
  $("#theme-toggle")?.addEventListener("click", () => {
    const root = document.documentElement;
    const isDark = root.dataset.theme
      ? root.dataset.theme === "dark"
      : matchMedia("(prefers-color-scheme: dark)").matches;
    root.dataset.theme = isDark ? "light" : "dark";
    try { localStorage.setItem("theme", root.dataset.theme); } catch (e) {}
  });

  // ---------- Atajos de teclado ----------
  const typing = () => /input|textarea|select/i.test(document.activeElement.tagName);
  const search = $("#search");
  document.addEventListener("keydown", (e) => {
    if (e.key === "/" && search && !typing()) {
      e.preventDefault();
      search.focus();
      search.select();
    }
  });
  // Flechas para cambiar de mes en el calendario
  document.addEventListener("keydown", (e) => {
    if (e.altKey || e.ctrlKey || e.metaKey || typing()) return;
    const link = $(`[data-hotkey="${e.key}"]`);
    if (link) window.location.href = link.href;
  });

  // ---------- Resaltado de código + copiar ----------
  if (window.hljs) {
    $$(".code pre code").forEach((el) => {
      const lang = [...el.classList].find((c) => c.startsWith("language-"))?.slice(9);
      if (lang && !hljs.getLanguage(lang)) el.className = ""; // lenguaje desconocido -> autodetectar
      hljs.highlightElement(el);
    });
  }
  $$("[data-copy]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const code = btn.closest(".code").querySelector("code").innerText;
      try {
        await navigator.clipboard.writeText(code);
        btn.textContent = "¡Copiado!";
      } catch (e) {
        btn.textContent = "No se pudo copiar";
      }
      setTimeout(() => (btn.textContent = "Copiar"), 1600);
    });
  });

  // ---------- Borrar ----------
  $$("[data-delete]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!confirm("¿Borrar esta entry? No se puede deshacer.")) return;
      btn.disabled = true;
      const { res, body } = await api(`/api/v1/entries/${encodeURIComponent(btn.dataset.delete)}`, { method: "DELETE" });
      if (res.ok) return redirectWithFlash("/", "Entry borrada");
      if (res.status === 401) return goToLogin();
      btn.disabled = false;
      toast(detailText(body, "No se pudo borrar"), true);
    });
  });

  // ---------- Formulario de entry ----------
  const form = $("#entry-form");
  if (!form) return;

  // Input de tags con chips
  const tagBox = $("#tag-input");
  const tagText = $("#tags-input");
  const tagHidden = $("#tags-hidden");
  let tags = tagHidden.value ? tagHidden.value.split(",").filter(Boolean) : [];

  function renderTags() {
    $$(".tag-chip", tagBox).forEach((el) => el.remove());
    tags.forEach((name, i) => {
      const chip = document.createElement("span");
      chip.className = "tag-chip";
      chip.textContent = name;
      const x = document.createElement("button");
      x.type = "button";
      x.setAttribute("aria-label", `Quitar ${name}`);
      x.textContent = "×";
      x.addEventListener("click", () => { tags.splice(i, 1); renderTags(); });
      chip.append(x);
      tagBox.insertBefore(chip, tagText);
    });
    tagHidden.value = tags.join(",");
  }
  function addTag(raw) {
    raw.split(",").map((t) => t.trim().toLowerCase().replace(/^#/, "")).filter(Boolean).forEach((t) => {
      if (!tags.includes(t)) tags.push(t);
    });
    tagText.value = "";
    renderTags();
  }
  tagText.addEventListener("keydown", (e) => {
    if ((e.key === "Enter" || e.key === ",") && tagText.value.trim()) {
      e.preventDefault();
      addTag(tagText.value);
    } else if (e.key === "Enter") {
      e.preventDefault();
    } else if (e.key === "Backspace" && !tagText.value && tags.length) {
      tags.pop();
      renderTags();
    }
  });
  tagText.addEventListener("blur", () => tagText.value.trim() && addTag(tagText.value));
  tagText.addEventListener("input", () => {
    // Elegir una opción del datalist la agrega directo.
    if ([...$("#tags-list").options].some((o) => o.value === tagText.value)) addTag(tagText.value);
  });
  tagBox.addEventListener("click", (e) => e.target === tagBox && tagText.focus());
  renderTags();

  // Ctrl/Cmd + Enter publica
  form.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) form.requestSubmit();
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (tagText.value.trim()) addTag(tagText.value);
    clearErrors(form);

    const data = Object.fromEntries(new FormData(form));
    const payload = {
      title: data.title,
      content: data.content,
      code_snippet: data.code_snippet || null,
      language: data.language || null,
      difficulty: data.difficulty,
      reference_url: data.reference_url || null,
      learned_on: data.learned_on || null,
      tags,
    };

    const submit = $('button[type="submit"]', form);
    submit.disabled = true;
    try {
      const { res, body } = await api(form.dataset.action, { method: form.dataset.method, json: payload });
      if (res.ok) {
        redirectWithFlash(`/e/${body.slug}`, form.dataset.method === "POST" ? "¡Entry publicada!" : "Cambios guardados");
        return;
      }
      if (res.status === 401) {
        // No redirigimos para no perder lo escrito: que entre en otra pestaña y vuelva a publicar.
        window.open("/login", "_blank");
        toast("Tu sesión venció. Entrá en la pestaña nueva y volvé a publicar", true);
      } else if (showApiErrors(form, res, body)) toast("Revisá los campos marcados", true);
      else toast(detailText(body, "Algo salió mal"), true);
    } catch (err) {
      toast("No se pudo conectar con el servidor", true);
    }
    submit.disabled = false;
  });
})();
