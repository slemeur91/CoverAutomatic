# Changelog

All notable changes to this project are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).


## [2.11.1] - 2026-12-28

### Changed

- Internal: the function that applies the positions (complexity 32) is split into short ones (10 at most). No change in behavior.

### Fixed

- Closing command of a rule lost, then window sensor (lock) unavailable: the cover was paused as if it had been moved by hand. It now stays where it is, and the command is sent again once the sensor is back.
- Sun today (Settings > House): the text "no sun today" was cut off on the right in French.

## [2.11.0] - 2026-12-28

### Added

- Lost commands of the protections are sent again, like those of the rules: a cover that does not react at all when its window opens (lock), is tilted (vent position) or when the wind protection starts gets the command again after its travel time (at least 30 s), twice at most, with the tilt if one is set. The same applies when the cover finished the move of its previous rule instead. Never after a move by hand, nor once the protection has ended. The log shows each resend, and when the cover still does not react (then left alone until the window, the rule position or the cover changes, without pausing it). A command sent while the cover was unavailable is sent again when it is back, and one lost during the startup of Home Assistant once the 2 minutes of startup are over. With "Reload the integration if the cover does not react", the integration is reloaded first, then the command is sent again.

### Fixed

- Lost command of a window, tilted window or wind protection that ended meanwhile, or that a rule replaced: the cover was paused as if it had been moved by hand.
- Same false pause when the command of a rule was lost, the cover became unavailable and another rule took over before it was back, when it stayed unavailable for more than 5 minutes, or when the automation was switched off meanwhile.
- Option "Reload the integration if the cover does not react": another cover of the same integration, travelling during the reload or still unavailable after it, could be paused as if it had been moved by hand.
- Slats that stop more than 2 % away from the tilt of the rule got the same command at every cycle (10 s). It is now sent again only when the slats did not react, twice at most, until the rule, its tilt or the slats change.
- Time windows following each other to the minute ("22:00-23:59" then "00:00-06:59"): neither was true during the last second of the first one, and since 2.7.0 the rules were evaluated right then. A lower priority rule could move the covers for one second, at midnight for example. A window now lasts until the very end of its last second.
- Random delay of a scenario: renaming a rule moved at once the covers still waiting for it; `import_config` made the covers wait, unlike an import from the panel.
- Lost command of a safety rule while the automation is switched off: it was not sent again.

## [2.10.1] - 2026-12-28

### Changed

- The start and end time of the "Time between" condition are now typed in a text field instead of the browser's time picker. Both `20:00` and `8:00 PM` are accepted; an invalid time is marked and cannot be saved.

### Fixed

