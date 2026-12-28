"""Clock times of the panel: format of the Home Assistant profile, typed times."""
from __future__ import annotations

import json

import pytest

RULE = "fermer_la_nuit"
FIELD = f'[data-action="cond-param"][data-rule="{RULE}"][data-key="{{}}"]'
TIME_RULE = """window.__patchConfig = (cfg) => {
  cfg.rules.fermer_la_nuit.conditions = [{type: "time_between", params: {start_time: "10:00", end_time: "20:00"}, group: 0}];
  return cfg; };"""


def _open_rule(m) -> None:
    m.tab("rules")
    m.click(f'.rule-info[data-id="{RULE}"]')
    if m.root(FIELD.format("start_time")).is_hidden():
        m.click(f'[data-action="rule-cond-collapse"][data-rule="{RULE}"]')


@pytest.mark.parametrize(("lang", "time", "browser_lang", "am_pm"), [
    ("en-GB", "language", "en-US", False),  # issue 10
    ("en", "language", "fr-FR", True),
    ("fr", "language", "en-US", False),
    ("de", "language", "en-US", False),
    ("fr", "12", "fr-FR", True),
    ("en", "24", "en-US", False),
    ("fr", "system", "en-US", True),
    ("en", "system", "fr-FR", False),
])
def test_format_of_the_profile(mount, lang, time, browser_lang, am_pm) -> None:
    m = mount(lang, init_script=TIME_RULE, time=time, locale=browser_lang)
    _open_rule(m)
    values = [m.root(FIELD.format(k)).input_value() for k in ("start_time", "end_time")]
    assert values == (["10:00 AM", "8:00 PM"] if am_pm else ["10:00", "20:00"])
    text = m.root(f'[data-rule-timeline="{RULE}"]').inner_text()
    assert ("10:00 AM – 8:00 PM" if am_pm else "10:00 – 20:00") in text
    assert ("6 PM" if am_pm else "18h") in text
    m.tab("log")
    cell = m.root("td.nowrap").first.inner_text()
    assert ("AM" in cell or "PM" in cell) is am_pm


def test_typed_times_are_stored_in_24_hours(mount) -> None:
    m = mount("en", init_script=TIME_RULE)
    _open_rule(m)
    end = m.root(FIELD.format("end_time"))
    stored = f"window.__el._edRule('{RULE}').conditions[0].params.end_time"
    # Half-typed: previous value kept, not marked yet
    end.fill("9:3")
    assert m.js(stored) == "20:00" and "input-invalid" not in (end.get_attribute("class") or "")
    end.fill("21:30")
    end.press("Tab")
    assert end.input_value() == "9:30 PM" and m.js(stored) == "21:30"
    # Not a time: marked, not saved
    end.fill("25:00")
    end.press("Tab")
    assert "input-invalid" in end.get_attribute("class")
    m.root(FIELD.format("start_time")).fill("7:15 am")
    m.click(f'[data-action="rule-save"][data-id="{RULE}"]')
    assert m.ws("cover_automatic/rule/update") == []
    end.fill("8:45 pm")
    end.press("Tab")
    assert "input-invalid" not in end.get_attribute("class")
    m.click(f'[data-action="rule-save"][data-id="{RULE}"]')
    params = m.ws("cover_automatic/rule/update")[-1]["conditions"][0]["params"]
    assert params == {"start_time": "07:15", "end_time": "20:45"}


def test_profile_changed_while_open(mount) -> None:
    m = mount("fr", init_script=TIME_RULE)
    _open_rule(m)
    m.js("window.__el.hass = {...window.__hass, locale: {...window.__hass.locale, time_format: '12'}}")
    assert m.root(FIELD.format("end_time")).input_value() == "8:00 PM"


