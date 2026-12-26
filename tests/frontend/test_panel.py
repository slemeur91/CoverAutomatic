"""Panel smoke tests: every tab renders, main edits send the right WebSocket messages."""
from __future__ import annotations

import json

import pytest

TABS = ["covers", "facades", "rules", "scenarios", "settings", "log"]
SETTINGS_SECTIONS = ["house", "sensors", "comfort", "wind", "automation", "backup"]
SALON = "cover.volet_du_salon_nodeid_32_position"


@pytest.mark.parametrize("lang", ["fr", "en"])
def test_every_tab_renders(mount, lang) -> None:
    m = mount(lang)
    for tab in TABS:
        m.tab(tab)
        active = m.js("window.__el.shadowRoot.querySelector('[data-tab].active').dataset.tab")
        assert active == tab
        text = m.js("window.__el.shadowRoot.querySelector('.panel-container').innerText")
        assert len(text) > 50, tab
    assert m.errors() == []


@pytest.mark.parametrize("lang", ["fr", "en"])
def test_every_settings_section_renders(mount, lang) -> None:
    m = mount(lang)
    m.tab("settings")
    for section in SETTINGS_SECTIONS:
        m.click(f'.settings-nav-btn[data-section="{section}"]')
        active = m.js("window.__el.shadowRoot.querySelector('.settings-nav-btn.active').dataset.section")
        assert active == section
        assert m.js("window.__el.shadowRoot.querySelector('.settings-content').innerText.length") > 20, section
    assert m.errors() == []


def test_rule_name_saved(mount) -> None:
    m = mount()
    m.tab("rules")
    m.click('.rule-info[data-id="fermer_tout"]')
    assert m.root('.rule-editor.expanded').count() == 1
    m.root('.rule-name-input[data-id="fermer_tout"]').fill("Tout fermer")
    m.click('[data-action="rule-save"][data-id="fermer_tout"]')
    m.page.wait_for_timeout(300)
    saved = m.ws("cover_automatic/rule/update")
    assert saved and saved[-1]["rule_id"] == "fermer_tout" and saved[-1]["name"] == "Tout fermer"
    assert m.errors() == []


def test_rule_filter_closes_rule_out_of_filter(mount) -> None:
    m = mount()
    m.tab("rules")
    m.click('.rule-info[data-id="fermer_en_ete_bas"]')  # summer only
    assert m.root('.rule-editor.expanded').count() == 1
    m.root('[data-action="rule-filter"][data-filter-key="scenario"]').select_option("winter")
    m.page.wait_for_timeout(200)
    assert m.root('.rule-editor.expanded').count() == 0
    assert m.root('.rule-row[data-rule-id="fermer_en_ete_bas"]').count() == 0
    assert m.root('.rule-row[data-rule-id="ouvrir_en_hiver_si_soleil"]').count() == 1
    assert m.errors() == []


def test_cover_sheet_profiles_and_autosave(mount) -> None:
    m = mount()
    m.tab("covers")
    m.page.locator("tr", has_text="Volet du Salon").first.click()
    m.page.wait_for_timeout(300)
    assert m.root(".slide-panel.open").count() == 1
    m.click('.slide-panel.open .section-header[data-section="room"]')
    assert m.root(".slide-panel.open .cover-profile").count() == 2
    field = m.root(f'.slide-panel.open [data-action="cover-input"][data-id="{SALON}"][data-field="comfort_temp_min_b"]')
    field.fill("20.5")
    field.dispatch_event("change")
    m.page.wait_for_timeout(1500)
    saved = m.ws("cover_automatic/cover/update")
    assert saved and saved[-1]["entity_id"] == SALON and saved[-1]["comfort_temp_min_b"] == 20.5
    assert m.errors() == []


def test_profile_assignment_saved(mount) -> None:
    m = mount()
    m.tab("settings")
    m.click('.settings-nav-btn[data-section="sensors"]')
    m.click('[data-action="profile-scenario"][data-profile="b"][data-scenario="everyday"]')
    m.click('[data-action="settings-save"]')
    m.page.wait_for_timeout(300)
    saved = m.ws("cover_automatic/settings/update")
    assert saved
    assert "everyday" in saved[-1]["profile_b_scenarios"]
    assert "everyday" not in saved[-1].get("profile_a_scenarios", [])
    assert m.errors() == []


def test_log_filter(mount) -> None:
    m = mount()
    m.tab("log")
    m.page.wait_for_timeout(300)
    total = m.root(".data-table tbody tr").count()
    m.click('[data-action="log-filter"][data-filter="scenario"]')
    m.page.wait_for_timeout(200)
    shown = m.root(".data-table tbody tr").count()
    assert 0 < shown < total
    assert m.errors() == []


def test_facade_sun_times(mount) -> None:
    m = mount()
    m.tab("facades")
    assert m.root(".facade-sun-time").count() > 0
    assert m.errors() == []


XSS = '<img src=x onerror="window.__xss=1">'
XSS_SCRIPT = f"""
window.__patchConfig = (cfg) => {{
  const x = {XSS!r};
  for (const c of Object.values(cfg.covers)) c.name = x + c.name;
  for (const f of Object.values(cfg.facades)) f.name = x + f.name;
  for (const r of Object.values(cfg.rules)) r.name = x + r.name;
  for (const s of Object.values(cfg.scenarios)) s.name = x + s.name;
  return cfg;
}};
"""


def test_names_are_escaped(mount) -> None:
    m = mount(init_script=XSS_SCRIPT)
    for tab in TABS:
        m.tab(tab)
        assert m.js("window.__el.shadowRoot.querySelectorAll('img[src=x]').length") == 0, tab
    m.tab("rules")
    m.click('.rule-info[data-id="fermer_tout"]')
    m.tab("covers")
    m.page.locator("tr", has_text="Volet du Salon").first.click()
    m.page.wait_for_timeout(300)
    assert m.js("window.__el.shadowRoot.querySelectorAll('img[src=x]').length") == 0
    assert m.js("window.__xss") is None
    assert m.errors() == []


def test_cover_commands(mount) -> None:
    """Open / stop / close in the covers table call the cover services only."""
    m = mount()
    m.tab("covers")
    btn = f'[data-action="cover-command"][data-id="{SALON}"]'
    # Living room cover is closed (0 %): open and stop enabled, close disabled
    assert m.root(f'{btn}[data-cmd="open_cover"]').is_enabled()
    assert m.root(f'{btn}[data-cmd="stop_cover"]').is_enabled()
    assert m.root(f'{btn}[data-cmd="close_cover"]').is_disabled()
    m.click(f'{btn}[data-cmd="open_cover"]')
    m.page.wait_for_timeout(200)
    assert m.js("window.__services") == [
        {"domain": "cover", "service": "open_cover", "data": {"entity_id": SALON}}
    ]
    # The click does not open the cover sheet
    assert m.root(".slide-panel.open").count() == 0
    assert m.errors() == []