- Times follow the "Time format" of the Home Assistant profile (language, system, 12 or 24 hours) everywhere in the panel: time fields, condition summaries and live values, time bars, sun drawings and log. The time fields followed the language of the browser (AM/PM with Home Assistant in English (GB), [#10](https://github.com/slemeur91/CoverAutomatic/issues/10)) and the log ignored the profile setting. Rules are still stored in 24 h and work as before.
- Sun today (Settings > House): the hours of a facade lit twice a day were cut off on the right.
- Cover paused, moved or stopped by hand, then resumed within the settle time of our last command: it was paused again instead of following its rule (since 2.10.0).
- Rule editor: with an invalid number or time in a condition and no other change, Cancel and Save stayed greyed out. They can now be used, and the reason is shown below the field.
- Very old "Time between" conditions (`start` / `end`): the editor showed 08:00 – 20:00 instead of their real times. The rules themselves were applied correctly.

## [2.10.0] - 2026-12-26

### Added

- Random delay per scenario (presence simulation): "Random delay (max, in min)" in the scenario editor, 0 to 60, 0 by default (nothing changes). Each time a rule takes over, each cover waits for its own time drawn between 0 and this maximum; the scenario card shows the setting next to the name. If the rule ends before, the cover does not move. Never delayed: safety rules, open windows, venting, wind protection, the return after one of them or after a pause, a scenario change, a rule that takes over because you edited the rules, re-arming and a requested resend.

### Fixed

- Window opened just as the cover started to close: a cover still reported as open was locked "in place" and ended up closed in front of the open window. It is now sent back to its lock position (the option "Keep current position when the window opens" still sends no command).
- Window tilted while the cover was closing: the cover ended up closed and paused. It now stops at its vent position.
- Resume (service, switch, card), end of a pause or of a safety rule while the cover was still moving on our command: the end of that move was taken for a manual command and the cover was paused again.

## [2.9.0] - 2026-12-24

### Added

- Time bars: the rule editor shows today's timeline of the conditions that follow the clock or the sun (time range, dawn, sunrise, sunset, dusk with their offsets, sun on the facade) and the resulting hours of the rule, with a line for the current time. Each scenario card shows one bar per rule that has such a condition, in priority order. A pale bar also depends on the covers or the other conditions. The bars follow the edits before saving. Display only: the rules work as before.

### Changed

- Covers list: "Re-arm all" is now on the right, next to "Send positions again" (re-arm first), instead of after "Add covers".
- Rule editor: the action (target position, tilt, "Do nothing") now comes just before the conditions, after the scenarios, facades and covers. A blue bar and title separate the "Action" and "Conditions" sections, and the condition blocks have a darker background so they stand out.
- Rules tab and scenario cards: the "#1", "#2"… numbers are removed, the rules are already listed in priority order.
- Changes are taken into account at once: a sensor change, the "resume" services, the automation switches and a cover moved to another facade no longer wait for the next calculation (up to 10 seconds). The rules are still evaluated every 10 seconds, now with Home Assistant's own timer instead of each calculation requesting the next one.
- Simpler code: one place for the real position sent to a cover (inverted, open/close only) and for locking a cover on an open window; unused texts, styles and functions removed.

### Fixed

- Window closed (or wind protection ended) while the cover was still moving to its protective position: the end of that move was taken for a manual command and the cover was paused.
- A sensor reporting "nan" or "inf" is now an unreadable value: a condition with NOT was met.

## [2.8.4] - 2026-12-15

### Fixed

- Covers list: the "Send positions again" and "Re-arm all" buttons were missing when every Home Assistant cover was already managed (the toolbar was only shown while covers could be added). The toolbar is now always shown, with "Add covers" only when there are covers to add.
- Rule editor: "Save" and "Cancel" are greyed while a save is on its way, so a double click no longer sends the rule twice.

### Changed

- Simpler code for the covers included by a facade in the rule editor (no behaviour change).
- Wiki: "Re-arm all" is described above the covers list, as "Add covers" is not always shown.

## [2.8.3] - 2026-12-15

### Added

- Rule editor: "Cancel" button left of "Save". After a confirmation, it brings the rule back to its last saved version and keeps the editor open. Both buttons are greyed while the rule has no unsaved change.

## [2.8.2] - 2026-12-15

### Changed

- Rule editor: the covers of a chosen facade are shown greyed and selected in the covers list, with the tooltip "Included by the facade …", and cannot be clicked: the facades and the covers of a rule add up, so choosing a facade already targets all its covers. Unselecting the facade gives them back their own selection. The explanation of the facades and covers fields says so. How rules target covers is unchanged.

## [2.8.1] - 2026-12-14

### Added

- Covers list: button "Send positions again (n)" at the right end of the toolbar, for every cover with the option "Always send the command" (hidden when there is none). The "Re-arm all" button is now next to "Add covers".

### Changed

- Covers with the option "Always send the command": in the panel and on the card, the Open or Close button already requested stays greyed but can be clicked, so the command can be sent even if Home Assistant believes the cover is already there. Other covers are unchanged.

### Fixed

- Covers with the option "Always send the command": 100 % and 0 % are sent with the open and close commands (rules, window lock, venting, wind protection, resend). Some integrations ignore a position they believe already reached, so the cover did not move. Other positions still use the position command.

## [2.8.0] - 2026-12-13

### Added

- Covers that do not report their real position (Home Assistant keeps showing the last position it asked for after a move with the remote): new cover option "Always send the command (real position unknown)", off by default. The position is sent even if the cover seems to be in place, once at each change of winning rule or target, and when the automation takes the cover back (end of a pause, window lock, venting or wind protection). Never at every cycle: a move with the remote is kept until the next change. A Home Assistant restart or enabling the option does not move the covers. The minimum change and the minimum time between moves do not hold back these commands; pauses, window lock, wind protection and command stagger still apply. The option is suggested in the cover sheet when Home Assistant reports an assumed state.
- Service `cover_automatic.resend` and button "Send the position again now" in the cover sheet: send the position of the rule again on request, for any cover (service without `entity_id`: every cover with the option). Ignored for a cover no rule drives at that moment or that is unavailable; a request is never kept to be sent later.
- Activity log and logbook: a command sent to a cover that seemed to be in place is shown as sent again.

## [2.7.1] - 2026-12-11

### Changed

- Rule editor: the entity fields of the conditions "State is" and "Numeric value" (created before the Home Assistant conditions; the add menu now creates Home Assistant conditions) show the entity name and its current state below, as the entity fields of Settings and of the cover sheet do, for example "Domicile · Présent". The state is translated by Home Assistant (unit added when Home Assistant does not format it). The field keeps the entity id, which is what is saved. An id no entity has shows "Entity not found" in orange, without blocking the save (the entity may not be loaded yet); an empty field or a text being typed shows nothing. The line follows the typing (a pick in the suggestion list included) and the state changes, without rebuilding the field: no lost focus, the suggestion list stays open. The "current value" line of the Home Assistant conditions is unchanged.
- Rule editor lighter on large installations: its entity fields (conditions and Home Assistant conditions) share a single list of suggestions instead of one list of every entity per field.

## [2.7.0] - 2026-12-04

### Changed

- Time conditions take effect on time: the rules were only evaluated again every 60 s or when a tracked entity changed, so "between 06:00 and 22:00", "after sunset +30 min" or the end of a "For at least" duration could act up to a minute late. After each update cycle (startup grace period included), the integration now sets a single timer at the next moment a condition can change with the clock alone (start and end of a time window, today and tomorrow; the sun events plus each offset configured in the enabled rules; midnight for day of the week, workday and "today's" sun events; the end of the stability durations running) and asks for an update 0.2 s after it. The update it triggers is an ordinary one: the minimum time between changes, wind protection, window locks and pauses still apply. Home Assistant conditions keep the 60 s scan. If the next moment cannot be computed, it is logged and the 60 s scan goes on.
- Panel: each rule is framed together with its editor, like a scenario card (2 px border, green when the rule wins, blue when its editor is open, highlighted while a rule is dragged over it). The cards, scenario cards and the Settings menu now have a 2 px border too; inner boxes, chips and buttons keep 1 px.

## [2.6.0] - 2026-12-03

### Added

- Météo-France alert states (Home Assistant 2026.12): the alert sensor now reports `green` / `yellow` / `orange` / `red` instead of `Vert` / `Jaune` / `Orange` / `Rouge`, so a rule condition testing the old French state was never met any more. A one-shot migration converts these values in the Home Assistant conditions of the rules (nested `and` / `or` / `not` and value lists included, YAML text regenerated). Only the state of a sensor of the Météo-France integration that publishes the new states is converted: the per-risk attributes ("Vent violent"…), still in French, and every other entity are left alone, as is a condition that also tests another entity. While the sensor is not loaded yet, or Home Assistant still uses the French states, the migration waits and is tried again at the next update. Each conversion is written to the activity log.
- States absent from the possible values: a "state" condition that tests a value its entity cannot take (renamed `input_select` option, states translated by an integration…) gets a ⚠ on its chip in the rule list and a message under the condition in the editor, and an enabled rule with such a condition raises a warning in Home Assistant's Repairs, removed once it is corrected (no warning is raised during the 2 minutes after startup, while entities are still loading). Only entities that publish their possible states (`options`: enum sensors, `input_select`, `select`) are checked; `unavailable` and `unknown` are always accepted, attributes and missing or unavailable entities are not judged. Nothing is blocked or changed: the rule still saves and runs as configured.
- Setting "Flag states absent from the possible values" (Settings › Automation, on by default) to turn this warning off, in the panel and in Repairs.

## [2.5.2] - 2026-12-02

### Added

- Covers tab: an automation switch in front of the status of each cover (issues #6 and #7), the same setting as "Automation enabled" in the cover sheet. It is saved at once without opening the sheet, works with the keyboard, follows changes made elsewhere (sheet, switch entity, service) and turns back if the save fails. A locked, venting or paused cover keeps its switch on: it stays automated.
- Entity fields can be typed or pasted (issue #7): the window, vent, temperature and occupancy sensors of the cover sheet, and the six entity fields of Settings, are now a search field with suggestions instead of a long list. An entity id (spaces and capitals are ignored) or the exact name of an entity is accepted (a name shared by several entities asks for the id); the entity name and its current value are shown below. An unknown entity or one of another domain is refused with the reason: the cover sheet keeps the saved value, Settings are not saved until it is corrected. Emptying the field removes the sensor.

## [2.5.1] - 2026-12-02

Includes the changes of upstream 1.63.13 and 1.63.14.

### Changed

- The panel no longer paints its own background, so themes that set a panel background (Home Assistant 2026.11 and newer) show through. The cards, menus, sticky headers and the cover sheet keep their own background.
- The integration declares its category (blinds and curtains), so it is sorted correctly in the Home Assistant Marketplace.
- Removed the dark-theme brand images, identical to the regular ones: Home Assistant falls back to the regular images automatically.
- HACS: removed the unused `render_readme` key from `hacs.json`.
- Tested against Home Assistant 2026.11.3 (CI now tests 2026.3.0 and 2026.11.3).

## [2.5.0] - 2026-12-01

### Added

- End of a pause (original issue #10): setting "End of the pause", global (Settings › Automation) and per cover (Global or its own choice). "After a duration" (default) keeps the previous behaviour. "At the next rule change" keeps the pause, without a time limit, until another rule wins for the cover or none does. "Whichever comes first" adds the duration as the maximum. Rules are compared, not positions, and safety rules are left out. The pause ends in the update cycle that sees the change (once the cover has been still for 30 s when it is being moved); with a vent sensor open the cover goes back to venting. Resume on matching position, the resume buttons and services, safety rules, window lock and wind protection can still end it earlier.
- Each pause keeps the way it was started with: a settings change applies to the next pause. A new manual move during the pause changes nothing; calling the `pause` or `pause_all` service again starts the pause over. Pauses survive a restart, an import and the renaming of their rule. After a restart, rules are compared only after the startup grace period plus the longest condition duration of the cover's rules ("For at least", and a fixed "for:" of Home Assistant conditions), because these durations start over; the maximum duration keeps running.
- Covers tab and dashboard card: no remaining time when the pause has no time limit; with "Whichever comes first" it is the maximum. The "Pause end" sensor has no value without a time limit. The Home Assistant logbook says how a pause will end, and names the new rule when a rule change returns the cover to Auto.

### Changed

- Maximum pause duration raised from 480 to 1440 minutes (24 h). The default stays 10 minutes.

## [2.4.1] - 2026-11-29

### Added

- Stability duration for the integration's own conditions (original issue #1): field "For at least (min)" in sun on facade, sun elevation, temperatures, outdoor vs indoor, room occupied, weather, entity state and numeric value. The condition only counts once it has stayed met that long without interruption, and stops counting as soon as it is no longer met, like the "for:" of a native Home Assistant condition (whose own duration is unchanged). With NOT, the duration applies to the inverted result. 0 (default) = immediately, not stored; time and calendar conditions have no duration. The duration starts again after editing the condition, a restart, or a while without evaluation (rule outside the active scenario or disabled). Decimal minutes are rounded. Converting a legacy entity condition to a Home Assistant condition keeps its duration (except with NOT).

## [2.4.0] - 2026-11-28

### Added

- Cover renaming (issue #5): pencil next to the name at the top of the cover sheet; Enter saves, Escape cancels. An empty name, the Home Assistant name itself, or "Back to the Home Assistant name", makes the cover follow its Home Assistant name again. A name already used by another cover is accepted with a warning.
- The new name is used everywhere: Covers tab, dashboard card (the CoverAutomatic name now comes before the Home Assistant one), attribute `cover_name` of the status sensor, activity log, and the CoverAutomatic device of the cover. Entity ids never change, so automations and dashboards keep working. The devices also take the names of an imported configuration.

### Changed

- A cover without a name of its own follows its Home Assistant name, also when that name changes later (it used to be copied once when the cover was added). Covers added before 2.4.0 keep their name as their own name.

## [2.3.0] - 2026-11-28

### Added

- Safety rule with manual re-arm (issue #4): option "Manual re-arm" of a safety rule, shown left of the safety switch only when the rule is a safety rule. Once the rule took a cover over, the cover stays at the rule's position after its conditions stop matching (smoke detector back to off): no other rule moves it and a manual move creates no pause. An open window and a higher safety rule keep the hand. The hold survives a restart; no new hold is created during the startup grace period. The hold is released when the rule is deleted, disabled, loses the option or no longer targets the cover.
- Re-arm: button "Re-arm" next to the new red status "Safety" in the cover list, "Re-arm all (n)" right of "Add covers", and the same on the dashboard card ("n to re-arm" chip, "Re-arm all" and per-cover "Re-arm"). A re-armed cover returns to Auto (Manual with its automation off) and its rule applies right away. Re-arming is refused while the rule's conditions still match (button disabled, refusal logged).
- Home Assistant: service `cover_automatic.rearm` (every held cover, or the given covers), button entity "Re-arm all", binary sensor "Safety re-arm needed" (count and covers in attributes), status sensor state "safety" with the attributes `safety_latched` and `rearm_blocked`.
- Activity log: entries for a cover held until re-armed, re-armed, re-arm refused, and a hold released because the rule changed or was deleted.

### Changed

- Rule editor, Scenarios line: the scenarios stay on the left (wrapping when needed); manual re-arm and the safety switch are on the right, the safety switch last.

## [2.2.1] - 2026-11-20

### Changed

- "Do nothing" rule: while such a rule drives a cover, a manual move no longer pauses it. There is no target position to protect: the new position is simply taken as the current one, and the next rule takes over as soon as the "do nothing" rule stops matching. Covers driven by a position rule, or by no rule at all, are paused by a manual move as before.

## [2.2.0] - 2026-11-19

### Added

- Wind protection per cover: cover option "Wind protection" (cover sheet, Automation section, on by default). A cover with the option off ignores the wind protection: it keeps following its rules during a storm and a manual move pauses it as usual (e.g. only the awnings of a pergola need protecting). Switching the option off during a storm hands the cover back to its rule right away (an open window still locks it); switching it on protects it at once. Settings › Wind shows how many covers are protected; the cover sheet summary shows "No wind protection". Existing configurations keep every cover protected.
- Rule action "Do nothing": a checkbox on the new Action line of the rule editor, right of the target position and tilt. When such a rule wins, the cover is not commanded and the lower rules (shading included) are ignored. The position and tilt fields are emptied and greyed while it is checked; their values are kept and come back when it is unchecked. A "do nothing" rule cannot be a safety rule (the switch is hidden). The collapsed rule shows "Do nothing" once instead of the position bars, the cover list shows a hand icon after the rule name and the activity log writes "rule → do nothing". Also available in the add-rule form.
- Pending rule: a cover in manual mode, paused, window locked or wind protected (or any cover with the global automation off) shows in the Rule column of the cover list the rule it would follow back in Auto, greyed, with a pause icon and its target in a dashed tag on the right, on a single line (a long name is shortened). The tooltip gives the status and the target. Display only: nothing is commanded or logged. The active rule sensor gets the attributes `pending_rule` and `pending_target_position`.

### Changed

- Rule editor: the name has its own line; target position, tilt and "Do nothing" are on the Action line.
- Internal: the rule log entry and the pending rule are computed in their own methods (`_async_update_data` complexity 17 → 15).
- Settings › Wind: the introduction says that only the protected covers move, and how to exclude a cover (option of its cover sheet).
- Screenshots of the README and the wiki updated (cover list, rule editor, wind settings, cover sheet Automation section).

### Fixed

- Panel: after an update, a browser still holding the previous version no longer logs "the name cover-automatic-panel has already been used" (the new version is used after a page reload).

## [2.1.11] - 2026-11-08

### Fixed

- Home Assistant shutdown: as soon as Home Assistant starts stopping, no cover is commanded any more. During the shutdown the other integrations disconnect and report false states (an Apple TV "off" while it is still playing); a rule that stopped matching for that reason could move a cover in the last seconds before the restart (a cover closed for a film opened). State changes are ignored, no rule is evaluated or applied, pending wind and slat commands are cancelled and no integration reload starts. After the restart the startup grace period applies as before.

### Added

- Activity log: entry "Home Assistant stopping: cover commands suspended until restart" when the shutdown begins.

## [2.1.10] - 2026-11-03

### Fixed

- Lock and vent positions and slat positions outside 0 to 100 are brought back to the nearest limit, in the cover sheet and in Settings › Automation, and the field shows the saved value. Before, the cover sheet marked the field as invalid and saved nothing, and in the settings a single such value made Home Assistant reject the whole save. Decimals are rounded; an emptied lock or vent position in the settings still keeps the stored value. From upstream 1.63.12 (its backend part, limiting the per-cover slat positions to 0–100, was already present).

### Changed

- README: states that this version includes the fixes of the original project up to v1.63.12.

## [2.1.9] - 2026-10-28

### Added

- Cover option "Reload the integration if the cover does not react" (cover sheet, Automation section, off by default), for integrations that stop executing commands without any error: the cover neither moves nor changes state until the integration is reloaded. On the first command such a cover ignores, the integration is reloaded instead of the command being resent. Covers of the same integration failing within 20 s share one reload; once they are available again (60 s at most), their positions are read again and the apply cycle commands each one again without waiting for the minimum time between changes. An integration is reloaded at most once every 30 minutes; otherwise, or when it cannot be reloaded (YAML), the command is resent as before.
- While a cover waits for or goes through the reload, it gets no command and no manual override detection (its position did not change, the unavailable states of the reload are ignored). A cover someone moves while waiting leaves the reload request and is handled as a manual move; the reload is dropped when no cover is left.
- Activity log (Log tab) and logbook: one entry per reload request, and one per reload (integration, number of covers, covers that asked for it) or failed reload.

## [2.1.8] - 2026-10-27

### Fixed

- Cover sheet: number and text fields are saved when you leave the field or press Enter, no longer 500 ms after each keystroke. A short pause while typing no longer stores a partial value ("2" while typing "24"). Closing the sheet (close button, Escape, another cover) saves the field being edited first. From upstream 1.63.9.
- Cover sheet on phones and tablets: tapping outside the field being edited ends the entry, saves the value and hides the keyboard (iOS kept the focus in the field). From upstream 1.63.10.
- Window and tilt sensors: the last readable state of each sensor is kept while it is unavailable. A report without a real change (Zigbee reconnect, attribute-only update) is ignored for the window lock too, and a window opened or closed while the sensor was unavailable is handled as soon as the sensor reports again, instead of at the next status sync. The first report after a restart still leaves the tilt sensor to the status sync, so it cannot end a manual pause. From upstream 1.63.11.

### Changed

- README: states that this version includes the fixes of the original project up to v1.63.11.

## [2.1.7] - 2026-10-23

### Fixed

- Manual moves through gateways with sparse reports (Velux KLF 200) were sometimes missed: a remote opening first reported as `open` at 2 % did not pause the cover, and the rule sent it back while it was opening. A closed -> open or open -> closed change without a command from the integration is now a manual move whatever the first position, and a 2 % deviation now counts (it had to exceed 2 %).
- The apply cycle no longer commands a cover that moved a moment ago without reaching where the integration left it: it waits until the cover is still (its settle time), so its next reports tell a manual move from a slow own move. Safety rules do not wait.
- False manual pauses on slow covers: a reported position closer to the commanded target now restarts the settle time, also during the settle time. A cover moved after others by its gateway (queued commands, longer than its learned travel time) is no longer paused when its last positions arrive after the usual settle time.

### Changed

- Manual pause diagnostics: the activity log entry (panel's Log tab), the logbook text and the Home Assistant log now give the expected and read positions and the first position the cover reported after the last command, with its delay (for example "expected 100 %, read 0 %; first report 100 % 2 s after the last command"), to tell a manual move from a gateway announcing the target before moving.
- README: states that this version includes the fixes of the original project up to v1.63.8. Upstream 1.63.8 (rules react to their state, numeric state and workday entities right away, also after a rule is added or edited in the panel) was already present: those entities are tracked, and the tracking is refreshed after every rule, scenario and settings change.

## [2.1.6] - 2026-10-21

### Added

- Settings › House: sky compass, north at the top (the sky seen from above: horizon on the outer ring, zenith in the centre). The house stays in the middle, turned by its rotation and still draggable (rotation values unchanged). It shows today's sun path with the hours, the current sun (from `sun.sun`), the moon with its phase, the yearly sunshine sector, and one ring per house side, centred on the direction that side faces and spanning the 180° from which the sun can light it (the part the sun never reaches drawn faint).
- Settings › House: sun information (azimuth, elevation, sunrise and sunset) and moon information (phase, illumination, position) next to the compass.
- Settings › House: "Facade sunshine today", the sun's elevation curve over the day with the current time and position (the part below the horizon squeezed under 0°), and one strip per facade showing when the sun is on it, with the times. Same test as the "Sun on facade" condition.
- Sun path, moon and facade strips computed in the panel from Home Assistant's home location and time zone; redrawn when `sun.sun` changes.

### Changed

- Settings › House: the outdoor temperature is no longer repeated under the compass (it stays in the panel's information bar).
- README: states that this version includes the fixes of the original project up to v1.63.7. The upstream releases 1.63.1 – 1.63.7 were checked one by one: each fix is already present (window lock kept while its sensor is unavailable, rule disabled when its last cover or facade is deleted, import keeping local settings and runtime state, window lock around wind protection and staggered moves, no false pause after a short window opening, rule targets limited to 0–100 %, 120-minute cover pause kept after a restart, non-blocking import and export).

## [2.1.5] - 2026-10-20

### Fixed

- Dashboard card: with the command buttons, a card narrower than 680 px uses the two-line layout per cover, so the cover name and the active rule are no longer cut down to a few letters.

## [2.1.4] - 2026-10-20

### Added

- Manual commands: Open / Stop / Close buttons on every cover, in a new "Commands" column of the panel's Covers tab and on the dashboard card (option `show_commands`, on by default, in the card editor). They call `cover.open_cover` / `stop_cover` / `close_cover` on the cover entity itself (an inverted cover's displayed position is ignored), show only the commands the cover supports, and are disabled when the cover is already fully open or opening (open), fully closed or closing (close), or unavailable. Like any manual command, they pause the cover.

### Changed

- Dashboard card: the resume button of a paused cover is shown right after the remaining pause time.
- Covers tab: wider "Rule" column; the last change column header fits on one line ("Since change", "Changé il y a", "Seit Änderung") and its cells show short durations ("2 h 5 min").

## [2.1.3] - 2026-10-20

### Changed

- Services: the seven handlers are module-level functions registered from one table (bound to `hass`), instead of closures inside `async_setup_services`; file reading and writing of import/export are separate executor functions. No behaviour change.
- Code complexity checked by ruff (mccabe): new code stays at 15 or below. The ten older functions above it are marked with their current value, and CI caps them at the current maximum (35) so they cannot grow.
- Frontend tests: a characterization of the panel's event routing records, for each of the 94 actions reachable on 23 screens, the methods called and the state changed (`tests/frontend/fixtures/action_map.json`). It prepares the replacement of the click/change switches by per-module tables: the routing must stay identical. Every action rendered by the panel must be reached and must do something.
- Test fixtures: executor mocks of the service tests now pass the job arguments like Home Assistant does.

## [2.1.2] - 2026-10-16

### Changed

- Panel split into ES modules (core, one module per tab or area, translations, styles, constants) instead of a single 10,600-line file. The panel is now loaded as a module from a folder whose URL contains the version and the newest file time, so an update never mixes cached and new modules. No visible change.
- Coordinator split into mixin modules (state tracking, wind, window sensors, cover movements, positions, statuses); shared constants in `coordinator_common.py`. Log messages keep the coordinator's logger name. No behaviour change.
- Frontend tests: the panel and the card run in headless Chromium (Playwright) against the configuration fixtures: every tab and settings section renders in French and English, rule and cover edits and profile assignment send the expected WebSocket messages, filters work, and names containing HTML are escaped. Separate CI job.

## [2.1.1] - 2026-10-16

### Added

- Facades tab: each facade card shows today's sun entry and exit times next to its start and end azimuths ("no sun today" when the sun does not reach it).

### Changed

- Facades tab: the covers of a facade follow the "Associated covers" label on the same line.
- README, wiki and screenshots updated (facades tab).
- Comfort `number` entities: a new value is saved after a short delay, so a slider or an automation sending several values in a row causes a single write.
- Comfort profile of the active scenario computed without building the profile lists (evaluated for every cover and condition).
- Refreshes requested by state changes belong to the config entry and are cancelled on unload.
- The integration version shown in the panel is kept per config entry instead of a module global.
- The rule engine reads the setpoints and sun settings of a profile through the storage accessors.
- Unexpected errors (tilt command, export path validation) are logged with their traceback; a native condition whose template cannot be inspected is logged at debug level.
- Tests regrouped by functional area (engine, storage/API validation, coordinator statuses and edge cases).

### Fixed

- Rules tab: changing a filter so that the open rule no longer matches it now closes that rule instead of leaving it displayed. With unsaved changes, a confirmation is asked first; cancelling keeps the previous filter.
- Wind protection: an infinite wind speed reading is ignored like an invalid one, instead of triggering the protection.
- The traceback of a failing condition is attached to its log entry.

## [2.1.0] - 2026-10-15

### Added

- Comfort profiles A and B: each scenario uses profile A, profile B or none (Settings › Sensors, one column per profile; a click adds a scenario to a profile, taking it out of the other one, or removes it; a new scenario joins A). Each profile has its own cold and hot setpoints and hysteresis; the active scenario decides which one applies. A scenario without profile has no setpoints: "Room temperature" is never met and "Sun on facade" only follows the sun position.
- Sun exposure: the "Sun on facade" behaviour (cold room, room between the setpoints) is set per profile, in two columns. The sunshine sensor stays common.
- Cover sheet: own setpoints and hysteresis for profile A and for profile B (empty = global value of the same profile).
- Six `number` entities on the CoverAutomatic device: cold setpoint, hot setpoint and hysteresis of each profile. The cold setpoint must stay below the hot one.
- Defaults of a new installation: 21 / 23 °C for profile A, 22 / 24 °C for profile B.
- Activity log: every change of the active scenario is logged (new "Scenario" type and filter, "Everyday → Winter"); also written to the Home Assistant logbook when enabled.
- Cover sheet: a warning appears in a profile block when its setpoints are inconsistent (own value mixed with a global value changed since, cold ≥ hot); the engine then uses the global setpoints of the profile.
- Rule editor: more compact layout — name, target position and tilt on one line, each label beside its field and a wider gap before the scenarios; scenarios and the safety switch on one line; facades and covers with their label on the left; the condition operator, the operator between groups and "Add a group" on one line each; the ⓘ help buttons sit next to the labels. The tilt field is hidden when no cover of the rule can tilt its slats (it reappears when such a cover is selected, or when a tilt is already set).
- Rules tab: the scenario filter comes first (same order as in the rule editor: scenarios, facades, covers).
- Rules tab: the scenarios of each rule are shown after its name ("All scenarios" when it belongs to every one; struck through where it is switched off in the Scenarios tab).

### Changed

- When the scenario switches to the other profile, the comfort mode of each room is recomputed from the new setpoints (the hysteresis memory of the previous profile is dropped).
- Room states renamed everywhere: "too cold", "mild" (between the setpoints) and "too hot" — sun exposure settings, "How does it work?" tables, the "Room temperature" condition and the states of the "Comfort mode" sensor. "Action between the setpoints" becomes "Action in a mild room"; "Action at the cold setpoint: let the sun warm the room" becomes "Action at the cold setpoint".
- Sun exposure tab: the introduction is now a structured help box (what the settings change, the three inputs, the two profiles, the answer by room state, advice for closing and opening rules); the hints under each setting are short summaries.
- README (FR / EN), wiki and screenshots updated for the comfort profiles, the new sun exposure tab, the compact rule editor and the scenario log.

### Removed

- The setpoints can no longer follow an entity (`input_number`, sensor…), globally or per cover: use the new `number` entities instead. On update, a setpoint that came from an entity gets the profile A default.
- Per-cover sun exposure settings: the behaviour is now global, per profile. On update, a setting forced to the same value on every cover becomes the global value, so the behaviour in use is kept.

## [2.0.8] - 2026-10-09

Code review of the changes made since 2.0.2.

### Changed

- Facades: changing the direction of an existing facade prefills the same azimuths as for a new one (90° on each side, trimmed to the sunshine sector); the former 90° wide preset is gone.
- Facades tab: the direction arrows follow the south-up compass (south up, north down).
- Compass: tick marks moved outside the ring, clear of the arcs.
- Dashboard card: redrawn only when an entity it shows has changed.
- README and README_EN: the new attributes of the status sensor and of the master switch are described.

### Fixed

- "Up to date" badge: theme colour (readable in dark mode); hidden as soon as the update check is switched off.
- Sunshine chip (panel and card): the threshold follows its entity when one is set.
- Rules filter: the counter no longer includes the rule kept visible only because it is being edited; the keyboard focus stays on the filter just changed.

## [2.0.7] - 2026-10-09

### Added

- Dashboard card: a sun follows the cover name while the sun is on the facade of that cover (the status sensor exposes `sun_on_facade`).
- Panel header: an "Up to date" badge next to the version number when the update check finds no newer release.
- Dashboard card: new information line (sun position, outdoor temperature, weather, sunshine), like the panel header; the master switch exposes the chosen sensors for this.

### Changed

- Dashboard card header in three lines: scenario on the left and automation switch on the right, then the information line, then the cover statuses with the "Resume all" button, reduced to its icon. A long weather label is shortened so that the information line stays on one line.

## [2.0.6] - 2026-10-08

### Changed

- Dashboard card: the room temperature moves to the second line, after the active rule; next to the cover name it shortened the names too much on a narrow card.
- README and README_EN: new screenshots of the V2 (French and English), in `.github/screenshots/fr` and `.github/screenshots/en`, and a link to the wiki.

### Fixed

- Rules tab: a filtered list keeps the real priority number of each rule.

## [2.0.5] - 2026-10-07

### Added

- Cover list: a red shield follows the rule name when the rule in control is a safety rule.

### Changed

- Settings > House: the compass draws an arc over the bearings the sun can reach, then two rings for the house sides (north + south, east + west) showing the bearings from which the sun lights each side, instead of one labelled arc per facade (the names piled up unreadably). A legend below lists the sunshine bearings and, for each of the four house sides, the bearings from which the sun can light it.
- Settings > House: the option added in 2.0.4 is renamed "Update the azimuths of existing facades", with more space above it.
- Rules tab: the enabled / disabled filter is removed (facade, cover and scenario remain).

## [2.0.4] - 2026-10-06

### Added

- Settings > House: option "Rotate existing facades with the house" (on by default). When off, changing the house rotation no longer shifts the azimuths of the facades already created; a new facade is still prefilled with the rotation applied.
- Rules tab: filter by facade, cover (directly or through its facade), scenario and enabled / disabled rules, with a "Clear" button and a counter. Reordering is disabled while a filter is active; the rule being edited always stays visible.
- Dashboard card: room temperature after the cover name, with the same colours and icons as the panel's cover list; new option `show_temp` (on by default). The status sensor exposes `room_temp_sensor` and `temp_color_thermometer` for this.

### Changed

- Settings > House: the compass is drawn with south at the top (north at the bottom, east left, west right). The stored rotation and azimuths are unchanged.
- New facade: the prefilled azimuths are trimmed on their sides to the bearings the sun can reach at the Home Assistant latitude (e.g. east at 48.8° N: 53° / 180° instead of 0° / 180°). Nothing is trimmed when it would split the window in two (facade facing north), between the tropics or in polar regions.
- Dashboard card: the safety rule icon is shown after the rule name instead of before it.

## [2.0.3] - 2026-10-04

### Added

- English documentation: `README_EN.md`, linked from the top of the French README.

### Changed

- New facade: the azimuth start / end fields are prefilled with the widest sun window of the chosen direction (90° on each side of the facade bearing, house rotation applied), e.g. south with a 20° rotation gives 110° / 290° instead of 135° / 225°. The values follow the direction selector and stay editable. Changing the direction of an existing facade keeps the previous 90° preset.

### Fixed

- Rule editor: the Save button could be cut off on long rules (many conditions, YAML conditions), mostly on phones, because the editor height was capped. The cap is removed and the Save button now stays in view at the bottom while scrolling a long rule.

## [2.0.2] - 2026-10-02

### Changed

- README: screenshots and links (changelog, licence) use full GitHub addresses, so the images also show in the HACS integration page inside Home Assistant.
- Licence: fork copyright line added below the original author's.
- Issue templates: "Documentation" and "Troubleshooting" links point to this fork, texts in French.

## [2.0.1] - 2026-10-02

Includes the applicable changes of upstream 1.62.2 – 1.63.0.

### Added

- Device page: a CoverAutomatic device whose cover or facade is no longer configured can be deleted with Home Assistant's "Delete" button. Devices of configured covers and facades and the integration's own device stay protected (upstream 1.62.2).

### Changed

- Links point to this fork (github.com/slemeur91/CoverAutomatic): documentation and issue tracker in Home Assistant, dashboard card documentation, panel version link. The panel's update check now looks for new releases of this fork instead of the original project.
- README translated to French, with a fork notice and a section on the V2 changes.

### Fixed

- Turning a cover's automation on or off in the panel now updates its automation switch and status sensor in Home Assistant right away instead of up to a minute later; turning it back on applies the active rule immediately (upstream 1.62.4).
- Startup cleanup: when the configuration holds no cover and no facade (lost or reset storage file), existing devices and entities are no longer removed, so customised entity ids and names are kept. A warning is logged instead.
- On phones, choosing a settings section near the end of the section bar keeps it in view: the bar scrolls to the selected section (upstream 1.63.0).

## [2.0.0] - 2026-10-01

Major release consolidating all changes since 1.61.1. It includes the upstream releases 1.61.2, 1.62.0 and 1.62.1 (entries below), merged with these changes.

### Added

**French language**
- French added alongside English and German throughout the integration: configuration panel, dashboard card, services and error messages, activity log and HA logbook, entities, facade devices, weather states and built-in scenarios (Everyday → Quotidien…). Follows the Home Assistant language, with French typography (narrow no-break space before ":"). The three languages share the same set of texts.

**Rules**
- **Home Assistant conditions**: any automation condition (state, numeric state, template, zone, sun…), edited with a form or in YAML and validated live.
- **Condition groups and NOT**: e.g. (A OR B) AND (C OR D). A negated condition is never met while its input is unavailable.
- **Scenarios per rule**: each rule selects the scenarios it applies in.
- **Dawn and dusk** conditions with an offset in minutes; sunrise/sunset and dawn/dusk pairs are complementary.
- **Outdoor air compared to the room** and **Room occupied** conditions, with an occupancy sensor per cover.
- **Safety rule**: acts even when the cover is paused, in manual mode, wind protected or with automation off. Never overrides the window lock; between rules, priority decides.
- **Duplicate a rule**: the copy is placed right below the original and created active (with the same conditions it never wins over the original until edited); ▲▼ buttons to order conditions, groups and priorities.

**Covers**
- **Keep current position when the window opens**.
- **Travel time** entered or learned automatically, with a global default; removes false "manual" pauses on slow covers.
- **Resume when the position matches the rule** (only pauses caused by a manual move).
- **Lost commands resent automatically** (radio frame lost), never after a manual counter-order.

**Global settings**
- Configurable **wind protection position**.
- **Thresholds driven by an entity** (temperature setpoints, sunshine threshold), with the typed value as fallback.
- Configurable **"sun on facade" behaviour**, globally and per cover.
- **Room temperature colours**: by action needed or like a thermometer.

**Entities and dashboard**
- **Dashboard card** `custom:cover-automatic-card`: one line per cover; header with scenario, master switch, wind, counters and a "Resume all" button.
- **Sensors per cover**: active rule, target, position, comfort mode, pause end. The status sensor keeps the upstream attributes `rule_name`, `rule_id`, `target_position` (translated) and adds cover, position, pause and safety-rule details.
- **Global entities**: wind protection and number of covers paused / manual / locked.

**Log**
- **Per-cover filter**, with a button on the cover sheet.

### Changed

- **Cover sheet** reorganised into collapsible sections: General, Window, Room, Sun exposure, Automation.
- **Settings** reorganised (Sensors, Sun exposure…), with "How does it work?" blocks and options greyed when they have no effect.
- **Rule editor**: collapsible conditions, draft kept, warning before losing unsaved changes.
- **Scenarios tab**: rules listed by priority, disabled rules greyed, **Safety** badge.
- **Mobile**: cover sheet header reachable under the notch, shorter labels, focus and scroll position kept.
- Panel live updates through a dedicated WebSocket subscription instead of a bus event written to the recorder.

### Fixed

- **Window and wind**: the lock (window open) keeps priority over the wind during the whole storm; lock / wind state survives a restart; an unknown window sensor never lowers the cover; a removed sensor no longer blocks the cover forever.
- **False manual pauses removed**: slow covers, rule change during a move, window closed while the cover moves to the lock position.
- **Backups**: complete export; validated import (out-of-range values, unknown references, migrations); runtime state no longer restored from the file.
- Facade sun entry/exit times: upstream's real-sun-path scan refined to 15 s, sharing the exact test of the "sun on facade" condition (full-circle facades and negative minimum elevation handled as in the rules).
- "Before dawn / sunrise" with an invalid offset is no longer met in the evening.
- Reloading the integration no longer fails; HA deprecation warning fixed; calculation cycles can no longer interleave; an unreadable rule is disabled instead of applying everywhere.
- Three full code audits; 1325 automated tests.

## [1.62.1] - 2026-10-01

### Fixed

- Facade sun entry and exit sensors now follow the real sun path at your location. They used a fixed summer approximation before, which left some of them unknown and was off by up to 1.5 hours in spring, autumn and winter. Shading decisions were not affected, they always used the real sun position.

## [1.62.0] - 2026-10-01

### Added

- Duplicate rules from the rules list. The copy keeps all conditions, assignments and scenario links, starts disabled so it cannot move covers while you adapt it, and opens in the editor right away ([#1](https://github.com/crandler/CoverAutomatic/issues/1)).
- The cover status sensor now shows which rule is in control: attributes `rule_name`, `rule_id` and `target_position`, usable in automations, templates and dashboards ([#1](https://github.com/crandler/CoverAutomatic/issues/1)).

## [1.61.2] - 2026-10-01

### Fixed

- Reloading the integration failed with "RuntimeError: Added route will never be executed" followed by "has already been setup!" errors for the switch, sensor and select platforms, leaving the entities unavailable until a Home Assistant restart. The panel's static path is now registered once per Home Assistant runtime instead of on every entry setup ([#3](https://github.com/crandler/CoverAutomatic/issues/3)).

## [1.61.1] - 2026-08-18

### Fixed

- Removed a blocking file read from the event loop. Both `__init__.py` and `api.py` parsed `manifest.json` with `read_text()` to obtain the integration version, which Home Assistant reports as "Detected blocking call to read_text ... inside the event loop by custom integration 'cover_automatic'". The version now comes from the already-cached integration manifest via `async_get_integration()` and is handed to the API, so no file is read at runtime.

## [1.61.0] - 2026-08-18

### Added

- Hysteresis for preemptive shading. New setting "Threshold buffer" next to the solar threshold (Settings -> Solar, default 0 = off). Shading now starts above threshold + buffer and stops only below threshold - buffer, so a solar sensor drifting around the threshold no longer toggles `sun_on_facade` on every reading while a room sits in the NEUTRAL comfort band. The buffer is a separate setting because the sensor's unit is unknown -- the global threshold buffer is in degrees.

### Fixed

- Hysteresis state was keyed by `(sensor, threshold, direction)` only. One entity backing both `solar_sensor` and a `numeric_state` condition on the same threshold but with different buffers made the two overwrite each other's state, which could cancel out either deadband. The buffer is now part of the key.

## [1.60.0] - 2026-08-18

### Added

- New rule condition `numeric_state`: compares any numeric entity against a value with an `above` / `below` operator. Covers illuminance, humidity, power, energy price and anything else the existing `state_is` condition could not express, since that one compares state text literally. Includes an optional per-condition buffer (deadband, default 0) -- the global threshold buffer stays temperature-only because it is expressed in degrees and would be meaningless in lux or watts.

## [1.59.0] - 2026-08-18

### Added

- Hysteresis for the `temperature above` / `temperature below` rule conditions. New global setting "Threshold buffer" (Settings -> Comfort, default 0.5). A condition now turns true only above threshold + buffer and false only below threshold - buffer, so a sensor lingering at the threshold no longer flips the rule on every reading. Set to 0 to restore the previous plain comparison.

### Fixed

- Covers moved repeatedly when the outdoor temperature hovered at a condition threshold: each reading crossing the exact value swapped the winning rule, and a rule change bypasses `min_time_between_changes` by design, so every flip moved the cover immediately.

## [1.58.0] - 2026-08-12

### Added

- Privacy: opt-out for the panel's update check. New setting "Check for updates" (Settings -> Automation, default on). When disabled, the panel never contacts the GitHub API — no outbound request leaves Home Assistant.

## [1.57.2] - 2026-08-12

### Fixed

- Manifest: removed invalid keys `description` and `homeassistant` (the minimum Home Assistant version remains declared in `hacs.json`) and declared `logbook` as an after-dependency — all flagged by hassfest validation.
- Integration: added `CONFIG_SCHEMA = config_entry_only_config_schema` to make explicit that CoverAutomatic is set up exclusively via config entries (hassfest warning).

### CI

- Added a hassfest validation job (required for HACS default repository inclusion).

## [1.57.1] - 2026-08-12

### Fixed

- Manifest: `documentation` and `issue_tracker` URLs pointed to a non-existent repository slug (`cover_automatic` instead of `CoverAutomatic`), breaking the documentation and issue links shown in the Home Assistant UI.

## [1.57.0] - 2026-07-21

### Changed

- Panel: visual refinement of the house compass in settings. The sun now has a soft radial glow and its light cone fades as a directional gradient toward the facade; facade arcs render in two layers (wide faint underlay, crisp core, round caps); north is marked with a filled accent triangle and an accent-colored "N" as the rotation reference; cardinal letters use quieter secondary-text styling; the house gets a softer drop shadow, a subtle top sheen and finer stroke weights; the inner ring is a fine dotted circle. Drag-rotation behaviour and all interaction paths are unchanged.

## [1.56.0] - 2026-07-21

### Added

- Panel: toast notifications now show a slim countdown bar indicating how long the toast stays visible; rapid consecutive saves restart the countdown. The toast is also announced to screen readers via `role="status"`.
- Panel accessibility: Escape closes the cover slide-out and the confirm dialog; focus moves into the slide-out/dialog when opened. Cover table rows and sortable column headers are keyboard-focusable and activatable via Enter/Space (`aria-sort` on the active sort column). ARIA landmarks (banner/navigation/main) and dialog roles added.

### Changed

- Panel: the horizontal tab bar and the mobile settings pill strip use CSS scroll snapping for cleaner scroll stops on touch devices.
- Panel: the log tab shows a proper spinner while entries are loading instead of a plain text notice.

## [1.55.0] - 2026-06-28

### Added

- Rule editor: live condition preview. Each context-independent condition (sun elevation, time, sun-relative time, `state_is`, weather, day of week, workday) now shows a status dot ("applies" / "doesn't apply") plus its current actual value, polled every 10 s while a rule is expanded. Context-dependent conditions (`sun_on_facade`, `temperature_comfort`) are labelled "context-dependent" since they require a specific cover. New WS command `rule/preview_conditions` evaluates the editor's (unsaved) conditions via the engine — the single source of truth, no frontend logic duplication.

### Fixed

- Rule and scenario changes (add/update/delete/reorder, scenario activate) now trigger an immediate coordinator re-evaluation instead of waiting up to one scan interval (60 s). Mirrors the existing behaviour of settings/resume/import handlers.

## [1.54.1] - 2026-06-28

### Changed

- Panel: the `state_is` entity picker is now a searchable input backed by a `<datalist>` instead of one long `<select>`. Typing filters suggestions by friendly name or entity id; free text stays allowed for entities that are not loaded yet.

## [1.54.0] - 2026-06-28

### Added

- Panel: the entity field of the `state_is` rule condition is now a dropdown picker instead of a free-text field. Entities are grouped by domain via optgroups and sorted by friendly name; a previously stored entity stays selectable even when currently unavailable. Falls back to a text input if entity states are not yet loaded.

## [1.53.10] - 2026-06-22

### Fixed

- Cover status sensor now shows distinct icons for the `VENTING` and `WIND_PROTECTED` states instead of a generic help-circle fallback.
- Removing a cover now cleans up all of its per-cover runtime state (hysteresis info, matching/move-rule tracking, pending-settle and protective-exit sets), not just the position/status dicts -- prevents a slow state leak on repeated cover deletion.
- Panel re-subscribes to the real-time update event and restarts the live refresh on reconnect. HA caches custom panels and detaches/re-attaches them on navigation; previously both went silent after the first disconnect, leaving the covers tab without live updates.
- Vent sensor closing on a cover with automation disabled now returns it to `MANUAL` instead of `AUTO`, mirroring the status-sync path, so no `AUTO` apply cycle runs on a disabled cover before the next sync corrects it.

### Security

- WebSocket API now validates rule references in `scenario/add`, `scenario/update` (`rules_disabled`) and `rule/reorder` (`rule_ids`), rejecting unknown ids with `not_found`. Closes the reference-validation gap left open relative to v1.53.7. +5 regression tests.

### Changed

- Panel: number condition-parameter inputs are coerced through the `_num()` helper like every other numeric field (defense-in-depth; no behavior change for valid values).
- Internal cleanups (no behavior change): removed a dead i18n ternary, a dead variable and three duplicate CSS rules in the panel, dropped an unused event-callback parameter, and simplified a nested ternary in the rule model.

## [1.53.9] - 2026-06-22

### Security

- Config import path validation now confines paths to the real HA config directory (`hass.config.config_dir`) only, instead of a hardcoded `/config` + `/homeassistant` list that silently tolerated non-existent bases (reduces attack surface).
- Panel: storage-derived numeric form fields are coerced through a `_num()` helper before HTML-attribute interpolation (defense-in-depth against hand-edited `.storage` files; the WebSocket schema already enforces numerics on write).

### Changed

- `read_text()` calls now pass `encoding="utf-8"` explicitly (PEP 597), avoiding locale-dependent decoding.
- Data model dataclasses use `slots=True` for a smaller memory footprint and faster attribute access.

### Documentation

- README: added a Privacy section documenting the anonymous GitHub update check and the personal-reference potential of exported entity IDs.

## [1.53.8] - 2026-06-22

### Changed

- Panel internals modernized (no behavior change): optional chaining (`this._hass?.states`), nullish coalescing (`?? default` in place of `x != null ? x : default`), object spread, `for...of`, and `?.value` element access in form readers. Empty-string-to-default semantics on form fields were deliberately preserved (kept `|| default`, not switched to `??`).

## [1.53.7] - 2026-06-22

### Security

- WebSocket API now validates entity references against existing config: `cover/update` (`facade_id`), `facade/add` + `facade/update` (`cover_ids`), and `rule/add` + `rule/update` (`facade_ids`, `cover_ids`) reject unknown IDs with a `not_found` error instead of silently storing ghost references. Prevents rules/covers/facades from pointing at deleted or never-existing entities. +8 regression tests.

## [1.53.6] - 2026-06-18

### Fixed

- Disabling a cover's automation via the panel toggle now persists the `MANUAL` status, so the status table no longer keeps showing "Auto" after `auto_enabled` is turned off. The panel toggle now routes through the same coordinator status transitions as the HA switch entity (`set_cover_manual` / `resume_cover`), which also fixes covers staying `MANUAL` after re-enabling automation from the panel. `_sync_cover_statuses` additionally persists `MANUAL` so the status survives a restart (which resets all statuses to `AUTO`). +5 regression tests.

## [1.53.5] - 2026-06-09

### Fixed

- A pending protective-exit hysteresis bypass (`_post_protective_exit`) is now cancelled when the cover leaves AUTO/VENTING (e.g. a manual override pauses it) before the next apply cycle consumed it. Previously the stale flag survived the status change and skipped `min_time_between_changes` once on an unrelated move much later. +1 regression test.
- Panel: the window-level `pointermove`/`pointerup`/`pointercancel` listeners attached during compass house-drag are now also removed in `disconnectedCallback`. Previously they leaked if the panel was removed from the DOM mid-drag.

## [1.53.4] - 2026-06-09

### Security

- The `export_config` service can no longer overwrite arbitrary files in the HA config directory (e.g. `configuration.yaml`). Export targets are now confined to `<config>/cover_automatic/` and must use a `.yaml`/`.yml` extension; relative paths resolve inside that folder, which is created on demand. The default export path moved from `/config/cover_automatic_backup.yaml` to `/config/cover_automatic/cover_automatic_backup.yaml`. Import is unchanged (read-only). +8 tests.

## [1.53.3] - 2026-06-09

### Fixed

- `hacs.json` now declares the same minimum Home Assistant version as `manifest.json` (`2026.3.0`, previously `2025.1.0`). HACS checks `hacs.json`, so installations on older HA versions were possible even though the integration cannot start there (Python 3.14 / `StaticPathConfig` required).

## [1.53.2] - 2026-06-08

### Fixed

- Covers are no longer falsely paused while physically travelling. For a long move whose travel time exceeds `SETTLE_TIME` (30 s), the apply-cycle override check (`async_apply_positions`) read the still-stale pre-move position reported by HmIP-style actuators (which only update `current_position` once travel finishes), compared it against the target and treated the difference as a manual override — pausing the cover for the full `pause_duration` (e.g. 120 min) and blocking later rules (a night rule due at 19:00 would not run until the pause expired). The state-change handler already guarded against `opening`/`closing`; the apply cycle now does too, leaving `_pending_settle` intact so the post-settle sync runs after travel. +1 regression test.

## [1.53.1] - 2026-06-07

### Fixed

- Brief indoor temperature sensor outages (e.g. a Zigbee bridge restart making all MQTT sensors unavailable for ~2 minutes) no longer drop the `sun_on_facade` rule. Previously `_get_comfort_mode()` returned None on unavailable, `sun_on_facade` evaluated False, a lower-priority day rule won and the covers moved up — only to shade again 2 minutes later once the sensor recovered (the rule-change bypass skips `min_time_between_changes`, so both movements executed immediately). The engine now holds the last known comfort mode for a 900 s grace period (`COMFORT_SENSOR_GRACE_PERIOD`); beyond that, or without any prior reading, behavior is unchanged. Also applies to the `temperature_comfort` condition. +4 regression tests.

## [1.53.0] - 2026-05-18

### Added

- New rule conditions `time_before_sunrise` and `time_before_sunset` (engine + panel). Mirror semantics of the existing `time_after_*` conditions but evaluate "current time is before (event + offset)". Use case: bound an open-during-day rule with `time_before_sunset offset=-60` to keep it inactive in the last 60 minutes before sunset, so the shutter is not lifted briefly between the shade rule deactivating and the night rule kicking in. Defaults: `time_before_sunrise offset=0`, `time_before_sunset offset=-60`. 7 new engine tests.

## [1.52.1] - 2026-05-17

### Fixed

- Removed `number.*_pause_duration` entities are now cleaned up from the HA entity registry on startup. After upgrading to 1.52.0 the entity stayed visible as an unavailable / greyed-out field on every cover device because HA keeps orphaned entries until something explicitly removes them. `_cleanup_removed_entities()` runs in `async_setup_entry` and prunes any `cover_automatic` number entity whose unique_id ends with `_pause_duration`.

## [1.52.0] - 2026-05-17

### Removed

- **Breaking:** per-cover `number.*_pause_duration` entity has been removed. Pause duration is now configured exclusively via the sidebar panel (per-cover field with global fallback). Any HA automation or script referencing the entity must switch to the panel or the global `storage.pause_duration` setting. The underlying `CoverConfig.pause_duration` field, panel UI, and engine logic are unchanged — only the HA entity surface is gone.

## [1.51.3] - 2026-04-27

### Fixed

- `ws_settings_update` is now atomic: an invalid `active_scenario` rejects the entire update instead of leaving partial mutations in memory while disk still has the old values. Previous behaviour wrote each accepted field straight into in-memory state during the loop, then validated `active_scenario` at the end and returned an error -- the rejected field stayed unchanged but every prior field was already mutated and would leak to disk on the next debounced save. Validation now runs up front before any mutation. +1 regression test.

## [1.51.2] - 2026-04-27

### Fixed

- Activity log entries no longer get lost on Home Assistant restart. `ActivityLogStorage` was missing the `async_save()` method that `coordinator.async_shutdown()` was calling, so the shutdown flush silently raised `AttributeError` (swallowed by the surrounding `try/except`). Combined with `flush_pending_save()` cancelling the debounced write, any logbook entries accumulated since the last debounce window vanished. Bug existed since v1.40.0 when the activity log feature was introduced. +2 regression tests.

## [1.51.1] - 2026-04-27

- Security: solar widget now escapes the `unit_of_measurement` HA state attribute and `_esc()` covers single-quotes too (defense-in-depth against future refactors).
- Security: WS `import` rejects payloads with more than 1000 cover/rule/scenario/facade entries before the synchronous deepcopy can block the event loop.
- Hardening: CI workflow declares `permissions: contents: read` so `GITHUB_TOKEN` no longer inherits write defaults.
- Modernization: subscribeEvents promise now has a `.catch()` (no more unhandled rejections on WS reconnect), `CoverAutomaticRuntimeData` uses `slots=True`, `asyncio.Task` carries its generic parameter, and the render path uses template literals consistently.
- Cleanup: compass-house cursor/touch-action moved from inline style to the `#compass-house` selector, two unused CSS classes (`.info-widget-label`, `.mb-8`) removed.

## [1.51.0] - 2026-04-27

- Security: WebSocket API now requires admin privileges for every write, log-clear, export, import and resume command. The sidebar panel was already admin-only via `require_admin=True`, but the underlying WS endpoints accepted any authenticated HA user (including Long-Lived Tokens or non-admin household members). A non-admin user could call `cover_automatic/cover/update`, `settings/update`, `import` etc. directly and bypass the UI gate. The fix wraps `_make_handler` with `websocket_api.require_admin` for every command except the two read-only ones (`config`, `log`). Identified by an OWASP-style audit on 2026-04-27, no known exploitation in the wild but the gap was real for multi-user installations.

## [1.50.0] - 2026-04-26

- UX: settings/house compass is now drag-rotatable. Click and drag the central house square to set the rotation directly; hold Shift to snap to 45° increments. The numeric input and the existing live-preview path stay in sync.
- UX: quick-rotate buttons next to the rotation input (`−45° / −5° / Reset / +5° / +45°`) for keyboard-free fine and coarse adjustments.
- UX: facade arc palette switched from saturated rainbow to a harmonized muted hue family that no longer competes with the orange action accent. House square gets a proper SVG drop-shadow and a subtle inner stroke for depth, instead of the flat outline. View-mode stays calm — no animations, no glow — keeping the settings tab a configuration tool, not an ambient cockpit.

## [1.49.0] - 2026-04-26

- Fix: closing a window after ventilation now applies the matching rule's target position immediately, instead of waiting for `min_time_between_changes` to elapse. The bug was twofold: (a) the vent-sensor-close branch in `_handle_contact_sensor_change` only pushed an updated-data event, not an actual refresh, so the next apply cycle waited for the polling interval; and (b) the time hysteresis treated the prior vent move as a normal apply move, blocking the rule re-apply for up to `min_time_between_changes` (a 30-min config could leave covers at 15% for almost half an hour after the window closed). VENTING -> AUTO and LOCKED -> AUTO transitions now schedule an immediate refresh and grant a one-shot bypass for the time hysteresis on the next apply cycle, analogous to the existing rule-change bypass. New `_post_protective_exit` set tracks the one-shot grant. +5 tests.

## [1.48.0] - 2026-04-26

- UX: status badges (Auto / Paused / Manual / Locked / Venting / Wind protected) now use the panel's semantic color tokens instead of hardcoded hex values, so they follow custom Home Assistant themes consistently. Auto picks up the green "active" tone, Paused the warning orange, Locked / Wind the danger red, Manual / Venting the neutral info blue.
- UX: the active-scenario card now uses the same green accent as the active-rule highlight, making "what is running right now?" readable at a glance. Orange remains reserved for interactive controls (buttons, tabs, toggles) so action and status no longer share a color.
- UX: the Rule cell on the covers table is now a clickable link. Clicking the rule name jumps to the Rules tab and pulses the matching rule for two seconds, so you can inspect why a cover is at its current position without searching.
- UX: the Settings sub-navigation pill strip on mobile now fades out at both edges, signalling that more sections are reachable by horizontal scrolling.

## [1.47.0] - 2026-04-26

- UX: scenario icon picker. The free-text `mdi:...` field is replaced by a curated grid of 32 common scenario icons (home, sun, snowflake, plane, TV, sofa, coffee, gamepad, etc.) with a click-to-select interface. A collapsible "Custom MDI icon" section preserves the freeform input for any other Material Design Icon.
- UX: the "Preemptive shading" settings card header sun icon now uses the neutral Lucide outline (matches the other section headers) instead of the filled yellow accent sun, which was reserved for live state indicators.

## [1.46.0] - 2026-04-24

- Fix: the `min_time_between_changes` hysteresis no longer blocks position updates when the matching rule has changed since the last move. A rule transition (e.g. "Day" -> "Night") is a semantic state change, not rate-limitable noise, so the new target is applied immediately. The position-change hysteresis (`min_position_change`) remains active as a noise filter. Prevents delayed shutter closing when a high-priority night rule kicks in shortly after a daytime rule last moved the covers.

## [1.45.2] - 2026-04-23

- UX: settings sidebar sun icon for "Preemptive shading" now inherits the button text color like the other nav icons, instead of rendering in the accent sun yellow. The yellow sun remains in the header info bar, live indicators and the section card header where it carries semantic meaning.

## [1.45.1] - 2026-04-23

- UX: the position bar now uses a two-stop fill when current and target differ. The solid portion represents the position that is guaranteed reached (min of current/target), the striped portion represents the range in motion (min to max). Replaces the previous thin vertical target marker for a more honest and direction-agnostic visualization.

## [1.45.0] - 2026-04-23

- UX: Settings tab is redesigned with a vertical sidebar navigation. The seven sections (House, Sensors, Comfort, Wind, Preemptive shading, Automation, Backup) can now be selected individually without scrolling through the whole page. The active section stays sticky on the left on desktop.
- UX: on mobile (< 768px) the sidebar collapses into a horizontal scrollable pill strip above the section content.
- UX: the save button now appears at the bottom of the active section only (except Backup, which has its own export/import actions).

## [1.44.0] - 2026-04-23

- UX: the "current" and "target" position columns in the cover table are merged into a single "Position" column. When current and target differ, the bar shows the current fill, a primary-colored marker at the target position, and a compact "30% → 60%" label. When they match, a normal single bar is shown.
- UX: hardcoded accent colors (sun, warning, info, danger, success) are now CSS custom properties (`--ca-sun`, `--ca-warning`, `--ca-info`, `--ca-danger`, `--ca-success-strong`). Custom HA themes can override them.
- Chore: reduced inline `style=` attributes from 41 down to 4 (remaining ones are legitimately dynamic). Replaced with a set of utility and semantic CSS classes (`.nowrap`, `.mt-16`, `.facade-meta-row`, `.rule-conditions-label`, `.sc-actions`, etc.).

## [1.43.1] - 2026-04-23

- UX: hint texts under settings and cover fields are now collapsed behind a small info icon. Click the icon to reveal the hint. The page is much easier to scan once configured.
- UX: "last change" time is now formatted naturally ("vor 1 Std. 53 Min." / "1 h 53 min ago") instead of the previous "1:53 Std." notation.
- UX: on mobile, the first column of the cover table stays visible while scrolling horizontally, so you always see which cover a row belongs to.

## [1.43.0] - 2026-04-23

- UX: redesigned the panel header info bar as a widget strip. Sun position, outdoor temperature, weather state and solar intensity each get their own pill-shaped widget with icon and tooltip, replacing the previous pipe-separated text line. Solar widget turns orange when preemptive shading is active.
- UX: individual widgets wrap cleanly on narrow viewports without breaking the layout.

## [1.42.1] - 2026-04-23

- UX: rule cards now show the target position as a small inline progress bar instead of a percent text, matching the cover table.
- UX: slide-out section headers in the cover editor now have a distinctive icon, accent color and a divider between sections for clearer hierarchy.
- UX: replaced the Material-style hamburger icon in the panel header with the matching Lucide icon for consistency with other icons.

## [1.42.0] - 2026-04-22

- UX: panel header now wraps correctly on mobile; the master switch and scenario badge are no longer pushed off-screen by the info bar.
- UX: weather state in the header is now localized (e.g. "Klare Nacht" instead of "clear-night") and paired with a Lucide weather icon.
- UX: clickable cover rows now show a chevron affordance and a stronger hover highlight so users discover the slide-out editor.
- UX: table sort arrows now only show direction on the active column; inactive columns display a neutral indicator.
- UX: active scenario card now stands out with a tinted background and colored primary glow instead of a subtle border.
- Chore: replaced several inline `style=` attributes in the panel header and info bar with reusable CSS classes.

## [1.41.2] - 2026-04-22

- UX: merged version number and update badge in the panel header into a single element to avoid duplication. When an update is available, the badge now shows both versions ("v1.41.1 -> v1.41.2") and links to the release notes of the new version.

## [1.41.1] - 2026-04-22

- UX: version number in the panel header is now a link to the release notes of the installed version on GitHub.

## [1.41.0] - 2026-04-22

- Feature: per-cover opt-out for preemptive (solar-triggered) shading. New "Preemptive shading enabled" toggle in the Sensors section of each cover. When disabled, the global solar sensor no longer triggers shading inside the comfort zone for that cover -- useful for rooms that should reach comfort temperature quickly (e.g. bathroom). Default is enabled (backward compatible).

## [1.40.0] - 2026-04-19

- Feature: write cover movements, lock/unlock, pause/resume and wind protection events to Home Assistant's built-in logbook. New setting `Write logbook entries` (default on) in the System card of the panel.

## [1.39.11] - 2026-04-19

- Fix: rule condition add/delete no longer mutates the panel config before the websocket call; on WS failure the local state stays in sync with the backend instead of silently diverging (#140)

## [1.39.10] - 2026-04-19

- Fix: pause duration number entity now resets to the global fallback when set to 0 instead of persisting 0 and breaking the per-cover fallback chain (#141)

## [1.39.9] - 2026-04-19

- Fix: wind protection deactivation now re-derives LOCKED/VENTING from sensors inline, preventing brief AUTO state and wrong position until next scan tick when a window is open (#134)
- Docs: CLAUDE.md WebSocket command count corrected to 20 (#129)
- CI: drop Python 3.13 matrix -- HA 2026.3 requires 3.14 (#130)

## [1.39.8] - 2026-04-17

- Fix: panel number inputs with comma or invalid content now safely resolve to null instead of NaN being sent to backend
- Fix: target_tilt_position from panel sends null instead of NaN when input is invalid
- Fix: facade sun time calculation errors are now logged at warning level with traceback instead of silently on debug
- Fix: cover/add API now rejects non-cover entity IDs (e.g. light.foo) at schema validation time

## [1.39.7] - 2026-04-17

- Fix: backup-import button was dead -- typo `this._shadowRoot` (should be `shadowRoot`), file picker never opened
- Fix: silent error after successful backup import -- call to nonexistent `_showSaved()` (now `_showToast()`)
- Fix: deleting the active scenario left `active_scenario` pointing at a dead ID; storage now falls back to first remaining scenario
- Fix: log entries from last 2 seconds were lost on HA shutdown -- log storage was cancelled without `async_save()`

## [1.39.6] - 2026-04-17

- Fix: falsy-0 patterns discarded legitimate zero values in panel sorting -- rules with priority=0, facades pointing north (azimuth=0), and house-rotation input "0" were treated as missing
- Chore: remove 10 unused i18n keys from panel translations (en/de)
- Chore: remove unused constant DEFAULT_COMMAND_STAGGER

## [1.39.5] - 2026-04-14

- Chore: README overhaul -- fix outdated version, HA requirement, setup instructions, status list, condense changelog

## [1.39.4] - 2026-04-11

- Chore: raise minimum Home Assistant version to 2026.3.0 (brand proxy API, StaticPathConfig, Python 3.14)

## [1.39.3] - 2026-04-11

- Chore: README logo uses absolute raw.githubusercontent.com URL and sharper @2x asset

## [1.39.2] - 2026-04-11

- Chore: new brand logo, regenerated all HA brand assets (icon, logo, dark variants in 1x/2x)

## [1.39.1] - 2026-04-09

- Fix: state-change handler now respects startup grace period (prevents false PAUSED from device reconnection after HA restart)
- Fix: positions re-synced from HA state at end of grace period (ensures correct tracking after sensor stabilization)
- Fix: tilt position synced alongside position in all sync paths (post-settle, hysteresis skip, no-move) to prevent false tilt mismatch overrides

## [1.39.0] - 2026-04-09

- Fix: manual override during VENTING not detected within settle time (cover was pushed back instead of pausing)
- Feat: vent/lock-to-vent moves now use _pending_settle mechanism for proper settle handling
- Feat: post-settle sync uses min_position_change threshold to distinguish actuator settling from manual overrides
- Feat: apply cycle skips covers during settle time to prevent overriding manual positions

## [1.38.3] - 2026-04-09

- Fix: resume_cover restores VENTING (not AUTO) when vent sensor is still open
- Fix: lock-to-vent transition syncs _last_positions when no move needed (prevents false override after manual move during LOCKED)

## [1.38.2] - 2026-04-09

- Fix: sync _last_positions when entering VENTING without move (prevents false override loop after PAUSED -> VENTING transition)

## [1.38.1] - 2026-04-09

- Fix: vent sensor closing while paused (from venting override) now immediately restores AUTO instead of leaving stale pause

## [1.38.0] - 2026-04-09

- Fix: manual overrides during VENTING status are now detected and respected (cover pauses instead of being reset)
- Fix: pause timer runs to completion while vent sensor is open, then resumes VENTING

## [1.37.0] - 2026-04-09

- Feat: solar sensor value displayed in header info bar with threshold indicator (orange highlight + arrow when exceeded)

## [1.36.0] - 2026-04-08

- Feat: preemptive shading -- configurable solar intensity sensor + threshold for early shading within comfort zone
- Feat: sun_on_facade shades in NEUTRAL comfort mode when solar intensity exceeds threshold (HEATING still blocks)
- Feat: weather entity state displayed in header info bar alongside outdoor temperature

## [1.35.0] - 2026-04-07

- Feat: startup grace period (120s) prevents wrong cover movements from incomplete sensor data after HA restart
- Feat: initialize cover positions from HA state on startup for correct override detection
- Fix: false manual override detection after own position commands (pending settle sync)
- Fix: pause expiry now syncs expected position to prevent immediate re-pause

### 1.34.0 - 1.34.4 (2026-04-05 - 2026-04-06)

- Lucide SVG icons for settings section headers
- Fix: stale comfort mode display, settings update triggers immediate re-evaluation
- Fix: time hysteresis badge shown when position already matches target
- Fix: settings section header alignment, sensors 2-column grid layout

### 1.33.0 - 1.33.5 (2026-04-05)

- Manual override detection in apply cycle (catches overrides missed during settle time)
- Position bar visual improvements (colors, display fix, inline badges)
- Resume button replaced with compact X icon
- Fix: cover falsely paused after HA restart, hysteresis badge persistence

### 1.32.0 - 1.32.10 (2026-04-05)

- Clickable cover table rows with slide-out panel
- Position columns with visual progress bars and percentage labels
- Delete button moved to slide-out panel (prevents accidental deletes)

### 1.31.0 - 1.31.3 (2026-04-05)

- Global info bar with sun position and outdoor temperature in header
- SVG icon system (`_sunIconSvg()` helper)
- Facade card grid limited to 2 columns

### 1.30.0 - 1.30.3 (2026-04-05)

- Real-time status updates via event push (coordinator fires `cover_automatic_updated`)
- Comfort icons, sun-on-facade icon styling, venting badge style
- Fix: language change detection, resume button persistence

### 1.29.0 - 1.29.2 (2026-04-03 - 2026-04-04)

- Command stagger delay for radio-based systems (Z-Wave, Zigbee)
- Fix: comfort mode first-evaluation hysteresis, nullable per-cover fields, falsy-0 bugs
- XSS hardening in panel, memory leak fix in disconnectedCallback

### 1.28.0 - 1.28.3 (2026-04-03)

- Sortable cover table columns, facades sorted by azimuth
- Fix: confirm dialog transparency

### 1.26.0 - 1.27.9 (2026-04-02 - 2026-04-03)

- Settings tab redesign: 6 cards (House, Sensors, Comfort, Wind, Automation, Backup)
- Live compass SVG with sun position, light cone, and facade arcs
- Hamburger menu for mobile sidebar navigation
- Cache busting via version query parameter
- Clear log button with confirmation dialog
- Remove all inline CSS, replace with CSS classes

### 1.22.0 - 1.25.2 (2026-04-02)

- Export/import configuration via panel settings (JSON)
- Workday condition type with global sensor
- Global defaults for lock/vent tilt positions
- Temperature column colored by comfort mode
- Indoor temperature in covers table with live updates

### 1.15.0 - 1.21.1 (2026-04-01)

- Covers table: position columns (Ist/Soll), hysteresis indicator, resume button, rule name, comfort icons
- Activity log tab with 3-day retention and type filter
- Rule priority by drag order, weather multi-select
- Global master switch, wind protection (WIND_PROTECTED status)
- Global defaults for lock/vent position, min position/time change
- Per-cover comfort temperature ranges
- Scenario icons via ha-icon

### 1.7.0 - 1.14.0 (2026-03-31 - 2026-04-01)

- VENTING status: vent sensor sets minimum position, automation continues
- Comfort shading with hysteresis (COOLING/NEUTRAL/HEATING modes)
- Day-of-week condition type
- Configurable comfort temperature hysteresis
- Detailed logging for all state changes

### 1.4.0 - 1.6.2 (2026-03-31)

- Panel refactored to event delegation with partial rendering
- Global default pause duration with per-cover fallback
- Auto comfort shading based on indoor temperature
- Compass bearings for facade azimuths with house rotation

### 1.1.0 - 1.3.4 (2026-03-30)

- Custom config panel as sidebar entry (replacing Options Flow)
- WebSocket API backend, drag & drop rule ordering
- Cover/facade management via panel
- House rotation setting, per-cover indoor temp sensor
- Bidirectional facade-cover sync

### 1.0.13 - 1.0.41 (2026-01-03 - 2026-03-30)

First stable release through pre-panel development. Core features: facade-based sun tracking, rule engine with 11 condition types, priority-based matching, scenario support, lock/vent sensors, comfort temperature system, tilt/slat control, inverted cover support. Extensive hardening: 182+ unit tests, storage robustness, race condition fixes, HA API compatibility updates, brand images, CI pipeline (Python 3.13/3.14, HACS validation, Ruff linting).

---

