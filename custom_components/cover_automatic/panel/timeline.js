// CoverAutomatic panel -- Time bars: the day of a rule (editor) and of a scenario.
// Mixin of CoverAutomaticPanel (see cover-automatic-panel.js).
//
// A condition that follows the clock or the sun gives, for each minute of
// today, true / "maybe" / false. The other conditions (presence, weather,
// temperature...) are always "maybe". Display only: the engine decides.

const DAY = 1440; // minutes
const pct = (min) => (min / DAY * 100).toFixed(2) + "%";
const hhmm = (min) => `${String(Math.floor(min / 60)).padStart(2, "0")}:${String(min % 60).padStart(2, "0")}`;
const parseTime = (value) => {
  const m = /^(\d{1,2}):(\d{2})/.exec(String(value || ""));
  return m && +m[1] < 24 && +m[2] < 60 ? +m[1] * 60 + +m[2] : null;
};
const all = (vals) => (vals.includes(false) ? false : vals.every(v => v === true) ? true : "maybe");
const any = (vals) => (vals.includes(true) ? true : vals.every(v => v === false) ? false : "maybe");

// Sun conditions: [event of the condition, start of the day, end of the day,
// night condition whose offsets move the other end of the daytime window
// (null: it is a night condition itself)]. Same windows as engine.py.
const SUN_CONDITIONS = {
  time_after_dawn: ["dawn", "dawn", "dusk", "time_after_dusk"],
  time_before_dawn: ["dawn", "dawn", "dusk", null],
  time_after_dusk: ["dusk", "dawn", "dusk", null],
  time_before_dusk: ["dusk", "dawn", "dusk", "time_before_dawn"],
  time_after_sunrise: ["sunrise", "sunrise", "sunset", "time_after_sunset"],
  time_before_sunrise: ["sunrise", "sunrise", "sunset", null],
  time_after_sunset: ["sunset", "sunrise", "sunset", null],
  time_before_sunset: ["sunset", "sunrise", "sunset", "time_before_sunrise"],
};