def test_real_position_unknown_commands_and_resend_all(mount) -> None:
    """Option always_send: greyed button still usable, resend button at the right end."""
    m = mount("fr")
    m.tab("covers")
    all_btn = m.root('[data-action="covers-resend-all"]')
    assert not all_btn.is_visible()
    m.js(f"window.__el._config.covers['{SALON}'].always_send = true; window.__el._updateLiveCells()")
    assert all_btn.is_visible() and all_btn.inner_text().strip() == "Renvoyer les positions (1)"
    bar = m.root(".covers-toolbar").bounding_box()
    box = all_btn.bounding_box()
    assert abs((box["x"] + box["width"]) - (bar["x"] + bar["width"])) < 2
    close = m.root(f'[data-action="cover-command"][data-id="{SALON}"][data-cmd="close_cover"]')
    assert close.is_enabled() and "dim" in close.get_attribute("class")
    assert close.get_attribute("title") == "Fermer : déjà demandé, cliquer pour renvoyer"
    close.click()
    m.page.wait_for_timeout(200)
    assert m.js("window.__services")[-1] == {
        "domain": "cover", "service": "close_cover", "data": {"entity_id": SALON}}
    # Unavailable: really disabled
    m.js(f"""(() => {{
      const hass = window.__hass, st = hass.states["{SALON}"];
      window.__el.hass = {{ ...hass, states: {{ ...hass.states, "{SALON}": {{ ...st, state: "unavailable" }} }} }};
    }})()""")
    m.page.wait_for_timeout(300)
    assert close.is_disabled()
    # Every cover with the option, then the result in a message
    m.js("""(() => { const el = window.__el, ws = el._ws.bind(el);
      el._ws = async (t, d) => { const r = await ws(t, d);
        return t.endsWith("cover/resend") ? { ...r, resend: { resent: ["a", "b"], refused: ["c"] } } : r; }; })()""")
    all_btn.click()
    m.page.wait_for_timeout(200)
    assert "entity_id" not in m.ws("cover_automatic/cover/resend")[-1]
    assert "Positions renvoyées : 2, volets ignorés : 1" in m.js("window.__el.shadowRoot.textContent")
    assert m.errors() == []


def test_toolbar_without_covers_to_add(mount) -> None:
    """Every cover already managed: no "Add", but re-arm and resend stay reachable."""
    m = mount("fr")
    m.js(f"""(() => {{ const el = window.__el; el._config.available_covers = [];
      el._config.covers['{SALON}'].always_send = true;
      Object.assign(el._config.live_covers['{SALON}'], {{ safety_latched: 'alarme_incendie', rearm_blocked: false }});
      el._render(); }})()""")
    assert m.root('[data-action="cover-add-start"]').count() == 0
    assert m.root('[data-action="covers-resend-all"]').is_visible()
    assert m.root('[data-action="covers-rearm-all"]').is_visible()
    resend, bar = m.root('[data-action="covers-resend-all"]').bounding_box(), m.root(".covers-toolbar").bounding_box()
    rearm = m.root('[data-action="covers-rearm-all"]').bounding_box()
    # Grouped on the right: re-arm, then resend at the far right
    assert abs((resend["x"] + resend["width"]) - (bar["x"] + bar["width"])) < 2
    assert 0 < resend["x"] - (rearm["x"] + rearm["width"]) < 20
    # Re-arm alone: also on the right
    m.js(f"""(() => {{ const el = window.__el; el._config.covers['{SALON}'].always_send = false; el._render(); }})()""")
    rearm = m.root('[data-action="covers-rearm-all"]').bounding_box()
    assert abs((rearm["x"] + rearm["width"]) - (bar["x"] + bar["width"])) < 2
    # Nothing to show: the empty toolbar takes no room
    m.js(f"""(() => {{ const el = window.__el; el._config.covers['{SALON}'].always_send = false;
      el._config.live_covers['{SALON}'].safety_latched = null; el._render(); }})()""")
    assert not m.root(".covers-toolbar").is_visible()
    assert m.errors() == []


def test_cover_commands_follow_live_state(mount) -> None:
    m = mount()
    m.tab("covers")
    m.js(f"""(() => {{
      // Home Assistant hands a new hass object on every state change
      const hass = window.__hass;
      const st = hass.states["{SALON}"];
      const states = {{ ...hass.states, "{SALON}": {{ ...st, state: "opening", attributes: {{ ...st.attributes, current_position: 40 }} }} }};
      window.__el.hass = {{ ...hass, states }};
    }})()""")
    m.page.wait_for_timeout(300)
    btn = f'[data-action="cover-command"][data-id="{SALON}"]'
    assert m.root(f'{btn}[data-cmd="open_cover"]').is_disabled()
    assert m.root(f'{btn}[data-cmd="close_cover"]').is_enabled()
    assert m.errors() == []


def test_log_pause_details(mount) -> None:
    """A manual pause shows the expected and read positions and the first report."""
    entry = ("{ data: { key: 'status_change', from: 'auto', to: 'paused', expected: 100, actual: 0, "
             "first_position: 100, first_after: 2.5 } }")
    m = mount("fr")
    assert m.js(f"window.__el._formatLogMessage({entry})") == (
        "Auto → En pause : attendu 100 %, lu 0 % ; première position annoncée 100 % 2,5 s après le dernier ordre"
    )
    m_en = mount("en")
    assert m_en.js(f"window.__el._formatLogMessage({entry})") == (
        "Auto → Paused: expected 100 %, read 0 %; first report 100 % 2.5 s after the last command"
    )
    # Older entries and other status changes are unchanged
    assert m_en.js("window.__el._formatLogMessage({ data: { key: 'status_change', from: 'auto', to: 'paused' } })") == "Auto → Paused"
    assert m.errors() == [] and m_en.errors() == []


def _open_room_field(m):
    m.tab("covers")
    m.page.locator("tr", has_text="Volet du Salon").first.click()
    m.page.wait_for_timeout(300)
    m.click('.slide-panel.open .section-header[data-section="room"]')
    return m.root(f'.slide-panel.open [data-action="cover-input"][data-id="{SALON}"][data-field="comfort_temp_min_b"]')


def _saved(m) -> list:
    return [c["comfort_temp_min_b"] for c in m.ws("cover_automatic/cover/update") if "comfort_temp_min_b" in c]


def test_cover_number_saved_on_commit_only(mount) -> None:
    """Upstream v1.63.9: a pause while typing stores no partial value."""
    m = mount()
    field = _open_room_field(m)
    field.click()
    field.press("Control+a")
    field.press_sequentially("2")
    m.page.wait_for_timeout(900)
    assert _saved(m) == []
    field.press_sequentially("4")
    field.press("Enter")
    m.page.wait_for_timeout(300)
    assert _saved(m) == [24]
    # Focus and value kept after the save
    assert m.js("window.__el.shadowRoot.activeElement?.dataset.field") == "comfort_temp_min_b"
    assert field.input_value() == "24"
    assert m.errors() == []


def test_cover_number_committed_when_sheet_closes(mount) -> None:
    m = mount()
    field = _open_room_field(m)
    field.click()
    field.press("Control+a")
    field.press_sequentially("23")
    m.page.keyboard.press("Escape")
    m.page.wait_for_timeout(300)
    assert m.root(".slide-panel.open").count() == 0
    assert _saved(m) == [23]
    assert m.errors() == []


def test_touch_tap_outside_leaves_field(mount) -> None:
    """Upstream v1.63.10: on touch screens a tap elsewhere ends the entry."""
    m = mount()
    field = _open_room_field(m)
    field.click()
    field.press("Control+a")
    field.press_sequentially("22")
    tap = """(type) => {
      const root = window.__el.shadowRoot;
      const header = root.querySelector('.slide-panel.open .slide-header');
      header.dispatchEvent(new PointerEvent("pointerup", { bubbles: true, composed: true, pointerType: type }));
      return root.activeElement?.dataset.field || null;
    }"""
    # A mouse pointerup does not blur (the click itself moves the focus)
    assert m.js(tap, "mouse") == "comfort_temp_min_b"
    assert m.js(tap, "touch") is None
    m.page.wait_for_timeout(300)
    assert _saved(m) == [22]
    assert m.errors() == []