def test_parse_and_text(mount) -> None:
    m = mount("fr")
    cases = {"20:00": 1200, "8:05": 485, "20h00": 1200, "8:00 PM": 1200, "8pm": 1200, "12:00 am": 0, "12:30 p.m.": 750,
             "22:00:30": 1320, "": None, "8": None, "24:00": None, "10:60": None, "13:00 PM": None, "0:10 AM": None, "abc": None}
    got = m.js(f"""(async () => {{ const t = await import("/custom_components/cover_automatic/panel/time.js");
      return [{json.dumps(list(cases))}.map(t.parseClock), [0, 720, 1199.6].map(x => [t.clockText(x, true), t.clockText(x, false)])]; }})()""")
    assert got[0] == list(cases.values())
    assert got[1] == [["12:00 AM", "00:00"], ["12:00 PM", "12:00"], ["8:00 PM", "20:00"]]


def test_live_values(mount) -> None:
    m = mount("en")
    fmt = "window.__el._formatCondActual({{actual: '{}', kind: '{}'}})"
    assert m.js(fmt.format("00:51", "time")) == "12:51 AM"
    assert m.js(fmt.format("16:08", "sun_time")) == "4:08 PM"


@pytest.mark.parametrize(("time", "hour"), [("12", "6 PM"), ("24", "18h")])
def test_sun_drawings(mount, time, hour) -> None:
    m = mount("en", time=time)
    m.tab("rules")
    m.click(f'.rule-info[data-id="{RULE}"]')
    # Hours of the axis on one line
    assert m.js("""[...window.__el.shadowRoot.querySelectorAll('.tl-ticks span')]
      .every(e => e.offsetHeight === 0 || e.offsetHeight < 20)""")
    m.tab("settings")
    assert hour in m.root("#compass-svg").first.text_content()
    assert ("6 PM" if time == "12" else "18:00") in m.root("svg.sun-today").text_content()


@pytest.mark.parametrize("windows", [[[600, 700], [1330, 1430]], []])
@pytest.mark.parametrize("am_pm", [True, False])
def test_facade_times_fit(mount, am_pm, windows) -> None:
    """Lit twice a day, or not at all: the text on the right is not cut off."""
    m = mount("en")
    right = m.js(f"""(async () => {{ const sky = await import("/custom_components/cover_automatic/panel/sky.js");
      const box = document.createElement("div"); box.style.width = "720px"; document.body.appendChild(box);
      box.innerHTML = sky.renderSunToday({{ samples: [{{min: 0, elevation: 0}}, {{min: 1440, elevation: 0}}], nowMin: null,
        amPm: {json.dumps(am_pm)}, labels: {{ noSun: "pas de soleil aujourd&#39;hui" }},
        facades: [{{ name: "N", color: "red", windows: {json.dumps(windows)} }}] }});
      return Math.max(...[...box.querySelectorAll("text")].map(t => {{ const b = t.getBBox(); return b.x + b.width; }})); }})()""")
    assert right <= 720


def test_invalid_time_can_be_cancelled(mount) -> None:
    """Nothing else changed: both buttons usable, reason below the field."""
    m = mount("fr", init_script=TIME_RULE)
    _open_rule(m)
    end = m.root(FIELD.format("end_time"))
    cancel, save = (m.root(f'[data-action="rule-{a}"][data-id="{RULE}"]') for a in ("cancel", "save"))
    assert cancel.is_disabled() and save.is_disabled()
    end.fill("25:00")
    end.press("Tab")
    assert cancel.is_enabled() and save.is_enabled()
    assert "20:00 ou 8:00 PM" in m.root(".field-error").inner_text()
    # Corrected to the saved value: nothing left to save
    end.fill("20:00")
    end.press("Tab")
    assert m.root(".field-error").count() == 0 and cancel.is_disabled() and save.is_disabled()
    end.fill("25:00")
    end.press("Tab")
    cancel.click()
    m.click('[data-action="confirm-yes"], [data-action="confirm-ok"]')
    assert end.input_value() == "20:00" and m.root(".field-error").count() == 0
    assert m.ws("cover_automatic/rule/update") == []


def test_very_old_time_condition(mount) -> None:
    m = mount("fr", init_script=TIME_RULE.replace("start_time", "start").replace("end_time", "end").replace("20:00", "21:00"))
    _open_rule(m)
    assert [m.root(FIELD.format(k)).input_value() for k in ("start_time", "end_time")] == ["10:00", "21:00"]
    assert "10:00 – 21:00" in m.root(f'[data-rule-timeline="{RULE}"]').inner_text()