export const TimelineMixin = (Base) => class extends Base {
  /* ---------- Conditions over the day ---------- */
  // (minute) -> true | "maybe" | false; null when the condition does not
  // follow the time (or its times are unknown today).
  _condDayTest(rule, cond) {
    const p = cond.params || {};
    if (cond.type === "time_between") {
      const from = parseTime(p.start_time || p.start || "00:00");
      const to = parseTime(p.end_time || p.end || "23:59");
      if (from === null || to === null) return null;
      // End minute included; same start and end = all day
      if (from === to) return () => true;
      return (m) => (from < to ? m >= from && m <= to : m >= from || m <= to);
    }
    if (cond.type === "sun_on_facade") return this._sunOnFacadeTest(rule, p);
    return SUN_CONDITIONS[cond.type] ? this._sunTimeTest(cond) : null;
  }

  _sunTimeTest(cond) {
    const [, startKey, endKey, otherType] = SUN_CONDITIONS[cond.type];
    const sun = this._config.sun_times || {};
    const start = sun[startKey], end = sun[endKey];
    const offset = Number(cond.params?.offset ?? 0);
    if (!Number.isFinite(start) || !Number.isFinite(end) || !Number.isFinite(offset)) return null;
    // The daytime windows are widened by the offsets of the night condition
    // taking over, so that no gap is left between them (as the engine).
    const others = otherType ? this._configuredOffsets(otherType) : [];
    if (!otherType) { // night condition
      return cond.type.startsWith("time_after")
        // From the evening until the morning; before it, yesterday's evening
        ? (m) => m >= end + offset || (m < start && m >= end - DAY + offset)
        : (m) => m < start + offset || m >= end;
    }
    return cond.type.startsWith("time_after")
      ? (m) => m >= start + offset && m < end + Math.max(0, ...others)
      : (m) => m < end + offset && m >= start + Math.min(0, ...others);
  }

  // Offsets of the conditions of this type in the enabled rules
  _configuredOffsets(type) {
    return Object.values(this._config.rules || {}).filter(r => r.enabled !== false)
      .flatMap(r => r.conditions || []).filter(c => c.type === type)
      .map(c => Number(c.params?.offset ?? 0)).filter(Number.isFinite);
  }

  // Sun on every targeted cover: true; on some of them: "maybe"
  _sunOnFacadeTest(rule, params) {
    const facadeIds = rule.facade_ids || [], coverIds = rule.cover_ids || [];
    const everyCover = !facadeIds.length && !coverIds.length;
    const targets = Object.values(this._config.covers || {})
      .filter(c => everyCover || coverIds.includes(c.entity_id) || (c.facade_id && facadeIds.includes(c.facade_id)));
    if (!targets.length) return null;
    const windows = targets.map(c => {
      const live = (this._config.live_facades || {})[params.facade || c.facade_id] || {};
      return [parseTime(live.sun_entry), parseTime(live.sun_exit)];
    });
    return (m) => {
      const lit = windows.filter(([a, b]) => a !== null && b !== null && m >= a && m < b).length;
      return lit === 0 ? false : lit === windows.length ? true : "maybe";
    };
  }

  // Rule over the day: 1440 values, or null when nothing follows the time.
  _ruleDay(rule) {
    const conds = rule.conditions || [];
    const tests = conds.map(c => this._condDayTest(rule, c));
    if (!tests.some(Boolean)) return null;
    const { ops, n, between } = this._ruleGroups(rule);
    const value = (c, i, m) => {
      const v = tests[i] ? tests[i](m) : "maybe";
      // Sun on the facade: the room temperature may still decide otherwise.
      // A minimum duration delays the condition.
      if (v === true && (c.type === "sun_on_facade" || Number(c.params?.for_minutes) > 0)) return "maybe";
      return c.negate && v !== "maybe" ? !v : v;
    };
    return Array.from({ length: DAY }, (_, m) => {
      const groups = [];
      for (let g = 0; g < n; g++) {
        const vals = this._groupCondIndices(conds, g).map(i => value(conds[i], i, m));
        if (vals.length) groups.push((ops[g] === "or" ? any : all)(vals));
      }
      return (between === "or" ? any : all)(groups);
    });
  }

  // Consecutive minutes with the same value: [{from, to, value}] (to
  // excluded), without the false ones.
  _daySegments(day) {
    const segs = [];
    let from = 0;
    for (let m = 1; m <= DAY; m++) {
      if (m < DAY && day[m] === day[from]) continue;
      if (day[from] !== false) segs.push({ from, to: m, value: day[from] });
      from = m;
    }
    return segs;
  }

  _segmentsText(segs) {
    return segs.map(s => `${hhmm(s.from)}–${hhmm(s.to - 1)}`).join(", ");
  }

  /* ---------- Drawing ---------- */
  _dayTicks() {
    return `<div class="tl-ticks" aria-hidden="true">${[0, 6, 12, 18, 24].map(h => `<span style="left:${pct(h * 60)}">${h}h</span>`).join("")}</div>`;
  }

  _nowMark() {
    const now = this._nowMinute();
    return `<span class="tl-now" style="left:${pct(now)}" title="${this._esc(this._t("timeline_now") + " " + hhmm(now))}"></span>`;
  }

  // One line: name on the left, bar on the right (cls: colour of the bar)
  _dayBar(name, segs, cls, { mark = "", nameCls = "", tip = "" } = {}) {
    const text = (s) => this._segmentsText([s]) + (s.value === "maybe" ? ` (${this._t("timeline_maybe_tip")})` : "") + tip;
    return `<span class="tl-name${nameCls}" title="${this._esc(name)}">${this._esc(name)}</span>`
      + `<div class="tl-bar" role="img" aria-label="${this._esc(name + this._colon() + (segs.map(text).join(", ") || "–"))}">`
      + segs.map(s => `<span class="tl-seg ${cls}${s.value === "maybe" ? " tl-maybe" : ""}" style="left:${pct(s.from)};width:${pct(s.to - s.from)}" title="${this._esc(text(s))}"></span>`).join("")
      + mark + "</div>";
  }

  // "After dawn +15 min (07:55)", "18:30 – 06:30", "Sun on facade"
  _condDayLabel(cond) {
    const not = cond.negate ? this._t("rule_cond_not") + " " : "";
    if (cond.type === "time_between") return not + this._condSummary(cond);
    let label = not + this._t("cond_" + cond.type);
    if (SUN_CONDITIONS[cond.type]) {
      const offset = this._condSummary(cond);
      if (offset) label += " " + offset;
      const at = (this._config.sun_times || {})[SUN_CONDITIONS[cond.type][0]] + Number(cond.params?.offset ?? 0);
      if (Number.isFinite(at)) label += ` (${hhmm(((Math.round(at) % DAY) + DAY) % DAY)})`;
    }
    return label;
  }

  /* ---------- Rule editor ---------- */
  _renderRuleTimeline(rule) {
    const body = this._ruleTimelineBody(rule);
    return `<div class="rule-timeline" data-rule-timeline="${this._esc(rule.id)}"${body ? "" : " hidden"}>
      <div class="tl-grid"><span class="tl-name">${this._t("timeline_today")}${this._hintToggle(rule.id, "timeline_hint")}</span>${this._dayTicks()}</div>
      ${this._hintPanel(rule.id, "timeline_hint")}
      <div data-timeline-body>${body}</div>
    </div>`;
  }

  // "" when no condition of the rule follows the time
  _ruleTimelineBody(rule) {
    const day = this._ruleDay(rule);
    if (!day) return "";
    let html = '<div class="tl-grid">';
    for (const cond of rule.conditions) {
      const test = this._condDayTest(rule, cond);
      if (!test) continue;
      const segs = this._daySegments(Array.from({ length: DAY }, (_, m) => {
        const v = test(m);
        return cond.negate && v !== "maybe" ? !v : v;
      }));
      html += this._dayBar(this._condDayLabel(cond), segs, "tl-cond");
    }
    const segs = this._daySegments(day);
    html += this._dayBar(this._t("timeline_rule"), segs, "tl-rule", { mark: this._nowMark(), nameCls: " tl-name-rule" }) + "</div>";
    const text = (key, value) => {
      const list = segs.filter(s => s.value === value);
      return list.length ? this._t(key).replace("{ranges}", this._segmentsText(list)) : "";
    };
    const lines = [text("timeline_active", true), text("timeline_maybe", "maybe")].filter(Boolean);
    return html + `<div class="tl-summary">${this._esc(lines.join(" · ") || this._t("timeline_never"))}</div>`;
  }

  // Follows the draft (conditions, operators, targets); only the bars are
  // rebuilt, and only when they changed.
  _refreshRuleTimeline() {
    const draft = this._ruleDraft;
    const box = draft && this.shadowRoot?.querySelector(`[data-rule-timeline="${CSS.escape(draft.id)}"]`);
    if (!box) return;
    const html = this._ruleTimelineBody(draft.rule);
    if (box._shown === html) return;
    box._shown = html;
    box.hidden = !html;
    box.querySelector("[data-timeline-body]").innerHTML = html;
    this._syncNowTimer();
  }

  /* ---------- Scenario card ---------- */
  // One bar per rule of the scenario that follows the time, in priority order
  _renderScenarioTimeline(sc, rules, isActive) {
    let bars = "", shown = 0;
    for (const rule of rules) {
      const day = this._ruleDay(rule);
      if (!day) continue;
      const off = rule.enabled === false || (sc.rules_disabled || []).includes(rule.id);
      bars += this._dayBar(rule.name, this._daySegments(day), off ? "tl-off" : `tl-c${shown % 5}`, {
        mark: isActive ? this._nowMark() : "", tip: off ? " · " + this._t("timeline_off") : "",
      });
      shown++;
    }
    if (!shown) return "";
    const untimed = rules.length - shown;
    return `<div class="sc-timeline"><div class="tl-grid"><span class="tl-name">${this._t("timeline_today")}</span>${this._dayTicks()}${bars}</div>`
      + (untimed ? `<div class="tl-foot">${this._esc(this._t("timeline_untimed").replace("{n}", untimed))}</div>` : "") + "</div>";
  }

  /* ---------- "Now" line ---------- */
  // Minute of the day in Home Assistant's time zone
  _nowMinute() {
    try {
      const parts = new Intl.DateTimeFormat("en-GB", {
        hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: this._hass?.config?.time_zone || undefined,
      }).formatToParts(new Date());
      const get = (type) => parseInt(parts.find(p => p.type === type).value, 10);
      return get("hour") * 60 + get("minute");
    } catch (e) {
      const d = new Date();
      return d.getHours() * 60 + d.getMinutes();
    }
  }

  // The line moves on its own while one is shown (nothing is re-rendered)
  _syncNowTimer() {
    const shown = this.isConnected && !!this.shadowRoot?.querySelector(".tl-now");
    if (shown && !this._nowTimer) {
      this._nowTimer = setInterval(() => this._tickNow(), 30000);
    } else if (!shown && this._nowTimer) {
      clearInterval(this._nowTimer);
      this._nowTimer = null;
    }
  }

  _tickNow() {
    this._syncNowTimer();
    const now = this._nowMinute();
    this.shadowRoot?.querySelectorAll(".tl-now").forEach(el => {
      el.style.left = pct(now);
      el.title = this._t("timeline_now") + " " + hhmm(now);
    });
  }
};