def test_always_send_option_and_resend(mount) -> None:
    """Cover not reporting its real position: option, suggestion, resend button, log entry."""
    m = mount("fr")
    m.js(f"window.__el._hass.states['{SALON}'].attributes.assumed_state = true")
    m.tab("covers")
    m.page.locator("tr", has_text="Volet du Salon").first.click()
    m.page.wait_for_timeout(300)
    m.click('.slide-panel.open .section-header[data-section="automation"]')
    text = "window.__el.shadowRoot.querySelector('.slide-panel.open').textContent"
    assert "Home Assistant signale une position supposée" in m.js(text)
    m.click(f'.slide-panel.open [data-action="cover-resend"][data-id="{SALON}"]')
    m.page.wait_for_timeout(200)
    assert m.ws("cover_automatic/cover/resend")[-1]["entity_id"] == SALON
    m.root('.slide-panel.open [data-action="cover-toggle"][data-field="always_send"]').dispatch_event("click")
    m.page.wait_for_timeout(900)
    saved = [c for c in m.ws("cover_automatic/cover/update") if "always_send" in c]
    assert saved and saved[-1]["entity_id"] == SALON and saved[-1]["always_send"] is True
    assert m.js("window.__el._formatLogMessage({ data: { key: 'position_resent', from: 0, to: 0 } })") == (
        "0 % (commande renvoyée)")


def test_reload_option_and_log(mount) -> None:
    """Cover option "reload the integration if the cover does not react" and its log entries."""
    m = mount("fr")
    m.tab("covers")
    m.page.locator("tr", has_text="Volet du Salon").first.click()
    m.page.wait_for_timeout(300)
    m.click('.slide-panel.open .section-header[data-section="automation"]')
    toggle = m.root(f'.slide-panel.open [data-action="cover-toggle"][data-id="{SALON}"][data-field="reload_on_no_move"]')
    assert "Recharger l'intégration si le volet ne réagit pas" in m.js(
        "window.__el.shadowRoot.querySelector('.slide-panel.open').textContent")
    assert not toggle.is_checked()
    toggle.dispatch_event("click")
    m.page.wait_for_timeout(900)
    saved = [c for c in m.ws("cover_automatic/cover/update") if "reload_on_no_move" in c]
    assert saved and saved[-1]["entity_id"] == SALON and saved[-1]["reload_on_no_move"] is True
    fmt = "window.__el._formatLogMessage({ data: %s })"
    assert m.js(fmt % "{ key: 'reload_requested', integration: 'Velux' }") == (
        "Aucun mouvement après la commande : rechargement de l'intégration Velux demandé")
    assert m.js(fmt % "{ key: 'reload_done', integration: 'Velux', count: 2, covers: 'Cuisine, Salon' }") == (
        "Intégration Velux rechargée (2 volets : commandes renvoyées) — demandé par Cuisine, Salon")
    assert m.errors() == []


def test_cover_positions_clamped(mount) -> None:
    """Upstream v1.63.12: lock/vent positions outside 0-100 are brought back to the limit."""
    m = mount()
    m.tab("covers")
    m.page.locator("tr", has_text="Volet du Salon").first.click()
    m.page.wait_for_timeout(300)
    # Slat and vent fields only exist for covers with tilt and a tilt sensor
    m.js(f"Object.assign(window.__el._config.covers['{SALON}'], "
         "{ supports_tilt: true, vent_sensor: 'binary_sensor.do_salon' }); window.__el._render()")
    m.click('.slide-panel.open [data-action="sections-toggle-all"]')
    commit = """([field, value]) => {
      const el = window.__el.shadowRoot.querySelector(
        `.slide-panel.open [data-action="cover-input"][data-field="${field}"]`);
      el.value = value;
      el.dispatchEvent(new Event("input", { bubbles: true }));
      const marked = el.classList.contains("input-invalid");
      el.dispatchEvent(new Event("change", { bubbles: true }));
      return [marked, el.value, el.classList.contains("input-invalid")];
    }"""
    assert m.js(commit, ["lock_position", "150"]) == [False, "100", False]
    assert m.js(commit, ["vent_tilt_position", "-5"]) == [False, "0", False]
    assert m.js(commit, ["vent_position", "42.6"]) == [False, "43", False]
    assert m.js(commit, ["lock_tilt_position", ""]) == [False, "", False]
    m.page.wait_for_timeout(300)
    saved = {k: v for c in m.ws("cover_automatic/cover/update") for k, v in c.items() if k not in ("entity_id", "type", "id")}
    assert saved == {"lock_position": 100, "vent_tilt_position": 0, "vent_position": 43, "lock_tilt_position": None}
    assert m.errors() == []


def test_settings_positions_clamped(mount) -> None:
    m = mount()
    m.tab("settings")
    m.click('[data-action="settings-section"][data-section="automation"]')
    m.js("""(() => {
      const root = window.__el.shadowRoot;
      const set = (f, v) => { root.querySelector(`[data-settings-field="${f}"]`).value = v; };
      set("lock_position", "150"); set("vent_position", ""); set("lock_tilt_position", "-3"); set("vent_tilt_position", "");
      set("pause_duration", "25");
    })()""")
    m.click('[data-action="settings-save"]')
    m.page.wait_for_timeout(300)
    sent = m.ws("cover_automatic/settings/update")[-1]
    # Whole section saved; empty lock/vent position keeps the stored value
    assert sent["lock_position"] == 100 and sent["lock_tilt_position"] == 0 and sent["pause_duration"] == 25
    assert "vent_position" not in sent
    assert m.errors() == []


def test_rule_do_nothing(mount) -> None:
    """Rule action "do nothing": targets greyed and kept, safety hidden, single summary."""
    m = mount("fr")
    m.tab("rules")
    m.click('.rule-info[data-id="fermer_tout"]')
    sel = lambda f: f'[data-action="rule-field"][data-id="fermer_tout"][data-field="{f}"]'  # noqa: E731
    pos = m.root(sel("target_position"))
    before = pos.input_value()
    assert "Action" in m.js("window.__el.shadowRoot.querySelector('[data-rule-top=\"fermer_tout\"]').previousElementSibling.textContent")
    m.root(sel("no_action")).check()
    m.page.wait_for_timeout(100)
    assert pos.is_disabled() and pos.input_value() == ""
    assert m.root('[data-rule-safety="fermer_tout"]').is_hidden()
    assert m.root('[data-rule-safety-off="fermer_tout"]').is_visible()
    assert m.root('[data-rule-noaction-help="fermer_tout"]').is_visible()
    # Unchecking puts the previous position back
    m.root(sel("no_action")).uncheck()
    m.page.wait_for_timeout(100)
    assert not pos.is_disabled() and pos.input_value() == before
    m.root(sel("no_action")).check()
    m.click('[data-action="rule-save"][data-id="fermer_tout"]')
    m.page.wait_for_timeout(300)
    saved = m.ws("cover_automatic/rule/update")[-1]
    assert saved["no_action"] is True and saved["safety"] is False
    assert saved["target_position"] == int(before)
    # Collapsed row: one "do nothing" instead of the position bars
    m.js("window.__el._config.rules.fermer_tout.no_action = true; window.__el._expandedRule = null; window.__el._ruleDraft = null; window.__el._render()")
    row = m.root('.rule-row[data-rule-id="fermer_tout"]')
    assert row.locator(".rule-no-action").count() == 1
    assert "Position cible" not in row.inner_text()
    assert m.errors() == []


