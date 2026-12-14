/*
 * CoverAutomatic dashboard card.
 *
 *   type: custom:cover-automatic-card
 *   title: Volets            # optional
 *   covers:                  # optional, default: every managed cover
 *     - cover.volet_du_salon
 *   show_rule: true          # optional
 *   show_auto: true          # optional (automation switch + resume button)
 *   show_temp: true          # optional (room temperature after the active rule)
 *   show_commands: true      # optional (open / stop / close buttons)
 *
 * Everything comes from the per-cover "Status" sensors of the integration
 * (their attributes carry the rule, target, pause end and the automation
 * switch), plus the live cover state for the position. No websocket calls,
 * so it works for non-admin users too.
 */
(() => {
  const CARD_TAG = "cover-automatic-card";
  const EDITOR_TAG = "cover-automatic-card-editor";
  if (customElements.get(CARD_TAG)) return;

  const I18N = {
    en: {
      no_covers: "No CoverAutomatic cover found. Is the integration set up (version 1.79 or later)?",
      no_rule: "No rule",
      resume: "Resume automation",
      auto: "Automation",
      safety: "Safety rule",
      room_temp: "Room temperature",
      sun: "Sun on the facade",
      info_sun: "Sun position (azimuth / elevation)",
      info_outdoor: "Outdoor temperature",
      info_solar: "Sunshine",
      target: "Target",
      remaining: "{m} min left",
      inverted: "Inverted cover: HA reports {raw}%",
      ed_title: "Title",
      ed_covers: "Covers (empty = all)",
      ed_show_rule: "Show the active rule",
      ed_show_auto: "Show the automation switch and the resume button",
      ed_show_temp: "Show the room temperature",
      ed_show_commands: "Show the open / stop / close buttons",
      cmd_open: "Open",
      cmd_stop: "Stop",
      cmd_close: "Close",
      cmd_again: "{cmd}: already requested, click to send again",
      desc: "Covers managed by CoverAutomatic: position, active rule and status.",
      scenario: "Scenario",
      master: "Automation",
      resume_all: "Resume all",
      resume_all_title: "End every pause (covers moved by hand)",
      wind: "Wind",
      wind_active: "Wind protection",
      paused: "paused",
      manual: "manual",
      locked: "locked",
      rearm: "Re-arm",
      rearm_all: "Re-arm all",
      to_rearm: "to re-arm",
      rearm_blocked: "Safety rule still active",
      render_error: "Display error, retrying…",
      ed_show_header: "Show the global part (scenario, automation, statuses)",
      missing: "Covers not found (not managed by CoverAutomatic?): {ids}",
    },
    de: {
      no_covers: "Kein CoverAutomatic-Rollladen gefunden. Ist die Integration eingerichtet (ab Version 1.79)?",
      no_rule: "Keine Regel",
      resume: "Automatik fortsetzen",
      auto: "Automatik",
      safety: "Sicherheitsregel",
      room_temp: "Raumtemperatur",
      sun: "Sonne auf der Fassade",
      info_sun: "Sonnenstand (Azimut / Höhe)",
      info_outdoor: "Außentemperatur",
      info_solar: "Besonnung",
      target: "Ziel",
      remaining: "noch {m} Min.",
      inverted: "Invertierter Rollladen: HA meldet {raw} %",
      ed_title: "Titel",
      ed_covers: "Rollläden (leer = alle)",
      ed_show_rule: "Aktive Regel anzeigen",
      ed_show_auto: "Automatik-Schalter und Fortsetzen-Knopf anzeigen",
      ed_show_temp: "Raumtemperatur anzeigen",
      ed_show_commands: "Tasten Öffnen / Stopp / Schließen anzeigen",
      cmd_open: "Öffnen",
      cmd_stop: "Stopp",
      cmd_close: "Schließen",
      cmd_again: "{cmd}: bereits angefordert, klicken zum erneuten Senden",
      desc: "Von CoverAutomatic gesteuerte Rollläden: Position, aktive Regel und Status.",
      scenario: "Szenario",
      master: "Automatik",
      resume_all: "Alle fortsetzen",
      resume_all_title: "Alle Pausen beenden (von Hand bewegte Rollläden)",
      wind: "Wind",
      wind_active: "Windschutz",
      paused: "pausiert",
      manual: "manuell",
      locked: "gesperrt",
      rearm: "Zurücksetzen",
      rearm_all: "Alle zurücksetzen",
      to_rearm: "zurückzusetzen",
      rearm_blocked: "Sicherheitsregel noch aktiv",
      render_error: "Anzeigefehler, neuer Versuch…",
      ed_show_header: "Globalen Teil anzeigen (Szenario, Automatik, Status)",
      missing: "Rollläden nicht gefunden (nicht von CoverAutomatic gesteuert?): {ids}",
    },
    fr: {
      no_covers: "Aucun volet CoverAutomatic trouvé. L'intégration est-elle installée (version 1.79 ou plus) ?",
      no_rule: "Aucune règle",
      resume: "Reprendre l'automatisation",
      auto: "Automatisation",
      safety: "Règle de sécurité",
      room_temp: "Température de la pièce",
      sun: "Soleil sur la façade",
      info_sun: "Position du soleil (azimut / élévation)",
      info_outdoor: "Température extérieure",
      info_solar: "Ensoleillement",
      target: "Cible",
      remaining: "encore {m} min",
      inverted: "Volet inversé : HA indique {raw} %",
      ed_title: "Titre",
      ed_covers: "Volets (vide = tous)",
      ed_show_rule: "Afficher la règle active",
      ed_show_auto: "Afficher l'interrupteur d'automatisation et le bouton de reprise",
      ed_show_temp: "Afficher la température de la pièce",
      ed_show_commands: "Afficher les boutons Ouvrir / Arrêter / Fermer",
      cmd_open: "Ouvrir",
      cmd_stop: "Arrêter",
      cmd_close: "Fermer",
      cmd_again: "{cmd} : déjà demandé, cliquer pour renvoyer",
      desc: "Volets gérés par CoverAutomatic : position, règle active et statut.",
      scenario: "Scénario",
      master: "Automatisation",
      resume_all: "Tout reprendre",
      resume_all_title: "Lever toutes les pauses (volets bougés à la main)",
      wind: "Vent",
      wind_active: "Protection vent",
      paused: "en pause",
      manual: "en manuel",
      locked: "verrouillé(s)",
      rearm: "Réarmer",
      rearm_all: "Tout réarmer",
      to_rearm: "à réarmer",
      rearm_blocked: "Règle de sécurité encore active",
      render_error: "Erreur d'affichage, nouvel essai…",
      ed_show_header: "Afficher la partie globale (scénario, automatisation, statuts)",
      missing: "Volets introuvables (non gérés par CoverAutomatic\u00A0?)\u00A0: {ids}",
    },
  };

  const lang = (hass) => {
    const l = ((hass && (hass.locale?.language || hass.language)) || "en").slice(0, 2);
    return I18N[l] ? l : "en";
  };
  const t = (hass, key) => I18N[lang(hass)][key] ?? I18N.en[key] ?? key;
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const STATUS_COLORS = {
    auto: "var(--success-color, #43a047)",
    paused: "var(--warning-color, #ff9800)",
    manual: "var(--secondary-text-color, #727272)",
    locked: "var(--error-color, #db4437)",
    venting: "var(--info-color, #039be5)",
    wind_protected: "var(--info-color, #039be5)",
    safety: "var(--error-color, #db4437)",
  };

  // Candidate sensor ids, cached per registry object (hass.entities only
  // changes when the entity registry does) instead of scanning every state
  // on every update.
  const _candidateCache = new WeakMap();
  function candidateIds(hass) {
    if (hass.entities) {
      let ids = _candidateCache.get(hass.entities);
      if (!ids) {
        ids = Object.values(hass.entities)
          .filter((e) => e && e.platform === "cover_automatic" && String(e.entity_id).startsWith("sensor."))
          .map((e) => e.entity_id);
        _candidateCache.set(hass.entities, ids);
      }
      return ids;
    }
    // Older frontends without the registry map: scan the states
    return Object.keys(hass.states).filter((eid) => eid.startsWith("sensor."));
  }

  // Status sensors of the integration, keyed by cover entity id.
  function findStatusSensors(hass) {
    const out = {};
    if (!hass || !hass.states) return out;
    for (const eid of candidateIds(hass)) {
      const st = hass.states[eid];
      const cover = st && st.attributes && st.attributes.cover_entity_id;
      if (cover) out[cover] = st;
    }
    return out;
  }

  // Global entities of the integration, keyed by their translation key
  const _globalCache = new WeakMap();
  const GLOBAL_KEYS = {
    scenario: "scenario", master_enabled: "master", wind_protection: "wind",
    covers_paused: "paused", covers_manual: "manual", covers_locked: "locked",
    safety_rearm: "rearm",
  };
  // Icon of each Home Assistant weather state (information line)
  const WEATHER_ICONS = {
    "clear-night": "mdi:weather-night", cloudy: "mdi:weather-cloudy", exceptional: "mdi:alert-circle-outline",
    fog: "mdi:weather-fog", hail: "mdi:weather-hail", lightning: "mdi:weather-lightning",
    "lightning-rainy": "mdi:weather-lightning-rainy", partlycloudy: "mdi:weather-partly-cloudy",
    pouring: "mdi:weather-pouring", rainy: "mdi:weather-rainy", snowy: "mdi:weather-snowy",
    "snowy-rainy": "mdi:weather-snowy-rainy", sunny: "mdi:weather-sunny", windy: "mdi:weather-windy",
    "windy-variant": "mdi:weather-windy-variant",
  };
  function findGlobals(hass) {
    if (!hass || !hass.entities) return {};
    let out = _globalCache.get(hass.entities);
    if (!out) {
      out = {};
      for (const e of Object.values(hass.entities)) {
        if (!e || e.platform !== "cover_automatic") continue;
        const key = GLOBAL_KEYS[e.translation_key];
        if (key) out[key] = e.entity_id;
      }
      _globalCache.set(hass.entities, out);
    }
    return out;
  }

  const num = (v) => (v == null || v === "" || isNaN(Number(v)) ? null : Math.round(Number(v)));

  // Open / stop / close of a cover entity, like the Home Assistant tile: only
  // the commands the cover supports (supported_features bits), open disabled
  // when fully open or opening, close when fully closed or closing. They act
  // on the device itself (an inverted cover's displayed position is ignored).
  // always: the cover does not report its real position (option always_send),
  // the button is only dimmed and still sends the command.
  const COVER_COMMANDS = [
    { service: "open_cover", feature: 1, icon: "mdi:arrow-up", label: "cmd_open" },
    { service: "stop_cover", feature: 8, icon: "mdi:stop", label: "cmd_stop" },
    { service: "close_cover", feature: 2, icon: "mdi:arrow-down", label: "cmd_close" },
  ];
  function coverCommands(cover, always) {
    const attrs = (cover && cover.attributes) || {};
    const state = cover ? cover.state : "unavailable";
    const off = state === "unavailable";
    const features = attrs.supported_features;
    const pos = num(attrs.current_position);
    const fullyOpen = pos != null ? pos >= 100 : state === "open";
    const fullyClosed = pos != null ? pos <= 0 : state === "closed";
    const disabled = {
      open_cover: off || fullyOpen || state === "opening",
      stop_cover: off,
      close_cover: off || fullyClosed || state === "closing",
    };
    return COVER_COMMANDS
      .filter((c) => features == null || (Number(features) & c.feature))
      .map((c) => {
        const dim = !off && always && disabled[c.service];
        return { ...c, dim, disabled: disabled[c.service] && !dim };
      });
  }

  class CoverAutomaticCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this._config = {};
      this._hass = null;
      this._rowSigs = new Map();
      this._skeleton = "";
      this._timer = null;
      this.shadowRoot.addEventListener("click", (e) => this._onClick(e));
      this.shadowRoot.addEventListener("change", (e) => this._onChange(e));
    }

    static getConfigElement() {
      return document.createElement(EDITOR_TAG);
    }

    static getStubConfig() {
      return { show_header: true, show_rule: true, show_auto: true, show_temp: true, show_commands: true };
    }

    // Never throws on a questionable option (a thrown error shows a red
    // "Configuration error" card): odd values fall back to the defaults.
    setConfig(config) {
      const c = config && typeof config === "object" ? { ...config } : {};
      if (c.covers != null && !Array.isArray(c.covers)) c.covers = typeof c.covers === "string" ? [c.covers] : undefined;
      this._config = { show_header: true, show_rule: true, show_auto: true, show_temp: true, show_commands: true, ...c };
      this._skeleton = "";
      this._render();
    }

    // Home Assistant sets hass on every state change of the whole system:
    // redraw only when an entity shown on the card changed (the 30 s timer
    // still refreshes the card in any case).
    set hass(hass) {
      const old = this._hass;
      this._hass = hass;
      if (old && hass && this._watched && old.entities === hass.entities && lang(old) === lang(hass)
        && this._watched.every((id) => old.states[id] === hass.states[id])) return;
      this._render();
    }

    // Entities whose state the card displays.
    _collectWatched() {
      const hass = this._hass;
      if (!hass || !hass.states || !this._config) return null;
      const ids = new Set(["sun.sun"]);
      for (const r of this._rows()) {
        const a = r.status.attributes;
        ids.add(r.id).add(r.status.entity_id);
        if (a.auto_switch) ids.add(a.auto_switch);
        if (a.room_temp_sensor) ids.add(a.room_temp_sensor);
      }
      for (const id of Object.values(findGlobals(hass))) {
        ids.add(id);
        const a = (hass.states[id] || {}).attributes || {};
        for (const key of ["outdoor_temp_sensor", "weather_entity", "solar_sensor", "solar_threshold_entity", "wind_sensor"]) {
          if (a[key]) ids.add(a[key]);
        }
      }
      return [...ids];
    }

    // A failed render (unexpected state while HA reconnects...) must not
    // leave a broken card: show a short notice and retry on the next update.
    _render() {
      try {
        this._renderInner();
        this._watched = this._collectWatched();
      } catch (err) {
        console.error("cover-automatic-card:", err);
        this._watched = null;
        this._skeleton = "";
        if (this.shadowRoot) {
          this.shadowRoot.innerHTML = `<style>${STYLE}</style><ha-card><div class="rows no-title"><div class="empty">${esc(t(this._hass, "render_error"))}</div></div></ha-card>`;
        }
      }
    }

    get hass() {
      return this._hass;
    }

    connectedCallback() {
      // Pause countdown refresh: only rows whose text changes are redrawn
      this._timer = setInterval(() => this._render(), 30000);
    }

    disconnectedCallback() {
      clearInterval(this._timer);
      this._timer = null;
    }

    getCardSize() {
      return 1 + this._rows().length;
    }

    getGridOptions() {
      return { columns: 12, min_columns: 6 };
    }

    _rows() {
      return this._rowInfo().rows;
    }

    // Rows to show, plus the configured covers without a status sensor
    // (typo, cover no longer managed): listed in a warning, not hidden.
    _rowInfo() {
      const sensors = findStatusSensors(this._hass);
      const configured = Array.isArray(this._config.covers) && this._config.covers.length ? this._config.covers : null;
      const ids = configured
        ? configured.filter((id) => sensors[id])
        : Object.keys(sensors).sort((a, b) => this._name(a, sensors[a]).localeCompare(this._name(b, sensors[b])));
      const missing = configured ? configured.filter((id) => !sensors[id]) : [];
      return {
        rows: ids.map((id) => ({ id, status: sensors[id], cover: this._hass.states[id] })),
        missing,
        anySensor: Object.keys(sensors).length > 0,
      };
    }

    _name(id, status) {
      const cover = this._hass && this._hass.states[id];
      // CoverAutomatic name first (own name set in the panel, else the HA one)
      return status.attributes.cover_name || (cover && cover.attributes.friendly_name) || id;
    }

    _position(row) {
      const attrs = row.status.attributes;
      let rawVal = row.cover && row.cover.attributes ? row.cover.attributes.current_position : null;
      if (rawVal == null && row.cover) rawVal = { open: 100, closed: 0 }[row.cover.state] ?? null;
      const raw = num(rawVal);
      if (raw == null) return { pos: num(attrs.position), raw: null };
      return { pos: attrs.inverted ? 100 - raw : raw, raw };
    }

    _bar(pos, rawTarget) {
      const target = num(rawTarget);
      if (pos == null) return '<span class="dash">–</span>';
      const cur = pos ?? target;
      const diverges = pos != null && target != null && Math.abs(pos - target) >= 1;
      const width = Math.max(0, Math.min(100, cur));
      let label = `${cur}%`;
      let marker = "";
      if (diverges) {
        label = `${pos}% <span class="arrow">→</span> ${target}%`;
        marker = `<span class="marker" style="left:${Math.max(0, Math.min(100, target))}%"></span>`;
      }
      return `<span class="bar"><span class="track"><span class="fill" style="width:${width}%"></span>${marker}</span><span class="label">${label}</span></span>`;
    }

    // Keyed, incremental render: only rows whose HTML changed are replaced,
    // so an unchanged row keeps focus (keyboard users) and its state.
    _renderInner() {
      if (!this.shadowRoot) return;
      const hass = this._hass;
      const title = this._config.title || "";
      const skeleton = `${title}|${hass ? lang(hass) : ""}`;
      if (skeleton !== this._skeleton) {
        this._skeleton = skeleton;
        this._rowSigs = new Map();
        this.shadowRoot.innerHTML = `<style>${STYLE}</style>
          <ha-card${title ? ` header="${esc(title)}"` : ""}>
            <div class="globals${title ? "" : " no-title"}">
              <div class="g-line g-controls"></div>
              <div class="g-line g-info"></div>
              <div class="g-line g-status"></div>
            </div>
            <div class="missing" role="status" hidden></div>
            <div class="rows"></div>
          </ha-card>`;
        this._ctrlSig = null;
        this._infoSig = null;
        this._statusSig = null;
        this._missingSig = null;
      }
      const container = this.shadowRoot.querySelector(".rows");
      if (!container || !hass) return;
      const globalsEl = this.shadowRoot.querySelector(".globals");
      if (globalsEl) {
        // Controls (scenario select, master switch) and status chips are
        // redrawn separately: a chip update must not close an open select.
        const g = this._config.show_header ? this._renderGlobals() : { controls: "", info: "", status: "" };
        const patch = (sel, html, sigKey) => {
          const el = globalsEl.querySelector(sel);
          if (!el || html === this[sigKey]) return;
          const focusKey = this._focusKey(el);
          el.innerHTML = html;
          el.hidden = !html;
          this[sigKey] = html;
          if (focusKey) el.querySelector(focusKey)?.focus();
        };
        patch(".g-controls", g.controls, "_ctrlSig");
        patch(".g-info", g.info, "_infoSig");
        patch(".g-status", g.status, "_statusSig");
        const any = !!(g.controls || g.info || g.status);
        globalsEl.hidden = !any;
        container.classList.toggle("no-title", !any && !title);
      }
      const info = this._rowInfo();
      const rows = info.rows;
      const missingEl = this.shadowRoot.querySelector(".missing");
      if (missingEl) {
        // Only once the integration's sensors exist: at HA startup every
        // configured cover would briefly be listed as missing.
        const txt = info.missing.length && info.anySensor ? t(hass, "missing").replace("{ids}", info.missing.join(", ")) : "";
        if (txt !== this._missingSig) {
          this._missingSig = txt;
          missingEl.textContent = txt;
          missingEl.hidden = !txt;
        }
      }
      if (!rows.length) {
        this._rowSigs = new Map();
        // Configured covers all missing while the integration is there: the
        // warning above says which ones.
        container.innerHTML = info.missing.length && info.anySensor ? "" : `<div class="empty">${esc(t(hass, "no_covers"))}</div>`;
        return;
      }
      container.querySelector(".empty")?.remove();
      const wanted = new Set(rows.map((r) => r.id));
      for (const el of [...container.children]) {
        if (!wanted.has(el.dataset.row)) {
          el.remove();
          this._rowSigs.delete(el.dataset.row);
        }
      }
      let prev = null;
      for (const r of rows) {
        const html = this._renderRow(r);
        let el = [...container.children].find((c) => c.dataset.row === r.id);
        if (!el) {
          el = document.createElement("div");
          el.dataset.row = r.id;
        }
        if (this._rowSigs.get(r.id) !== html) {
          const focusKey = this._focusKey(el);
          el.innerHTML = html;
          this._rowSigs.set(r.id, html);
          if (focusKey) el.querySelector(focusKey)?.focus();
        }
        // Keep the requested order
        const expected = prev ? prev.nextSibling : container.firstChild;
        if (expected !== el) container.insertBefore(el, expected);
        prev = el;
      }
    }

    // Selector of the focused control inside a row, to restore it after a redraw.
    _focusKey(rowEl) {
      const active = this.shadowRoot.activeElement;
      if (!active || !rowEl.contains(active)) return null;
      for (const attr of ["data-auto", "data-resume", "data-more", "data-scenario", "data-master", "data-resume-all"]) {
        const v = active.getAttribute(attr);
        if (v != null) return `[${attr}="${CSS.escape(v)}"]`;
      }
      return null;
    }

    // Global part: scenario, master automation switch, statuses, resume all
    _renderGlobals() {
      const hass = this._hass;
      const g = findGlobals(hass);
      const st = (id) => (id ? hass.states[id] : null);
      const parts = [];
      const scen = st(g.scenario);
      if (scen) {
        const names = scen.attributes.scenario_names || {};
        const opts = (scen.attributes.options || []).map((o) => {
          const label = names[o] || (hass.formatEntityState ? hass.formatEntityState(scen, o) : o);
          return `<option value="${esc(o)}"${o === scen.state ? " selected" : ""}>${esc(label)}</option>`;
        }).join("");
        parts.push(`<label class="g-field"><span>${esc(t(hass, "scenario"))}</span>
          <select data-scenario="${esc(g.scenario)}" aria-label="${esc(t(hass, "scenario"))}">${opts}</select></label>`);
      }
      const master = st(g.master);
      if (master) {
        parts.push(`<label class="g-field g-switch"><span>${esc(t(hass, "master"))}</span>
          <span class="switch"><input type="checkbox" data-master="${esc(g.master)}" ${master.state === "on" ? "checked" : ""} aria-label="${esc(t(hass, "master"))}"><span class="slider"></span></span></label>`);
      }
      const chips = [];
      const wind = st(g.wind);
      if (wind && wind.attributes.wind_sensor) {
        const speed = wind.attributes.wind_speed;
        const sensor = hass.states[wind.attributes.wind_sensor];
        const unit = sensor && sensor.attributes.unit_of_measurement ? " " + sensor.attributes.unit_of_measurement : "";
        const on = wind.state === "on";
        const value = speed == null ? "–" : `${Math.round(speed)}${unit}`;
        chips.push(`<span class="chip${on ? " warn" : ""}" title="${esc(t(hass, "wind"))}"><ha-icon icon="mdi:weather-windy"></ha-icon>${esc(on ? t(hass, "wind_active") + " · " + value : t(hass, "wind") + " " + value)}</span>`);
      }
      for (const [key, icon] of [["paused", "mdi:pause-circle"], ["manual", "mdi:hand-back-right"], ["locked", "mdi:lock"]]) {
        const s = st(g[key]);
        if (!s) continue;
        const n = parseInt(s.state, 10) || 0;
        const names = (s.attributes.covers || []).join(", ");
        chips.push(`<span class="chip${n ? " on" : " zero"}"${names ? ` title="${esc(names)}"` : ""}><ha-icon icon="${icon}"></ha-icon>${n} ${esc(t(hass, key))}</span>`);
      }
      // Covers held by a safety rule until re-armed: count + re-arm all
      const rearm = st(g.rearm);
      const held = rearm ? Number(rearm.attributes.count) || 0 : 0;
      if (held) {
        const names = (rearm.attributes.covers || []).join(", ");
        chips.push(`<span class="chip warn"${names ? ` title="${esc(names)}"` : ""}><ha-icon icon="mdi:shield-alert"></ha-icon>${held} ${esc(t(hass, "to_rearm"))}</span>`);
        chips.push(`<button class="g-btn rearm-btn" data-rearm-all aria-label="${esc(t(hass, "rearm_all"))}"><ha-icon icon="mdi:shield-refresh"></ha-icon>${esc(t(hass, "rearm_all"))}</button>`);
      }
      const paused = parseInt((st(g.paused) || {}).state, 10) || 0;
      const resume = `<button class="g-btn" data-resume-all ${paused ? "" : "disabled"} title="${esc(t(hass, "resume_all") + " – " + t(hass, "resume_all_title"))}" aria-label="${esc(t(hass, "resume_all"))}"><ha-icon icon="mdi:play-circle-outline"></ha-icon></button>`;
      if (!parts.length && !chips.length) return { controls: "", info: "", status: "" };
      return { controls: parts.join(""), info: this._renderInfo(master), status: chips.join("") + resume };
    }

    // Information line: sun position, outdoor temperature, weather and
    // sunshine, read from the sensors chosen in the panel settings (their
    // entity ids are attributes of the master switch).
    _renderInfo(master) {
      const hass = this._hass;
      const a = (master && master.attributes) || {};
      const usable = (id) => {
        const s = id ? hass.states[id] : null;
        return s && s.state !== "unavailable" && s.state !== "unknown" ? s : null;
      };
      const chip = (icon, text, title, cls = "") =>
        `<span class="chip${cls}" title="${esc(title)}"><ha-icon icon="${icon}"></ha-icon><span class="chip-text">${esc(text)}</span></span>`;
      const out = [];
      const sun = usable("sun.sun");
      const az = sun ? Number(sun.attributes.azimuth) : NaN, el = sun ? Number(sun.attributes.elevation) : NaN;
      if (Number.isFinite(az) && Number.isFinite(el)) {
        out.push(chip(el < 0 ? "mdi:weather-night" : "mdi:white-balance-sunny", `${az.toFixed(1)}° / ${el.toFixed(1)}°`, t(hass, "info_sun")));
      }
      const temp = usable(a.outdoor_temp_sensor);
      if (temp && Number.isFinite(Number(temp.state))) {
        out.push(chip("mdi:thermometer", `${Number(temp.state).toFixed(1)} ${temp.attributes.unit_of_measurement || "°C"}`, t(hass, "info_outdoor")));
      }
      const weather = usable(a.weather_entity);
      if (weather) {
        const label = hass.formatEntityState ? hass.formatEntityState(weather) : weather.state;
        // The only chip allowed to shrink: a long weather label is cut with "…"
        out.push(chip(WEATHER_ICONS[weather.state] || "mdi:weather-cloudy", label, label, " chip-shrink"));
      }
      const solar = usable(a.solar_sensor);
      if (solar && Number.isFinite(Number(solar.state))) {
        // The threshold may follow an entity (typed value as fallback)
        const thr = usable(a.solar_threshold_entity);
        const value = Number(solar.state);
        const threshold = thr && Number.isFinite(Number(thr.state)) ? Number(thr.state) : Number(a.solar_threshold) || 0;
        const unit = solar.attributes.unit_of_measurement ? ` ${solar.attributes.unit_of_measurement}` : "";
        out.push(chip("mdi:pulse", `${value.toFixed(0)}${unit}`, t(hass, "info_solar"), threshold > 0 && value > threshold ? " on" : ""));
      }
      return out.join("");
    }

    _renderRow(r) {
      const hass = this._hass;
      const a = r.status.attributes;
      const state = r.status.state;
      const { pos, raw } = this._position(r);
      const stateLabel = hass.formatEntityState ? hass.formatEntityState(r.status) : state;
      const color = STATUS_COLORS[state] || STATUS_COLORS.manual;
      const unavailable = !r.cover || r.cover.state === "unavailable";
      // Screen readers: say which cover the buttons/switch belong to
      const name = this._name(r.id, r.status);
      let pause = "";
      if (state === "paused") {
        const mins = a.pause_until ? Math.max(0, Math.ceil((new Date(a.pause_until).getTime() - Date.now()) / 60000)) : null;
        const left = mins != null ? esc(t(hass, "remaining").replace("{m}", mins)) : "";
        // Resume button right after the remaining pause time
        const resume = this._config.show_auto
          ? `<button class="resume" data-resume="${esc(r.id)}" title="${esc(t(hass, "resume"))}" aria-label="${esc(`${t(hass, "resume")} – ${name}`)}"><ha-icon icon="mdi:play-circle-outline"></ha-icon></button>`
          : "";
        if (left || resume) pause = `<span class="pause">${left}${resume}</span>`;
      }
      if (state === "safety") {
        const blocked = a.rearm_blocked === true;
        pause = `<button class="rearm-btn rearm-one" data-rearm="${esc(r.id)}"${blocked ? ` disabled title="${esc(t(hass, "rearm_blocked"))}"` : ""} aria-label="${esc(`${t(hass, "rearm")} – ${name}`)}"><ha-icon icon="mdi:shield-refresh"></ha-icon>${esc(t(hass, "rearm"))}</button>`;
      }
      const invTip = a.inverted && raw != null ? ` title="${esc(t(hass, "inverted").replace("{raw}", raw))}"` : "";
      const rule = this._config.show_rule
        ? `<div class="rule${a.rule ? "" : " none"}"><span class="rule-text">${esc(a.rule || t(hass, "no_rule"))}</span>${a.safety_rule ? `<ha-icon icon="mdi:shield-alert" title="${esc(t(hass, "safety"))}"></ha-icon>` : ""}</div>`
        : "";
      const temp = this._config.show_temp ? this._temp(a) : "";
      let controls = "";
      if (this._config.show_auto) {
        const sw = a.auto_switch ? hass.states[a.auto_switch] : null;
        const autoLbl = `${t(hass, "auto")} – ${name}`;
        controls = `<div class="controls">
          ${sw ? `<label class="switch" title="${esc(t(hass, "auto"))}"><input type="checkbox" data-auto="${esc(a.auto_switch)}" ${sw.state === "on" ? "checked" : ""} aria-label="${esc(autoLbl)}"><span class="slider"></span></label>` : ""}
        </div>`;
      }
      const cmds = this._config.show_commands ? this._commands(r, name) : "";
      return `<div class="row${unavailable ? " unavailable" : ""}${this._config.show_auto ? "" : " no-auto"}${cmds ? " has-cmds" : ""}">
        <div class="main">
          <div class="name-line"><button class="name" data-more="${esc(r.id)}">${esc(this._name(r.id, r.status))}</button>${a.sun_on_facade ? `<ha-icon class="sun" icon="mdi:white-balance-sunny" title="${esc(t(hass, "sun"))}"></ha-icon>` : ""}</div>
          ${rule || temp ? `<div class="sub-line">${rule}${temp}</div>` : ""}
        </div>
        <div class="pos"${invTip}>${unavailable ? '<span class="dash">–</span>' : this._bar(pos, a.target_position)}${a.inverted ? '<span class="inv">⇅</span>' : ""}</div>
        <div class="status"><span class="pill" style="--pill:${color}">${esc(stateLabel)}</span>${pause}</div>
        ${cmds}
        ${controls}
      </div>`;
    }

    // Open / stop / close buttons of a cover (see coverCommands)
    _commands(r, name) {
      const hass = this._hass;
      const buttons = coverCommands(r.cover, r.status.attributes.always_send === true).map((c) => {
        const label = c.dim ? t(hass, "cmd_again").replace("{cmd}", t(hass, c.label)) : t(hass, c.label);
        return `<button class="cmd${c.dim ? " dim" : ""}" data-cmd="${c.service}" data-id="${esc(r.id)}" title="${esc(label)}" aria-label="${esc(`${label} – ${name}`)}"${c.disabled ? " disabled" : ""}><ha-icon icon="${c.icon}"></ha-icon></button>`;
      }).join("");
      return buttons ? `<div class="cmds">${buttons}</div>` : "";
    }

    // Room temperature of a cover, read from its indoor sensor; same colours
    // and icons as the panel's cover list (cold / hot room, chosen convention).
    _temp(a) {
      const st = a.room_temp_sensor ? this._hass.states[a.room_temp_sensor] : null;
      if (!st || num(st.state) == null) return "";
      const cold = a.comfort_mode === "heating", hot = a.comfort_mode === "cooling";
      const thermo = a.temp_color_thermometer === true;
      const red = "var(--error-color, #db4437)", blue = "var(--info-color, #039be5)";
      const color = cold ? (thermo ? blue : red) : hot ? (thermo ? red : blue) : "";
      const icon = cold || hot ? `<ha-icon icon="mdi:${cold ? "snowflake-thermometer" : "sun-thermometer"}"></ha-icon>` : "";
      const text = this._hass.formatEntityState ? this._hass.formatEntityState(st) : `${Number(st.state).toFixed(1)} °C`;
      return `<span class="temp"${color ? ` style="color:${color}"` : ""} title="${esc(t(this._hass, "room_temp"))}">${icon}${esc(text)}</span>`;
    }

    _onClick(e) {
      const more = e.target.closest("[data-more]");
      if (more) {
        const ev = new Event("hass-more-info", { bubbles: true, composed: true });
        ev.detail = { entityId: more.dataset.more };
        this.dispatchEvent(ev);
        return;
      }
      if (e.target.closest("[data-rearm-all]") && this._hass) {
        Promise.resolve(this._hass.callService("cover_automatic", "rearm", {}))
          .catch((err) => console.error("cover-automatic-card:", err));
        return;
      }
      const rearm = e.target.closest("[data-rearm]");
      if (rearm && this._hass) {
        Promise.resolve(this._hass.callService("cover_automatic", "rearm", { entity_id: [rearm.dataset.rearm] }))
          .catch((err) => console.error("cover-automatic-card:", err));
        return;
      }
      if (e.target.closest("[data-resume-all]") && this._hass) {
        Promise.resolve(this._hass.callService("cover_automatic", "resume_all", {}))
          .catch((err) => console.error("cover-automatic-card:", err));
        return;
      }
      const cmd = e.target.closest("[data-cmd]");
      if (cmd && this._hass) {
        Promise.resolve(this._hass.callService("cover", cmd.dataset.cmd, { entity_id: cmd.dataset.id }))
          .catch((err) => console.error("cover-automatic-card:", err));
        return;
      }
      const resume = e.target.closest("[data-resume]");
      if (resume && this._hass) {
        Promise.resolve(
          this._hass.callService("cover_automatic", "resume", { entity_id: resume.dataset.resume })
        ).catch((err) => console.error("cover-automatic-card:", err));
      }
    }

    _onChange(e) {
      const el = e.target;
      if (el.dataset && el.dataset.scenario && this._hass) {
        Promise.resolve(this._hass.callService("select", "select_option",
          { entity_id: el.dataset.scenario, option: el.value }))
          .catch((err) => { console.error("cover-automatic-card:", err); this._ctrlSig = null; this._render(); });
        return;
      }
      if (el.dataset && el.dataset.master && this._hass) {
        const wanted = el.checked;
        Promise.resolve(this._hass.callService("switch", wanted ? "turn_on" : "turn_off", { entity_id: el.dataset.master }))
          .catch((err) => { console.error("cover-automatic-card:", err); el.checked = !wanted; });
        return;
      }
      if (el.dataset && el.dataset.auto && this._hass) {
        const wanted = el.checked;
        Promise.resolve(
          this._hass.callService("switch", wanted ? "turn_on" : "turn_off", { entity_id: el.dataset.auto })
        ).catch((err) => {
          // Service refused (e.g. no permission): show the real state again
          console.error("cover-automatic-card:", err);
          el.checked = !wanted;
        });
      }
    }
  }

  const STYLE = `
    :host { display: block; container-type: inline-size; }
    .rows { padding: 0 16px 12px; }
    .globals { padding: 0 16px 10px; border-bottom: 1px solid var(--divider-color, rgba(0,0,0,.12)); margin-bottom: 4px; }
    .globals.no-title { padding-top: 12px; }
    .g-line { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 16px; }
    .g-line + .g-line { margin-top: 8px; }
    .g-line[hidden] { display: none; }
    .g-line[hidden] + .g-line { margin-top: 0; }
    .missing { margin: 8px 16px; padding: 6px 10px; border-radius: 8px; font-size: 13px; color: var(--primary-text-color); border-left: 3px solid var(--warning-color, #ff9800); background: color-mix(in srgb, var(--warning-color, #ff9800) 12%, transparent); overflow-wrap: anywhere; }
    .missing[hidden] { display: none; }
    .g-field { display: flex; align-items: center; gap: 8px; font-size: 14px; color: var(--primary-text-color); }
    .g-field > span:first-child { color: var(--secondary-text-color); font-size: 13px; }
    .g-field select { font: inherit; font-size: 14px; padding: 4px 6px; border-radius: 6px; border: 1px solid var(--divider-color, #ccc); background: var(--card-background-color, #fff); color: var(--primary-text-color); max-width: 180px; }
    /* Line 1: scenario on the left, master automation switch on the right */
    .g-controls { justify-content: space-between; }
    .g-controls .g-switch { margin-left: auto; }
    .g-info, .g-status { gap: 6px; }
    /* Information line on one line: the weather label gives way first */
    .g-info { flex-wrap: nowrap; overflow: hidden; }
    .g-info .chip { flex: none; }
    .g-info .chip.chip-shrink { flex: 0 1 auto; min-width: 44px; }
    .chip-shrink .chip-text { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
    .chip ha-icon { flex: none; }
    .chip { display: inline-flex; align-items: center; gap: 4px; font-size: 12px; padding: 3px 8px; border-radius: 12px; background: color-mix(in srgb, var(--primary-text-color) 7%, transparent); color: var(--primary-text-color); white-space: nowrap; }
    .chip ha-icon { --mdc-icon-size: 14px; }
    .chip.zero { color: var(--secondary-text-color); }
    .chip.on { background: color-mix(in srgb, var(--warning-color, #ff9800) 16%, transparent); }
    .chip.warn { background: color-mix(in srgb, var(--error-color, #db4437) 16%, transparent); color: var(--error-color, #db4437); }
    .g-btn { margin-left: auto; display: inline-flex; align-items: center; gap: 4px; font: inherit; font-size: 13px; padding: 4px 8px; border-radius: 14px; border: 1px solid var(--primary-color); background: transparent; color: var(--primary-color); cursor: pointer; }
    .g-btn ha-icon { --mdc-icon-size: 16px; }
    .g-btn:disabled { opacity: .4; cursor: default; }
    .rearm-btn { color: var(--error-color, #db4437); border-color: var(--error-color, #db4437); }
    .rearm-one { all: unset; cursor: pointer; display: inline-flex; align-items: center; gap: 3px; margin-left: 6px; font-size: 12px; padding: 1px 8px; border-radius: 10px; border: 1px solid var(--error-color, #db4437); color: var(--error-color, #db4437); }
    .rearm-one ha-icon { --mdc-icon-size: 14px; }
    .rearm-one:disabled { opacity: .45; cursor: default; }
    .row.no-auto { grid-template-columns: minmax(0, 1.5fr) minmax(110px, 1.4fr) minmax(100px, auto); }
    .row.has-cmds { grid-template-columns: minmax(0, 1.6fr) minmax(90px, 1fr) minmax(100px, auto) auto 64px; }
    .row.has-cmds.no-auto { grid-template-columns: minmax(0, 1.6fr) minmax(90px, 1fr) minmax(100px, auto) auto; }
    .rows.no-title { padding-top: 12px; }
    .globals[hidden] { display: none; }
    .row { display: grid; grid-template-columns: minmax(0, 1.5fr) minmax(110px, 1.4fr) minmax(100px, auto) 64px; align-items: center; gap: 12px; padding: 8px 0; border-bottom: 1px solid var(--divider-color, rgba(0,0,0,.12)); }
    .rows > div:last-child > .row { border-bottom: 0; }
    .row.unavailable { opacity: .5; }
    .main { min-width: 0; }
    .name { all: unset; cursor: pointer; font-weight: 500; color: var(--primary-text-color); display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 100%; }
    /* First line: cover name, then a sun while the sun is on its facade */
    .name-line { display: flex; align-items: center; gap: 5px; min-width: 0; }
    .name-line .name { flex: 0 1 auto; min-width: 0; max-width: none; }
    .sun { flex: none; --mdc-icon-size: 16px; color: var(--warning-color, #ffa600); }
    /* Second line: active rule, then the room temperature (the name keeps the whole first line) */
    .sub-line { display: flex; align-items: center; gap: 8px; min-width: 0; }
    .sub-line .rule { flex: 0 1 auto; min-width: 0; }
    .temp { flex: none; display: inline-flex; align-items: center; gap: 2px; font-size: 12px; white-space: nowrap; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
    .temp ha-icon { --mdc-icon-size: 14px; }
    .name:focus-visible { outline: 2px solid var(--primary-color); border-radius: 4px; }
    .rule { font-size: 12px; color: var(--primary-color); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; display: flex; align-items: center; gap: 3px; }
    .rule.none { color: var(--secondary-text-color); }
    .rule-text { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
    .rule ha-icon { --mdc-icon-size: 14px; color: var(--error-color, #db4437); flex: none; }
    .pos { display: flex; align-items: center; gap: 4px; min-width: 0; }
    .bar { display: flex; align-items: center; gap: 6px; min-width: 0; width: 100%; }
    .track { position: relative; flex: 1 1 auto; min-width: 30px; height: 6px; border-radius: 3px; background: var(--divider-color, rgba(0,0,0,.12)); }
    .fill { position: absolute; left: 0; top: 0; bottom: 0; border-radius: 3px; background: var(--primary-color); }
    .marker { position: absolute; top: -3px; width: 2px; height: 12px; margin-left: -1px; background: var(--primary-text-color); border-radius: 1px; }
    .label { font-size: 12px; white-space: nowrap; min-width: 66px; text-align: right; color: var(--primary-text-color); font-variant-numeric: tabular-nums; }
    .arrow { color: var(--primary-color); }
    .inv { font-size: 11px; color: var(--secondary-text-color); cursor: help; }
    .dash { color: var(--secondary-text-color); }
    .status { display: flex; flex-direction: column; align-items: flex-end; gap: 2px; }
    .pill { font-size: 12px; padding: 2px 8px; border-radius: 10px; white-space: nowrap; color: var(--pill); background: color-mix(in srgb, var(--pill) 14%, transparent); }
    .pause { font-size: 11px; color: var(--secondary-text-color); white-space: nowrap; display: inline-flex; align-items: center; gap: 6px; }
    .cmds { display: inline-flex; gap: 3px; }
    .cmd { width: 30px; height: 30px; border-radius: 8px; border: 0; padding: 0; cursor: pointer; display: inline-flex; align-items: center; justify-content: center;
      background: var(--secondary-background-color, rgba(127,127,127,.15)); color: var(--primary-text-color); }
    .cmd ha-icon { --mdc-icon-size: 16px; }
    .cmd:disabled { opacity: .35; cursor: default; }
    .cmd.dim { opacity: .5; }
    .cmd.dim:hover, .cmd.dim:focus-visible { opacity: 1; }
    .cmd:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 1px; }
    .controls { display: flex; align-items: center; gap: 6px; justify-content: flex-end; }
    .resume { all: unset; cursor: pointer; color: var(--primary-color); display: flex; }
    .resume:focus-visible { outline: 2px solid var(--primary-color); border-radius: 50%; }
    .switch { position: relative; display: inline-block; width: 34px; height: 18px; flex: none; }
    .switch input { opacity: 0; width: 0; height: 0; }
    .slider { position: absolute; inset: 0; cursor: pointer; border-radius: 9px; background: var(--disabled-color, #bdbdbd); transition: background .2s; }
    .slider::before { content: ""; position: absolute; width: 14px; height: 14px; left: 2px; top: 2px; border-radius: 50%; background: #fff; transition: transform .2s; }
    .switch input:checked + .slider { background: var(--primary-color); }
    .switch input:checked + .slider::before { transform: translateX(16px); }
    .switch input:focus-visible + .slider { outline: 2px solid var(--primary-color); outline-offset: 2px; }
    .empty { padding: 8px 0; color: var(--secondary-text-color); }
    /* Narrow card (phone, sections column): two lines per cover */
    @container (max-width: 480px) {
      .g-info { flex-wrap: wrap; }
      .row, .row.no-auto { grid-template-columns: minmax(0, 1fr) auto; grid-template-areas: "main status" "pos controls"; row-gap: 6px; }
      .row.no-auto { grid-template-areas: "main status" "pos pos"; }
      .main { grid-area: main; } .status { grid-area: status; } .pos { grid-area: pos; } .controls { grid-area: controls; }
    }
    /* With the command buttons a single line needs about 680 px: below that,
       two lines per cover so the name and the rule keep their room */
    @container (max-width: 680px) {
      .row.has-cmds { grid-template-columns: minmax(0, 1fr) auto auto; grid-template-areas: "main status status" "pos cmds controls"; row-gap: 6px; }
      .row.has-cmds.no-auto { grid-template-columns: minmax(0, 1fr) auto; grid-template-areas: "main status" "pos cmds"; }
      .row.has-cmds .main { grid-area: main; } .row.has-cmds .status { grid-area: status; } .row.has-cmds .pos { grid-area: pos; }
      .row.has-cmds .controls { grid-area: controls; } .row.has-cmds .cmds { grid-area: cmds; }
      .cmd { width: 34px; height: 34px; border-radius: 10px; }
    }
  `;

  class CoverAutomaticCardEditor extends HTMLElement {
    setConfig(config) {
      this._config = { ...config };
      this._render();
    }

    set hass(hass) {
      const first = !this._hass;
      this._hass = hass;
      if (this._form) this._form.hass = hass;
      if (first) this._render();
    }

    _render() {
      if (!this._hass || !this._config) return;
      const covers = Object.keys(findStatusSensors(this._hass));
      const schema = [
        { name: "title", selector: { text: {} } },
        { name: "covers", selector: { entity: { multiple: true, include_entities: covers } } },
        { name: "show_header", selector: { boolean: {} } },
        { name: "show_rule", selector: { boolean: {} } },
        { name: "show_auto", selector: { boolean: {} } },
        { name: "show_temp", selector: { boolean: {} } },
        { name: "show_commands", selector: { boolean: {} } },
      ];
      if (!this._form) {
        this._form = document.createElement("ha-form");
        this._form.addEventListener("value-changed", (e) => {
          const value = { ...e.detail.value };
          if (Array.isArray(value.covers) && !value.covers.length) delete value.covers;
          if (!value.title) delete value.title;
          this._config = value;
          const ev = new Event("config-changed", { bubbles: true, composed: true });
          ev.detail = { config: value };
          this.dispatchEvent(ev);
        });
        this.appendChild(this._form);
      }
      const labels = { title: "ed_title", covers: "ed_covers", show_header: "ed_show_header", show_rule: "ed_show_rule", show_auto: "ed_show_auto", show_temp: "ed_show_temp", show_commands: "ed_show_commands" };
      this._form.hass = this._hass;
      this._form.schema = schema;
      this._form.data = { show_header: true, show_rule: true, show_auto: true, show_temp: true, show_commands: true, ...this._config };
      this._form.computeLabel = (s) => t(this._hass, labels[s.name] || s.name);
    }
  }

  customElements.define(CARD_TAG, CoverAutomaticCard);
  customElements.define(EDITOR_TAG, CoverAutomaticCardEditor);

  window.customCards = window.customCards || [];
  if (!window.customCards.some((c) => c.type === CARD_TAG)) {
    window.customCards.push({
      type: CARD_TAG,
      name: "CoverAutomatic",
      description: I18N[(navigator.language || "en").slice(0, 2)]?.desc || I18N.en.desc,
      preview: true,
      documentationURL: "https://github.com/slemeur91/CoverAutomatic",
    });
  }
})();
