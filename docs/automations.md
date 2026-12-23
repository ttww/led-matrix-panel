# Automations

Open **Automations** in the [web editor](../README.md#web-editor).
The receiver evaluates rules locally, even with no browser connected.
A new receiver starts with an empty list.

## Create and test a rule

1. Choose **+ Add rule** and give it a unique name.
2. Choose **While active** for a time window or state, or **Event** for a
   scheduled instant or a transition. Events need a duration in seconds.
3. Pick **Calendar**, **Sun**, **State**, **MQTT** or **Home Assistant**, then configure the action.
   Calendar shortcuts use the receiver clock. **Heute** fills today's
   date, **Jetzt** fills the current time and **Jetzt + 1 Min** adds 60 seconds. Use
   **+ Action** to change several properties together.
4. Open **Check triggers · preview only**. Enter a receiver time and a
   test value for each input you want to override. For a door sensor,
   try **Use on** and **Use off**. Blank fields use live values and the
   receiver clock. The pinned preview switches from **Live panel** to
   **Simulation** and updates automatically when you change test values.
   **Check triggers** refreshes the snapshot and lists matching rules, the
   selected set and overlay text. **Back to live** clears test inputs and
   returns to the live feed. Simulation leaves the physical panel unchanged. This check ignores
   manual selection and existing event timers.
5. Choose **Save rules** to apply the entire list immediately. The receiver
   stores it in `automations.json` in the receiver directory. Layout saves
   and uploads leave this file alone.

The preview shows the effective display. The layer editor still edits the
underlying set. The dialog lists active rules, remaining event times and
the rule responsible for each override. Uncheck **Enabled** and save rules
to stop an automation. Remove or retarget references before renaming a set.
A configuration error at startup leaves the receiver running with rules
inactive. The editor reports the error.

## Organize rules

**Duplicate** creates a disabled copy with a unique name. Review the
actions before enabling it. Enter or select a **Group** and press
**Apply group** to move the rule into a collapsible section. Clear the
field to remove the assignment. **Group rules** switches between grouped
and flat views.

Sort by name, descending priority or manual order. Use **↑ Up** and
**↓ Down** within the current group in manual mode. The receiver saves
`group` and `order` as display metadata with **Save rules**. The browser
remembers the sort and grouping preferences. Moving cards preserves
execution priority, original list order for ties and running event timers.

## Rule format

Use **+ Condition** to add time and state checks. Select **All (AND)** or
**Any (OR)**. Event rules check those conditions at trigger time. While
rules re-evaluate them continuously. Use **JSON** for nested groups,
negation or to paste a complete rule list.
Replace example set names and layer IDs with those in your layout.

```json
[
  {
    "name": "Christmas",
    "priority": 40,
    "while": {"calendar": {"from": "12-01", "to": "12-26"}},
    "actions": [{"select_set": "Weihnachten"}]
  },
  {
    "name": "New Year",
    "priority": 90,
    "when": {"calendar": {"from": "01-01", "at": "00:00:00"}},
    "duration": 120,
    "actions": [{"select_set": "Art"}]
  },
  {
    "name": "Dim on dark weekday evenings",
    "while": {"all": [
      {"calendar": {"weekdays": ["mon", "tue", "wed", "thu", "fri"],
                    "start": "20:00", "end": "06:00"}},
      {"state": "lux", "op": "lt", "value": 20}
    ]},
    "actions": [{"brightness": 5}]
  }
]
```

- **Dates** are inclusive. `YYYY-MM-DD` applies once, `MM-DD` repeats
  annually. A single `from` matches one day. Annual ranges may cross New
  Year. Omit dates to run every matching weekday. Weekdays use `mon`
  through `sun`.
- **Hours** use receiver local time in `HH:MM` or `HH:MM:SS`. A window
  includes `start` and excludes `end`. After midnight an overnight window
  still belongs to the starting day. Omit both times for the whole day.
- **Events** use `at` for a calendar instant. On startup, the receiver
  resumes the unexpired part of a scheduled event using the current
  conditions. Missing local times during the spring clock change are
  skipped. A repeated local time fires once. Event timers use elapsed time.
  A new matching transition restarts the duration (1–86400 seconds).
- **Conditions** support `all`, `any` and `not`. Optional `if` must hold
  when an event fires, or continuously for a `while` rule.
- **State** keys include `lux`, `brightness` (applied percentage) and `power`
  (boolean) for the receiver's display. Matrix rules use the matrix sensor.
  Room rules use their client's own measurements even when it is mirroring.
  Missing readings are unavailable. Use `lux` to control brightness to avoid
  a rule reacting to its own brightness changes.
  Use `eq` (default), `ne`, or numeric `lt`, `le`, `gt`, `ge`. Values
  retain their JSON types. Missing, stale or incompatible readings are
  unknown, including under negation. A state event requires a known
  false-to-true comparison. The first reading establishes a baseline.
- **Priority** ranges from 0 to 100 and defaults to 50. Higher priority
  wins per property. Later entries win ties. Up to 128 rules with 16
  actions each are supported. Rules are enabled by default.

## Actions and manual selection

| Example | Effect |
| --- | --- |
| `{"select_set":"Art"}` | Select a named set while the rule is active. |
| `{"brightness":5}` | Apply an absolute manual percentage to the receiver output. Independent mirrors keep their own brightness. |
| `{"set":"Default","layer":"clock","settings":{"format":"%H:%M"}}` | Patch scalar settings when this set is displayed. Asset paths, lists, font selection and Gallery image/playback selection are excluded. |
| `{"set":"Default","layer":"weather","visible":false}` | Hide one layer. |
| `{"set":"Default","layer":"ticker","content":"Welcome"}` | Replace custom ticker text. |
| `{"set":"Default","layer":"ticker","content_source":"mqtt.home/solar::watts"}` | Bind live text to a ticker. Missing values restore the underlying text. |
| `{"overlay":"Snow"}` | Draw the visible layers of an existing set above the scene. Use transparent backgrounds to reveal underlying layers. |

The receiver chooses the set first, applies its layer changes, then stacks
overlays in priority order. Repeated references to one overlay draw it once.
No override changes the stored layer values. When an effect ends, current
rules and saved settings determine what becomes visible.

Manual selection via the editor, touch, IR remote or ESP32 buttons wins
over automatic set selection for five minutes. Each selection restarts
the countdown. Once it expires, the last manual choice remains the session
default whenever no active rule selects a set. Independent effects such as brightness and overlays keep
running. The regular layout **Save** makes the displayed set the default
and ends the countdown. Active rules still apply. Power remains independent.

## MQTT and Home Assistant

Open **Connections** on the receiver that runs the display. Enable either
adapter independently and click **Save connections**. Both default to read-only.
For [room controls](operation.md#configure-a-room), enter exact publish topics or
switchable `light`, `switch` and `input_boolean` entity IDs in the allowlists.
A blank list disables outgoing commands for that adapter.
Connection state, message count and latest monitored values appear in
the dialog. A summary also appears below the preview.

Use a trusted private network. The editor uses HTTP without authentication.
Anyone with access can change connections and select sources. Use dedicated
credentials limited to the required readings and commands. The receiver stores them in
a local owner-only `connections.json` in its receiver directory. GET requests
omit secrets. Leave a password or token blank to keep it. Re-enter it when
changing the endpoint or use the clear option to remove it.

- **MQTT** takes a hostname, port (default 1883), optional TLS, username
  and password. With TLS select the broker's TLS port, commonly 8883.
  The client subscribes at QoS 0. Enter extra topics one per line without
  the `mqtt.` prefix. A wildcard filter holds the latest matching value.
- **Home Assistant** takes a base URL such as `http://homeassistant.local:8123`
  and a long-lived access token. The receiver reads initial states and
  listens for state changes over WebSocket. Use HTTPS for encrypted
  transport. Enter extra entity IDs one per line without the `ha.` prefix.

Enabled rules automatically monitor their sources. The extra lists are
useful for observing readings before creating a rule. The counter tracks
received MQTT deliveries (including retained values) or monitored HA changes
(excluding the initial snapshot). It resets when the receiver restarts or
the monitored sources or connection configuration change. A disconnect
invalidates readings. The receiver retries automatically. A fresh snapshot
can activate a condition without firing a transition.

| Source key in a rule | Meaning |
| --- | --- |
| `mqtt.home/projector/power` | Topic `home/projector/power`, for example `ON` |
| `mqtt.home/solar::power.watts` | Nested scalar in a JSON payload |
| `mqtt.floor/+/temperature` | Most recent temperature from a matching topic |
| `ha.light.hall` | Entity state, for example `on` |
| `ha.light.hall::brightness` | Brightness attribute of the light |

MQTT accepts UTF-8 text and JSON up to 64 KiB. Numeric HA states become
numbers. Missing attributes and HA states `unknown` or `unavailable` yield
no reading. Compare text with the original capitalization.

For a two-way switch choose **Event → Home Assistant → Changed** and
enter the entity ID. For MQTT select **Event → MQTT → Changed**.
For example, `"when": {"state": "ha.light.hall", "op": "changed"}` fires
both on and off. Only the selected state, attribute or JSON field counts.
Initial, repeated, unavailable, expired and reconnect readings do not fire.
The first valid reading after a gap establishes a new baseline. A new
change during the event restarts its timer. No comparison value is needed.

For a doorbell choose **Event**, **State** and an MQTT source, then enable
**On each matching MQTT message**. This restarts the timer even for repeated
identical messages. Retained snapshots do not ring the doorbell.

```json
{
  "name": "Doorbell",
  "when": {"state": "mqtt.home/doorbell", "value": "pressed", "message": true},
  "duration": 15,
  "actions": [{"overlay": "Doorbell"}]
}
```

For continuous display choose **While active** with `power` equal to
`true`, then **Layer**, a visible ticker and **Live ticker text**. Enter
a source key. Live values are displayed as one line of up to 256 characters.
The simulator accepts example states without connecting to a broker.

## Browse MQTT topics

Choose **Automations → Add rule → Source → MQTT → Browse MQTT**.
The browser uses the saved broker connection. Expand a path or search
for a topic or JSON field and select a value. The **Topic** field accepts
the raw topic, without the `mqtt.` prefix. In a generic **Source key**
field use the full key with `mqtt.`. **Connections → Browse MQTT topics**
adds the selection to the extra topics list when you save the connection.

A separate clean MQTT client subscribes to `#` while the browser is open.
It never forwards samples to rules or the regular message counter.
The tree shows retained deliveries and new messages observed since opening.
Non-retained topics appear only on their next publication. Broker permissions
apply. Closing the final browser disconnects this client and drops the tree.
Abandoned sessions expire after about 12 seconds without polling. Readings
are held only in memory. All editor users on the trusted LAN can open this
browser, so grant the receiver access only to topics they may inspect.

The tree keeps up to 4096 topics and 32 scalar fields per JSON object.
The browser previews strings up to 256 characters. Topic names containing
`::` conflict with the field separator and cannot be selected.

## Display a live reading over any set

Choose **While active** and select a numeric MQTT topic. **Has value**
keeps the rule active across value changes, including zero. For a threshold
choose **Greater than** or another comparison instead. Choose **Live overlay**
as the action. The editor copies the trigger source into the action initially.
You can also browse for an independent source. Set a prefix, suffix, precision and position. Short text stays centered. Long text scrolls.
One reading per rectangle wins by rule priority. A missing value hides the reading.
A disconnect clears it. Configure a timeout to hide stale readings from
a silent publisher.

```json
{
  "name": "CPU servi64",
  "while": {"state": "mqtt.psmqtt/servi64/sensors_temperatures/cpu_thermal", "op": "available"},
  "actions": [{
    "overlay_source": "mqtt.psmqtt/servi64/sensors_temperatures/cpu_thermal",
    "prefix": "CPU ", "suffix": " °C", "decimals": 1, "position": "bottom"
  }]
}
```

## Sun rules

Choose **Sun** and check the latitude and longitude for your location.
**Event** supports sunrise and sunset. **While active** supports daylight
and night. A signed offset of up to 720 minutes shifts the event or both
boundaries of a window. LEDi calculates approximate crossings of the
−0.833° solar elevation locally. No crossing means no event that day.

`{"when":{"sun":{"phase":"sunset","location":"52.52, 13.41","offset":-15}},"duration":60,"name":"Dusk","actions":[{"overlay_text":"Dusk"}]}`

## Design overlays

For a door alert, use a Home Assistant trigger and **Text overlay** with
`Tür ist offen`. **Live overlay → Show → Fixed text** keeps the design and
removes the data binding. The trigger still determines when the text appears.

Choose **Live overlay → Show → Template** to combine readings. For example,
`CPU {value} °C` uses the formatted reading. Other placeholders are `{raw}`,
`{source}`, `{date}` and `{time}`. The optional formula accepts numbers,
`value`, parentheses and `+ - * / %` before decimal formatting. Use
`value / 1000` for millidegrees. Missing readings and failed calculations
hide the overlay.

Add up to three further sources with **+ Source**. Use `{value2}`,
`{value3}` and `{value4}` for them. The primary source controls visibility,
formulas, value formats and meters. A missing or expired secondary
reading displays a dash. Decimal precision and timeout apply to all inputs.

Under **Design overlay…** use **+ Value format** to match a value with
`=`, `>=` or `<=` after calculation and before rounding. Each match can
replace the displayed value and optionally change the foreground color.
Later matches take precedence for the fields they set. For example, map
`on` to `Open` and `off` to `Closed`, or use the following temperature action.

```json
{
  "overlay_source": "mqtt.room/temperature",
  "sources": ["ha.sensor.outside"],
  "template": "In {value} °C\nOut {value2} °C",
  "box": [0, 40, 128, 48],
  "decimals": 1,
  "formats": [
    {"op": ">=", "value": "24", "color": "#ffbb00"},
    {"op": ">=", "value": "28", "color": "#ff4040"}
  ],
  "meter": {"kind": "Trend", "min": 10, "max": 35}
}
```

- **Meter** draws a bar, battery or trend below the text. Set the range
  in calculated units. **Trend** stores the last 32 numeric readings
  in memory while the rule is enabled. Points are spaced by sample,
  regardless of the interval. History clears when the receiver restarts.
- **Auto fit text** reduces the font size to fit the box. Explicit line
  breaks automatically enable fitting for up to eight lines.
- **Custom PNG** converts a PNG to a 16 × 16 RGBA icon in the browser.
  A horizontal strip of two to four square frames plays at four frames
  per second. The rule contains the icon pixels.
- **Pulse** and **Blink** affect the whole overlay. **Bounce icon** moves
  the icon. **Fade** and **Slide** animate entry and exit, including
  state changes. A new overlay in the same box replaces the exiting one.
  **Play effects** runs a preview in the editor only.
- Name a **Shared design** to reuse position, typography, colors, icon
  and effects. Select its name on another overlay. The editor asks before
  propagating changes to other linked actions. **Independent** unlinks
  a copy. Designs live in the actions that use them. Removing the last
  reference removes the design. Text, readings, meters and value formats
  stay independent.

### Queue notifications

Enable **Queue notification** on events containing only sound, text or live
overlays. Queued rules share one in-memory queue. The first event runs
immediately. Later events wait their turn and get their full duration.
Simultaneous events start in descending priority order. Repeated triggers
restart the active timer or refresh one pending entry per rule. Waiting
names appear in the automation status under `queued`. Live overlays
use readings available at display time. Ordinary rules still follow
normal overlay priority and can cover a queued notification.

### Position and preview

Choose **Text overlay** for a fixed message or **Live overlay** for a
reading. **Design overlay…** opens the graphical editor on a 128 × 128
snapshot of the receiver frame. It includes anything already visible,
including active effects. Changes in this dialog stay local to the draft.
The sample value is never saved.

- Drag the rectangle or use the arrow keys to move it. Drag the corner
  or hold Shift while using the arrow keys to resize it. You can also
  enter exact coordinates, snap vertically or restore full width.
- Choose the font, text size, foreground and background colors, opacity
  and scrolling behavior. The preview shows the initial text position.
- Choose **Apply to draft** then **Save rules**. **Cancel** discards the
  design changes. Existing top and bottom positions continue to work.
- Add more actions for independent readings. Identical rectangles share
  a single slot. The highest priority wins, with later actions winning
  ties. Distinct rectangles may overlap. The live and text overlays
  appear above set overlays.

Example actions for a compact label and a reading beside it:

```json
[
  {"overlay_text": "CPU", "box": [0, 110, 42, 18]},
  {
    "overlay_source": "mqtt.psmqtt/servi64/sensors_temperatures/cpu_thermal",
    "box": [42, 110, 86, 18],
    "suffix": " °C", "decimals": 1, "max_age": 180,
    "appearance": {
      "font_preset": "IBM Plex Mono", "size": 14, "motion": "Center",
      "color": "#ffffff", "opacity": 100, "background": "#000000bc"
    }
  }
]
```

The box uses [x, y, width, height]. Text uses RGB and the background
uses RGBA. Font size ranges from 1 to 64 and text opacity from 0 to 100.

## Home Assistant browser

Select **Browse HA** in a rule or **Connections → Browse entities**.
Search the current snapshot by entity ID, friendly name or attribute.
Expand an entity and choose **State** or a scalar attribute. **Refresh**
reads the latest snapshot. Browsing reads from the existing connection. Only saved sources feed the rules and message counters.
People with access to the editor can see the entity list and readings
available to the configured Home Assistant account. Use a restricted
account and keep the receiver on a trusted network.

## Timeouts and diagnostics

Both timeouts default to zero (disabled) and accept up to 604800 seconds.

- **Live overlay → Timeout** hides only that overlay after the source has
  stopped updating. The rule itself may still be active.
- **Connections → MQTT → Timeout** expires individual MQTT readings for
  all rules, overlays and tickers. The timer starts at receipt, including
  retained deliveries. Choose a value longer than the normal publication
  interval. Leave it off for devices that only send state changes.

**Test on panel · 5s** immediately runs the actions of one draft rule on
the physical panel, even if disabled or its conditions are false. It does
not save edits or start new subscriptions. Live overlays need an available
reading. The draft takes precedence over saved rules for five seconds.
Manual selection and panel power still apply. A new draft test replaces
the previous one. Saving rules ends tests.

Open **Recent activity** to see the last 100 starts, restarts, panel tests
and ends in receiver time. Close and reopen the section to refresh it.
The log is in memory and clears at receiver restart.

## Event sounds

Open **Sounds** in the web editor. Select the output, start with low
master volume and use **Save & play test tone**. The speakers connected
to the receiver play the sound. **Play** and **Test sound** use the saved
device and master volume. **Stop all** also clears pending playback.

The library includes a door chime, notification, confirmation, gong,
warning, **Santa – Ho Ho Ho Ho** (`hohohoho`) and test tone.
The Santa clip combines a pitch-adjusted excerpt of
[canucklovingbrit’s recording](https://freesound.org/people/canucklovingbrit/sounds/110641/)
(CC0) with synthesized bells.

Import WAV or MP3 clips up to 30 seconds and 16 MiB.
The browser decodes and mixes the clip to mono. LEDi stores up to 64 uploads
as 44.1 kHz PCM WAV in the receiver's `sounds/` folder. Names and audio
settings live in `sounds.json`. Renaming a clip preserves rule references.
Remove references from all saved rules before deleting a clip.

In **Automations**, add **Play sound** alongside a set change or overlay.
For example, the following rule plays a chime when the door opens and
shows a message until it closes.

```json
{
  "name": "Entrance",
  "while": {"state": "ha.binary_sensor.wohnungstuer", "value": "on"},
  "actions": [
    {"overlay_text": "Tür ist offen"},
    {"sound": "chime", "volume": 60, "mode": "once", "cooldown": 30}
  ]
}
```

- **Once** plays on activation. **Repeat** plays a fixed number of times
  with a pause in seconds. These modes may finish after the rule ends.
- **While active** repeats with a pause. **Loop** repeats continuously.
  Both stop when the rule ends. **Stop sound** stops all playback on
  activation, including pending repeats.
- A retrigger restarts the sound unless its cooldown is still running.
  A state rule already true when loaded can activate immediately. Use an
  event for an actual state transition. A queued notification starts its
  audio when the rule leaves the notification queue.
- Audio priority ranges from 0 to 100. Higher values interrupt lower ones.
  Interrupted continuous actions resume if still active. The audio queue
  holds up to 32 waiting jobs. Output failures appear under **Sounds**.
- Master and action volume multiply. Quiet hours cap master volume during
  the selected interval in receiver time, including across midnight. A cap
  of zero silences respecting actions. Global mute always wins.
- **Check triggers** and **Test on panel** are silent. **Test sound** plays
  one rendition on LEDi, regardless of the repeat or loop settings.