def test_pending_rule_cell(mount) -> None:
    """Manual cover: rule it would follow in Auto, greyed, pause icon, target on the right."""
    m = mount("fr")
    m.tab("covers")
    m.js(f"""(() => {{
      const el = window.__el;
      el._config.covers['{SALON}'].status = 'manual';
      Object.assign(el._config.live_covers['{SALON}'], {{
        rule_id: null, rule_name: null, target_position: null,
        pending_rule_id: 'fermer_tout', pending_rule_name: 'Fermer tout', pending_target_position: 0 }});
      el._render();
    }})()""")
    cell = m.root(f'[data-live-rule="{SALON}"]')
    pending = cell.locator(".rule-pending")
    assert pending.count() == 1
    assert pending.locator(".rule-pending-icon svg").count() == 1
    assert pending.locator(".rule-pending-pos").inner_text().strip() == "0 %"
    assert cell.locator(".rule-link").count() == 0
    tip = pending.get_attribute("title")
    assert tip == "Ne s'applique pas (statut : Manuel). En Auto : Fermer tout → 0 %"
    # One line: the name is shortened, never wrapped
    assert m.js("getComputedStyle(window.__el.shadowRoot.querySelector('.rule-pending')).whiteSpace") == "nowrap"
    # Live refresh keeps it
    m.js("window.__el._updateLiveCells()")
    assert cell.locator(".rule-pending").count() == 1
    # Global automation off: the cover stays Auto, the tooltip says why
    m.js(f"window.__el._config.covers['{SALON}'].status = 'auto'; window.__el._render()")
    assert m.root(f'[data-live-rule="{SALON}"] .rule-pending').get_attribute("title").startswith(
        "Ne s'applique pas (statut : Automatisation désactivée)")
    assert m.errors() == []


def test_cover_wind_protection_option(mount) -> None:
    m = mount("fr")
    m.tab("covers")
    m.page.locator("tr", has_text="Volet du Salon").first.click()
    m.page.wait_for_timeout(300)
    m.click('.slide-panel.open .section-header[data-section="automation"]')
    toggle = m.root(f'.slide-panel.open [data-action="cover-toggle"][data-id="{SALON}"][data-field="wind_protection"]')
    assert toggle.is_checked()
    toggle.dispatch_event("click")
    m.page.wait_for_timeout(900)
    saved = [c for c in m.ws("cover_automatic/cover/update") if "wind_protection" in c]
    assert saved and saved[-1]["wind_protection"] is False
    m.js(f"window.__el._config.covers['{SALON}'].wind_protection = false")
    assert "Sans protection vent" in m.js(f"window.__el._coverSectionSummaries(window.__el._config.covers['{SALON}']).automation")
    m.page.keyboard.press("Escape")
    m.page.wait_for_timeout(300)
    m.tab("settings")
    m.click('.settings-nav-btn[data-section="wind"]')
    total = m.js("Object.keys(window.__el._config.covers).length")
    assert m.root("[data-wind-covers]").inner_text() == (
        f"Volets protégés du vent : {total - 1} sur {total} (option de la fiche de chaque volet, section Automatisation).")
    assert m.errors() == []


def test_rule_editor_sections(mount) -> None:
    """Name and targets first, then the titled sections: action, conditions."""
    m = mount("fr")
    m.tab("rules")
    m.click('.rule-info[data-id="fermer_tout"]')
    tops = [m.root(f".rule-editor.expanded {s}").first.bounding_box()["y"] for s in (
        ".rule-name-input", '[data-action="rule-scenario-toggle"]', '[data-action="rule-facade-toggle"]',
        '[data-action="rule-cover-toggle"]', ".rule-conditions-label >> nth=0", ".rule-action-row",
        ".rule-conditions-label >> nth=1")]
    assert tops == sorted(tops) and len(set(tops)) == len(tops)
    titles = m.root(".rule-editor.expanded .rule-conditions-label > span")
    assert [t.strip().lower() for t in titles.all_inner_texts()] == ["action", "conditions"]
    # The help button of the title still opens the panel of the action row
    panel = m.root('.rule-action-row [data-hint-panel="fermer_tout:rule_target_pos_hint"]')
    assert panel.is_hidden()
    m.click('.rule-conditions-label [data-hint="fermer_tout:rule_target_pos_hint"]')
    assert panel.is_visible()
    assert m.errors() == []


def test_rule_timeline(mount) -> None:
    """Rule editor: today's bars, following the draft; hidden without time condition."""
    m = mount("fr")
    m.tab("rules")
    m.click('.rule-info[data-id="fermer_la_nuit"]')
    box = m.root('[data-rule-timeline="fermer_la_nuit"]')
    assert "Active : 00:00–07:39, 19:31–23:59" in box.inner_text()
    assert "Après le crépuscule (19:31)" in box.inner_text()
    assert box.locator(".tl-now").count() == 1
    # Legend behind the info button
    legend = box.locator(".hint-panel")
    assert legend.is_hidden()
    box.locator(".hint-btn").click()
    assert legend.is_visible()
    # Follows the draft: NOT, then the offset
    m.click('[data-action="rule-cond-negate"][data-rule="fermer_la_nuit"]')
    assert "Active : 07:40–19:30" in box.inner_text()
    m.click('[data-action="rule-cond-negate"][data-rule="fermer_la_nuit"]')
    m.click('[data-action="rule-cond-collapse"][data-rule="fermer_la_nuit"]')
    m.root('[data-action="cond-param"][data-rule="fermer_la_nuit"][data-key="offset"]').fill("15")
    assert "19:46–23:59" in box.inner_text() and "+15 min (19:46)" in box.inner_text()
    assert m.ws("cover_automatic/rule/update") == []
    assert m.errors() == []


def test_rule_timeline_other_conditions(mount) -> None:
    m = mount("fr")
    m.tab("rules")
    # Sun on the facades of the covers + an entity state: pale bar only
    m.click('.rule-info[data-id="fermer_en_ete_etage"]')
    box = m.root('[data-rule-timeline="fermer_en_ete_etage"]')
    assert "Selon les volets ou les autres conditions : 08:13–18:57" in box.inner_text()
    assert box.locator(".tl-rule.tl-maybe").count() == 1 and box.locator(".tl-rule").count() == 1
    # No condition following the time: no bars
    m.click('.rule-info[data-id="alerte_meteo"]')
    assert m.root('[data-rule-timeline="alerte_meteo"]').is_hidden()
    assert m.errors() == []


def test_timeline_windows(mount) -> None:
    """Same windows as the engine: end minute included, night over midnight, no gap."""
    m = mount("fr")
    day = lambda conds, op="and": m.js(f"""(() => {{ const el = window.__el;
      const d = el._ruleDay({{ id: "x", conditions: {json.dumps(conds)}, group_operators: ["{op}"] }});
      return d && el._daySegments(d).map(s => [s.from, s.to, s.value]); }})()""")  # noqa: E731
    between = lambda a, b, **kw: {"type": "time_between", "params": {"start_time": a, "end_time": b}, **kw}  # noqa: E731
    sun = lambda kind, offset=0, **kw: {"type": kind, "params": {"offset": offset}, **kw}  # noqa: E731
    state = {"type": "state_is", "params": {"entity_id": "a.b", "state": "on"}}
    assert day([between("06:00", "22:00")]) == [[360, 1321, True]]
    assert day([between("22:00", "06:00")]) == [[0, 361, True], [1320, 1440, True]]
    assert day([between("08:00", "08:00")]) == [[0, 1440, True]]
    assert day([between("06:00", "22:00", negate=True)]) == [[0, 360, True], [1321, 1440, True]]
    assert day([between("99:00", "22:00")]) is None and day([state]) is None and day([]) is None
    assert day([sun("time_after_dawn", 10)]) == [[470, 1171, True]]
    assert day([sun("time_after_sunset", -30)]) == [[0, 493, True], [1108, 1440, True]]
    assert day([sun("time_before_sunrise", 20)]) == [[0, 513, True], [1138, 1440, True]]
    assert day([sun("time_before_dusk", -60)]) == [[460, 1111, True]]
    assert day([between("06:00", "07:00"), state]) == [[360, 421, "maybe"]]
    assert day([between("06:00", "07:00"), state], "or") == [[0, 360, "maybe"], [360, 421, True], [421, 1440, "maybe"]]
    # A closing rule "after dusk +15" extends the daytime window up to it
    m.js("window.__el._config.rules.fermer_la_nuit.conditions[0].params.offset = 15")
    assert day([sun("time_after_dawn")]) == [[460, 1186, True]]
    # Sun events unknown (polar day, older data): not drawn
    m.js("window.__el._config.sun_times = undefined")
    assert day([sun("time_after_dawn")]) is None
    assert m.errors() == []


def test_scenario_timeline(mount) -> None:
    m = mount("fr")
    m.js("""(() => { const c = window.__el._config; c.settings.active_scenario = "summer";
      c.scenarios.winter.rules_disabled = ["fermer_la_nuit"]; })()""")
    m.tab("scenarios")
    card = lambda sc: m.root(f'.scenario-card:has([data-action="scenario-edit"][data-id="{sc}"])')  # noqa: E731
    summer = card("summer").locator(".sc-timeline")
    names = summer.locator(".tl-name").all_inner_texts()
    assert names == ["Aujourd'hui", "Fermer la Nuit", "Fermer en Eté étage", "Fermer en Eté bas", "Ouvrir le Jour en Eté"]
    assert "7 autre(s) règle(s) sans horaire" in summer.inner_text()
    assert summer.locator(".tl-now").count() == 4
    winter = card("winter").locator(".sc-timeline")
    assert winter.locator(".tl-now").count() == 0  # only in the active scenario
    assert winter.locator(".tl-off").count() == 2  # switched off here: hatched
    assert card("cinema").locator(".sc-timeline").count() == 0
    # The rules are in order: no number any more
    assert "#1" not in card("summer").inner_text()
    m.tab("rules")
    assert "#1" not in m.root(".rule-row").first.inner_text()
    assert m.js("!!window.__el._nowTimer") is False
    assert m.errors() == []


def test_rule_cancel_and_save_buttons(mount) -> None:
    """Cancel left of Save, both greyed until a change; Cancel asks before reverting."""
    m = mount("fr")
    m.tab("rules")
    m.click('.rule-info[data-id="fermer_tout"]')
    cancel = m.root('[data-action="rule-cancel"][data-id="fermer_tout"]')
    save = m.root('[data-action="rule-save"][data-id="fermer_tout"]')
    assert cancel.is_disabled() and save.is_disabled()
    assert cancel.bounding_box()["x"] < save.bounding_box()["x"]
    name = m.root('.rule-name-input[data-id="fermer_tout"]')
    before = name.input_value()
    name.fill("Tout fermer")
    assert cancel.is_enabled() and save.is_enabled()
    name.fill(before)  # back to the saved value: nothing to cancel or save
    assert cancel.is_disabled() and save.is_disabled()
    m.root('[data-action="rule-scenario-toggle"][data-rule="fermer_tout"]').first.click()
    assert cancel.is_enabled()
    name.fill("Tout fermer")
    # Cancel: confirmation; "Annuler" in the dialog keeps the changes
    cancel.click()
    dialog = m.root(".confirm-dialog")
    assert "Abandonner les modifications de cette règle" in dialog.inner_text()
    m.click('.confirm-dialog [data-action="confirm-cancel"]')
    assert name.input_value() == "Tout fermer"
    cancel.click()
    m.click('.confirm-dialog [data-action="confirm-ok"]')
    m.page.wait_for_timeout(200)
    name = m.root('.rule-name-input[data-id="fermer_tout"]')
    assert name.input_value() == before  # editor still open, saved rule back
    assert m.root('[data-action="rule-cancel"][data-id="fermer_tout"]').is_disabled()
    assert m.root('[data-action="rule-save"][data-id="fermer_tout"]').is_disabled()
    assert m.ws("cover_automatic/rule/update") == []
    # Save: greyed while the request is on its way, a second click sends nothing
    name = m.root('.rule-name-input[data-id="fermer_tout"]')
    name.fill("Tout fermer")
    m.js("""(() => { const el = window.__el, ws = el._ws.bind(el);
      el._ws = (type, data) => type === "cover_automatic/rule/update"
        ? new Promise(r => setTimeout(() => r(ws(type, data)), 400)) : ws(type, data); })()""")
    save = m.root('[data-action="rule-save"][data-id="fermer_tout"]')
    save.click()
    m.page.wait_for_timeout(50)
    assert save.is_disabled()
    save.dispatch_event("click")
    m.page.wait_for_timeout(600)
    assert len(m.ws("cover_automatic/rule/update")) == 1
    assert m.errors() == []


def test_rule_covers_included_by_facade(mount) -> None:
    """Covers of a chosen facade: greyed, shown selected, not clickable; draft unchanged."""
    m = mount("fr")
    m.tab("rules")
    m.click('.rule-info[data-id="ouvrir_le_jour_en_ete"]')
    rule = '[data-rule="ouvrir_le_jour_en_ete"]'
    facade = m.root(f'[data-action="rule-facade-toggle"]{rule}[data-facade="salon"]')
    cover = m.root(f'[data-action="rule-cover-toggle"]{rule}[data-cover="{SALON}"]')
    if "selected" in facade.get_attribute("class"):
        facade.click()
    assert cover.get_attribute("data-included") is None
    if "selected" not in cover.get_attribute("class"):
        cover.click()  # chosen on its own
    facade.click()
    assert cover.get_attribute("data-included") == ""
    assert cover.get_attribute("aria-disabled") == "true"
    assert cover.get_attribute("title") == "Inclus par la façade " + m.js(
        "window.__el._config.facades.salon.name")
    cover.dispatch_event("click")  # no effect while included
    draft = m.js("window.__el._ruleDraft.rule")
    assert "salon" in draft["facade_ids"] and SALON in draft["cover_ids"]
    facade.click()  # back to its own selection
    assert cover.get_attribute("data-included") is None and "selected" in cover.get_attribute("class")
    assert "Une façade inclut tous ses volets" in m.js("window.__el._t('rule_assignment_hint')")
    assert m.errors() == []


def test_rule_manual_rearm_option(mount) -> None:
    """Manual re-arm: offered only on a safety rule, left of the safety switch."""
    m = mount("fr")
    m.tab("rules")
    m.click('.rule-info[data-id="alarme_incendie"]')
    sel = lambda f: f'[data-action="rule-field"][data-id="alarme_incendie"][data-field="{f}"]'  # noqa: E731
    box = m.root('[data-rule-rearm="alarme_incendie"]')
    assert box.is_visible()
    # Order on the line: re-arm box, then the safety switch at the far right
    assert m.js("""(() => { const r = window.__el.shadowRoot;
      const a = r.querySelector('[data-rule-rearm="alarme_incendie"]').getBoundingClientRect();
      const b = r.querySelector('[data-rule-safety="alarme_incendie"] .toggle').getBoundingClientRect();
      return a.right <= b.left; })()""")
    toggle = m.root('[data-rule-safety="alarme_incendie"] .toggle')
    toggle.click()
    m.page.wait_for_timeout(100)
    assert not m.root(sel("safety")).is_checked() and box.is_hidden()
    toggle.click()
    m.page.wait_for_timeout(100)
    assert m.root(sel("safety")).is_checked() and box.is_visible()
    m.root(sel("manual_rearm")).check()
    m.click('[data-action="rule-save"][data-id="alarme_incendie"]')
    m.page.wait_for_timeout(300)
    saved = m.ws("cover_automatic/rule/update")[-1]
    assert saved["safety"] is True and saved["manual_rearm"] is True
    m.js("window.__el._config.rules.alarme_incendie.manual_rearm = true; window.__el._expandedRule = null; window.__el._ruleDraft = null; window.__el._render()")
    assert "réarmement manuel" in m.root('.rule-row[data-rule-id="alarme_incendie"] .rule-safety-badge').inner_text()
    assert m.errors() == []


def test_covers_rearm_buttons(mount) -> None:
    m = mount("fr")
    m.tab("covers")
    toolbar = m.root("[data-rearm-all]")
    assert toolbar.is_hidden()
    m.js(f"""(() => {{ const el = window.__el;
      Object.assign(el._config.live_covers['{SALON}'], {{ safety_latched: 'alarme_incendie', rearm_blocked: false }});
      el._render(); }})()""")
    cell = m.root(f'[data-live-status="{SALON}"]')
    assert cell.locator(".status-safety").inner_text().strip() == "Sécurité"
    assert m.root("[data-rearm-all]").inner_text().strip() == "Tout réarmer (1)"
    # Per-cover button spaced from its "Safety" badge
    badge = cell.locator(".status-safety").bounding_box()
    btn = cell.locator('[data-action="cover-rearm"]').bounding_box()
    assert btn["x"] - (badge["x"] + badge["width"]) >= 4
    cell.locator('[data-action="cover-rearm"]').click()
    m.page.wait_for_timeout(200)
    assert m.ws("cover_automatic/cover/rearm")[-1]["entity_ids"] == [SALON]
    # Still active alarm: the button is disabled
    m.js(f"""(() => {{ const el = window.__el;
      Object.assign(el._config.live_covers['{SALON}'], {{ safety_latched: 'alarme_incendie', rearm_blocked: true }});
      el._updateLiveCells(); }})()""")
    assert m.root(f'[data-live-status="{SALON}"] [data-action="cover-rearm"]').is_disabled()
    m.root("[data-rearm-all]").click()
    m.page.wait_for_timeout(200)
    assert "entity_ids" not in m.ws("cover_automatic/cover/rearm")[-1]
    assert m.errors() == []


def test_cover_rename(mount) -> None:
    m = mount("fr")
    m.tab("covers")
    m.page.locator("tr", has_text="Volet du Salon").first.click()
    m.page.wait_for_timeout(300)
    m.click(f'.slide-panel.open [data-action="cover-rename-start"][data-id="{SALON}"]')
    field = m.root(".slide-panel.open [data-cover-name-input]")
    assert field.input_value() == "Volet du Salon"
    # Escape cancels the rename and keeps the sheet open
    field.press("Escape")
    m.page.wait_for_timeout(200)
    assert m.root(".slide-panel.open [data-cover-name-input]").count() == 0
    assert m.root(".slide-panel.open").count() == 1
    assert not [c for c in m.ws("cover_automatic/cover/update") if "name" in c]
    # Enter saves the typed name
    m.click(f'.slide-panel.open [data-action="cover-rename-start"][data-id="{SALON}"]')
    field = m.root(".slide-panel.open [data-cover-name-input]")
    field.fill("Baie vitrée")
    field.press("Enter")
    m.page.wait_for_timeout(300)
    saved = [c for c in m.ws("cover_automatic/cover/update") if "name" in c]
    assert len(saved) == 1
    assert saved[0]["entity_id"] == SALON and saved[0]["name"] == "Baie vitrée"
    # Own name: the sheet offers the way back to the Home Assistant name
    m.js(f"""(() => {{ const el = window.__el;
      Object.assign(el._config.covers['{SALON}'], {{ name: 'Baie vitrée', custom_name: true }});
      el._render(); }})()""")
    assert m.root(".slide-panel.open .cover-title-text").inner_text() == "Baie vitrée"
    m.click(f'.slide-panel.open [data-action="cover-name-reset"][data-id="{SALON}"]')
    m.page.wait_for_timeout(300)
    assert [c for c in m.ws("cover_automatic/cover/update") if "name" in c][-1]["name"] == ""
    assert m.errors() == []


def test_condition_duration(mount) -> None:
    """Integration conditions get "Depuis au moins (min)" (0 = immediate); time ones do not."""
    m = mount("fr")
    m.tab("rules")
    m.click('.rule-info[data-id="test_conditions_diverses"]')
    field = lambda i: f'[data-action="cond-param"][data-rule="test_conditions_diverses"][data-idx="{i}"][data-key="for_minutes"]'  # noqa: E731
    m.click('.cond-chevron[data-rule="test_conditions_diverses"][data-idx="0"]')
    weather = m.root(field(0))
    assert weather.input_value() == "0"
    assert "Depuis au moins (min)" in m.js(
        "window.__el.shadowRoot.querySelector('[data-cond-card=\"test_conditions_diverses:0\"]').textContent")
    assert m.root(field(1)).count() == 0  # day of week: no duration
    # 0 is not stored: a draft holding 0 is not an unsaved change
    m.js("window.__el._ruleDraft.rule.conditions[0].params.for_minutes = 0")
    assert m.js("window.__el._ruleDraftDirty()") is False
    weather.fill("10")
    weather.dispatch_event("change")
    m.click('[data-action="rule-save"][data-id="test_conditions_diverses"]')
    m.page.wait_for_timeout(300)
    saved = m.ws("cover_automatic/rule/update")[-1]
    assert saved["conditions"][0]["params"]["for_minutes"] == 10
    assert m.errors() == []


def test_pause_end_setting(mount) -> None:
    """Settings: the duration is hidden (and kept) for "next rule change" only."""
    m = mount("fr")
    m.js("window.__el._activeTab = 'settings'; window.__el._settingsSection = 'automation'; window.__el._render()")
    mode = m.root('[data-settings-field="pause_end_mode"]')
    if mode.count() == 0:
        m.click('[data-section="automation"]')
    duration = m.root('[data-settings-field="pause_duration"]')
    assert mode.input_value() == "duration" and duration.is_visible()
    assert duration.get_attribute("max") == "1440"
    duration.fill("2.5")
    mode.select_option("rule")
    assert duration.is_hidden()
    # An invalid duration, now hidden, does not block saving
    m.js("window.__el._onSettingsSave()")
    m.page.wait_for_timeout(300)
    saved = m.ws("cover_automatic/settings/update")[-1]
    assert saved["pause_end_mode"] == "rule" and "pause_duration" not in saved
    m.js("window.__el._settingsDraft = null; window.__el._settingsDomStale = true; window.__el._render()")
    mode.select_option("rule")
    # The unsaved choice survives a re-render
    m.js("window.__el._render()")
    assert mode.input_value() == "rule" and duration.is_hidden()
    mode.select_option("first")
    assert duration.is_visible()
    m.js("window.__el._onSettingsSave()")
    m.page.wait_for_timeout(300)
    saved = m.ws("cover_automatic/settings/update")[-1]
    assert saved["pause_end_mode"] == "first" and "pause_duration" not in saved
    assert m.errors() == []


def test_pause_end_cover(mount) -> None:
    """Cover sheet: own choice or Global; no countdown without a time limit."""
    m = mount("fr")
    m.js(f"""(() => {{ const el = window.__el;
        el._config.covers['{SALON}'].status = 'paused';
        el._config.live_covers['{SALON}'] = {{ ...el._config.live_covers['{SALON}'], pause_until: null }};
        el._render(); }})()""")
    assert m.root(f'[data-action="cover-resume"][data-id="{SALON}"]').first.is_visible()
    assert m.root(".pause-remaining").count() == 0
    m.click(f'[data-action="select-cover"][data-id="{SALON}"]')
    mode = m.root('[data-action="cover-select"][data-field="pause_end_mode"]')
    if mode.count() == 0 or not mode.is_visible():
        m.click('[data-section="automation"]')
    duration = m.root('[data-action="cover-input"][data-field="pause_duration"]')
    assert mode.input_value() == "" and duration.is_visible()
    assert "Global (Après une durée)" in mode.inner_text()
    mode.select_option("rule")
    assert duration.is_hidden()
    m.page.wait_for_timeout(800)
    assert m.ws("cover_automatic/cover/update")[-1]["pause_end_mode"] == "rule"
    assert m.errors() == []


def test_cover_row_auto_switch(mount) -> None:
    """Covers list: automation switch in the status column (issues #6 and #7)."""
    m = mount("fr")
    m.tab("covers")
    sel = f'input[data-action="cover-row-auto"][data-id="{SALON}"]'
    sw = m.root(sel)
    assert sw.is_checked()
    assert sw.get_attribute("aria-label") == "Automatisation de Volet du Salon"
    # Clicking the switch saves at once and does not open the sheet
    m.root(f'[data-live-status="{SALON}"] label.row-auto').click()
    m.page.wait_for_timeout(150)
    saved = [c for c in m.ws("cover_automatic/cover/update") if "auto_enabled" in c]
    assert saved == [{"type": "cover_automatic/cover/update", "entity_id": SALON, "auto_enabled": False}]
    assert m.root(".slide-panel.open").count() == 0
    # Keyboard: Space toggles it, Enter on the switch does not open the sheet
    # (the mocked server answers with the original config: checked again)
    before = m.root(sel).is_checked()
    m.root(sel).focus()
    m.page.keyboard.press("Space")
    m.page.wait_for_timeout(150)
    m.page.keyboard.press("Enter")
    m.page.wait_for_timeout(150)
    assert [c["auto_enabled"] for c in m.ws("cover_automatic/cover/update") if "auto_enabled" in c] == [False, not before]
    assert m.root(".slide-panel.open").count() == 0
    # Changed elsewhere (sheet, switch entity): the live refresh shows it,
    # and an unchanged cell is not rewritten (the focus stays)
    m.js(f"window.__el._config.covers['{SALON}'].auto_enabled = false; window.__el._updateLiveCells()")
    assert not m.root(sel).is_checked()
    # Right after a full render too
    m.js("window.__el._render()")
    m.root(sel).focus()
    m.js("window.__el._updateLiveCells(); window.__el._updateLiveCells()")
    assert m.js("window.__el.shadowRoot.activeElement?.dataset?.action") == "cover-row-auto"
    # A failed save turns the switch back
    m.js("""(() => { const h = window.__hass, orig = h.callWS.bind(h);
        h.callWS = async (msg) => { if (msg.type === 'cover_automatic/cover/update') throw new Error('boom'); return orig(msg); };
        window.__el._showError = () => {}; })()""")
    m.root(f'[data-live-status="{SALON}"] label.row-auto').click()
    m.page.wait_for_timeout(200)
    assert not m.root(sel).is_checked() and not m.root(sel).is_disabled()
    # The logged errors are the ones caused on purpose
    assert all("boom" in e for e in m.errors())
    m.console_errors.clear()
    m.js("window.__errors.length = 0")


def test_cover_entity_field_paste(mount) -> None:
    """Cover sheet: an entity can be pasted or typed; unknown ones are refused."""
    m = mount("fr")
    m.tab("covers")
    m.click(f'[data-action="select-cover"][data-id="{SALON}"]')
    m.page.wait_for_timeout(300)
    field = m.root(f'.slide-panel.open input[data-field="lock_sensor"][data-id="{SALON}"]')
    if not field.is_visible():
        m.click('.slide-panel.open .section-header[data-section="window"]')
    info = m.root(".slide-panel.open .entity-field:has(input[data-field='lock_sensor']) [data-entity-info]")
    assert field.input_value() == "binary_sensor.do_salon"
    assert "Somfy Protexial DO - Salon" in info.inner_text()
    # Suggestions: the binary sensors only
    options = m.js("[...window.__el.shadowRoot.querySelectorAll('#ca-ent-cover-lock_sensor option')].map(o => o.value)")
    assert options and all(o.startswith("binary_sensor.") for o in options)

    def commit(text: str) -> list:
        field.fill(text)
        field.dispatch_event("change")
        m.page.wait_for_timeout(150)
        return [c["lock_sensor"] for c in m.ws("cover_automatic/cover/update") if "lock_sensor" in c]

    # Pasted with spaces and capitals, then a name typed exactly
    assert commit("  Binary_Sensor.DO_Bureau ") == ["binary_sensor.do_bureau"]
    assert field.input_value() == "binary_sensor.do_bureau"
    assert commit("Somfy Protexial DO - Sejour")[-1] == "binary_sensor.do_sejour"
    # Unknown entity or another domain: refused, nothing sent, the reason shown
    count = len(m.ws("cover_automatic/cover/update"))
    commit("binary_sensor.nope")
    assert "input-invalid" in field.get_attribute("class")
    assert "Entité introuvable : binary_sensor.nope. La valeur enregistrée est conservée." in info.inner_text()
    commit("sensor.netatmo_salon_temperature")
    assert "n'est pas accepté ici (attendu : binary_sensor)" in info.inner_text()
    # A name shared by several entities: the id must be pasted
    m.js("Object.assign(window.__hass.states['binary_sensor.do_bureau'].attributes, {friendly_name: 'Somfy Protexial DO - Salon'})")
    commit("somfy protexial do - salon")
    assert "2 entités s'appellent « somfy protexial do - salon »" in info.inner_text()
    assert len(m.ws("cover_automatic/cover/update")) == count
    # Emptied: no sensor
    assert commit("")[-1] is None
    assert "input-invalid" not in (field.get_attribute("class") or "")
    assert m.errors() == []


def test_settings_entity_field_paste(mount) -> None:
    """Settings: entity fields accept a pasted id or name; an unknown one blocks the save."""
    m = mount("fr")
    m.js("window.__el._activeTab = 'settings'; window.__el._settingsSection = 'sensors'; window.__el._render()")
    outdoor = m.root('[data-settings-field="outdoor_temp_sensor"]')
    if outdoor.count() == 0:
        m.click('[data-section="sensors"]')
    weather = m.root('[data-settings-field="weather_entity"]')
    assert weather.input_value() == "weather.cheptainville"
    alerts: list[str] = []
    m.page.on("dialog", lambda d: (alerts.append(d.message), d.accept()))
    weather.fill("sensor.netatmo_salon_temperature")
    weather.dispatch_event("change")
    assert "input-invalid" in weather.get_attribute("class")
    m.js("window.__el._onSettingsSave()")
    m.page.wait_for_timeout(300)
    assert alerts and "n'est pas accepté ici (attendu : weather)" in alerts[-1]
    assert m.ws("cover_automatic/settings/update") == []
    weather.fill("weather.cheptainville")
    weather.dispatch_event("change")
    outdoor.fill("netatmo bureau température")
    outdoor.dispatch_event("change")
    assert outdoor.input_value() == "sensor.netatmo_bureau_temperature"
    m.js("window.__el._onSettingsSave()")
    m.page.wait_for_timeout(300)
    saved = m.ws("cover_automatic/settings/update")[-1]
    assert saved["outdoor_temp_sensor"] == "sensor.netatmo_bureau_temperature" and "weather_entity" not in saved
    assert m.errors() == []


def test_unknown_state_warning(mount) -> None:
    """A condition testing a state its entity cannot take shows ⚠, unless turned off."""
    m = mount("fr")
    m.js("""(() => {
      const el = window.__el;
      el._config.condition_status = {alerte_meteo: {"2": {valid: true, error: null, error_code: null,
        unknown_states: [{entity_id: "sensor.91_weather_alert", value: "Rouge"}]}}};
      el._activeTab = "rules"; el._render();
    })()""")
    chips = m.root('.rule-row[data-rule-id="alerte_meteo"] .chip.chip-warn')
    assert chips.count() == 1
    assert chips.inner_text().startswith("⚠")
    assert "« Rouge » ne fait pas partie des états possibles" in chips.get_attribute("title")
    status = m.js("window.__el._renderHaStatus('alerte_meteo', 2, null)")
    assert "data-unknown-state" in status and "Rouge" in status
    # Shown as is, even with replacement patterns in the value
    tricky = m.js("window.__el._haUnknownStateText({entity_id: 'sensor.91_weather_alert', value: '$& {entity}'})")
    assert tricky.startswith("« $& {entity} »")
    # Turned off in the settings: no chip, no message
    m.js("window.__el._config.settings.warn_unknown_states = false; window.__el._render()")
    assert m.root('.rule-row[data-rule-id="alerte_meteo"] .chip.chip-warn').count() == 0
    assert "data-unknown-state" not in m.js("window.__el._renderHaStatus('alerte_meteo', 2, null)")
    assert m.errors() == []


def test_unknown_state_setting_saved(mount) -> None:
    """Settings: the unknown state warning is on by default and can be turned off."""
    m = mount("fr")
    m.js("window.__el._activeTab = 'settings'; window.__el._settingsSection = 'automation'; window.__el._render()")
    box = m.root('[data-settings-field="warn_unknown_states"]')
    if box.count() == 0:
        m.click('[data-section="automation"]')
    assert box.is_checked()
    box.uncheck()
    m.js("window.__el._onSettingsSave()")
    m.page.wait_for_timeout(300)
    assert m.ws("cover_automatic/settings/update")[-1]["warn_unknown_states"] is False
    assert m.errors() == []


def test_condition_entity_name_and_state(mount) -> None:
    """A condition entity field shows "name · state" below, kept up to date without touching the field."""
    m = mount("fr")
    m.js("window.__el._activeTab = 'rules'; window.__el._setExpandedRule('test_conditions_diverses'); window.__el._render()")
    m.page.wait_for_timeout(300)
    m.click('[data-action="rule-cond-collapse-all"]')  # conditions open
    field = m.root("input[data-cond-entity]").first
    info = m.root("[data-cond-entity-info]").first
    assert field.input_value() == "input_select.domicile"  # the stored id stays in the field
    # One suggestion list for every entity field of the editor
    assert m.js("window.__el.shadowRoot.querySelectorAll('datalist').length") == 1
    assert field.get_attribute("list") == "ca-rule-entities"
    assert info.inner_text() == "Domicile · Présent"
    # While typing: nothing for a partial text, a warning for an unknown entity
    field.click()
    field.fill("input_sel")
    assert info.inner_text() == ""
    field.fill("sensor.absent")
    assert info.inner_text() == "Entité introuvable"
    assert m.root("[data-cond-entity-info] .entity-missing").count() == 1
    # Not blocking: the typed value goes to the draft
    assert m.js("window.__el._edRule('test_conditions_diverses').conditions"
                ".find(c => c.type === 'state_is').params.entity_id") == "sensor.absent"
    field.fill("input_select.domicile")
    assert info.inner_text() == "Domicile · Présent"
    # State change: the line follows, the field is the same element and keeps the focus
    m.js("window.__mark = window.__el.shadowRoot.querySelector('input[data-cond-entity]')")
    m.js("""(() => {
      const hass = window.__hass;
      const st = hass.states["input_select.domicile"];
      const states = { ...hass.states, "input_select.domicile": { ...st, state: "Absent" } };
      window.__el.hass = { ...hass, states };
    })()""")
    m.page.wait_for_timeout(100)
    assert info.inner_text() == "Domicile · Absent"
    assert m.js("window.__mark === window.__el.shadowRoot.activeElement")
    assert m.errors() == []


def test_scenario_random_delay(mount) -> None:
    m = mount("fr")
    m.js("window.__el._config.scenarios.vacation.random_delay = 60")
    m.tab("scenarios")
    cards = m.root(".scenario-card")
    assert [t for t in cards.locator(".sc-name").all_inner_texts() if "Délai" in t][0].endswith("Délai 0 à 60 min")
    assert m.root('.sc-name .rule-scen').count() == 1  # nothing shown at 0
    m.click('[data-action="scenario-edit"][data-id="vacation"]')
    field = m.root('[data-scenario-field="random_delay"]')
    assert field.input_value() == "60"
    for typed, sent in (("5", 5), ("250", 60), ("", 0)):
        field.fill(typed)
        m.click('[data-action="scenario-edit-save"]')
        assert m.ws("cover_automatic/scenario/update")[-1]["random_delay"] == sent
        m.click('[data-action="scenario-edit"][data-id="vacation"]')
    m.click('[data-action="scenario-edit-cancel"]')
    m.click('[data-action="scenario-add-start"]')
    m.root('[data-scenario-field="name"]').fill("Test")
    # Opening the help keeps what was typed
    m.root('[data-scenario-field="random_delay"]').fill("15")
    m.click('.sc-delay-label [data-action="hint-toggle"]')
    assert m.root('[data-hint-panel="scenario-new:scenario_delay_hint"]').is_visible()
    m.click('[data-action="scenario-add-save"]')
    assert m.ws("cover_automatic/scenario/add")[-1]["random_delay"] == 15
    assert m.errors() == []
