# Changelog

*[🇩🇪 Deutsche Version](CHANGELOG.md)*

All notable changes to this project are documented here.

## Unreleased

### Fixed

- The diagnostics download now also works when setup fails (instead of erroring out); it then includes the entry's state.
- A stray `0x0D` byte or the tail of a foreign telegram (e.g. from a second client on the bridge) no longer makes a valid response get lost; the parser resynchronizes.
- If the device does not answer at all (powered off, wrong baud rate), the poll now aborts after three unanswered commands (about 9 s instead of about 60 s).
- The “Failed polls” sensor now updates during an ongoing outage (previously only after recovery).
- The “no data” repair issue now also appears when the outage already exists at startup or reload, and is removed when the integration entry is deleted.
- Reconfiguring: a name you gave the entry is kept; only an automatically generated title follows the new connection (also when switching from TCP to USB).
- Unexpected errors while validating the connection are now logged.
- README: note that entity IDs contain the host with serial over TCP.
- **Heads-up:** The “Regeneration active” binary sensor is now on only during regeneration steps 1–10. Previously it was on for every step except “columns in operation”, including the T-steps (e.g. “T-Power On”) that run about every three hours independent of a regeneration. Automations on “regeneration running” therefore no longer trigger several times a day.
- **Heads-up:** The “Regenerations since service” sensor now uses state class `total_increasing` (previously `total`) so the service reset no longer produces a negative difference in long-term statistics. Home Assistant may show a repair notice for this; the statistics can be fixed there.
- After a longer outage (three failed polls in a row) the old values are discarded. If the device then answers only partially, the remaining sensors no longer show hours-old values as current but become unavailable.
- Options: a regeneration polling interval longer than the polling interval is now rejected (it was silently ignored before).
- The device now shows the firmware version (power electronics).
- Closing the connection no longer waits indefinitely for the peer.
- README: note that IPv6 addresses are not supported; translations and documentation harmonized.
- Reconfigure: if the target (port or host) stays the same, the running connection briefly frees it for the check. Before, the check failed with “cannot connect” when a bridge allows only one connection or the serial port was already in use.
- The host name for serial over TCP is stored in lower case; the same host in a different spelling now counts as already configured (no duplicate entry). The error for an invalid host now names the restrictions (no IPv6, no port, no path).

## 1.4.1 – 2026-11-30

### Fixed

- Reconfiguring only the baud rate on the same port aborted with “already configured” instead of saving. It now aborts only if another entry already uses the port.
- If setup fails after the connection was opened, the connection is now closed.
- The diagnostics download now also redacts host and port in the last exception's message.

## 1.4.0 – 2026-11-08

### New

- “Keep connection open” option. By default nothing changes: the connection is closed after every poll. On errors it is closed and re-established even with the option on.

## 1.3.0 – 2026-10-24

### New

- “Regenerating column” sensor (None / Column 1 / Column 2) from bit 7 of the regeneration step. Bit 7 alternates with every regeneration and is confirmed on the appliance over five regenerations (the column's remaining capacity jumps back after the regeneration). In the T-steps (`T-Power On …`) the bit means something else and is not evaluated.

## 1.2.0 – 2026-10-24

### New

- Optional diagnostic sensors “Device calendar week” (`0x27`) and “Water consumption 24 h (maximum?)” (`0x09`), both disabled by default; their meaning is inferred from SoftControl's display.
- The pause between two commands is 0.2 instead of 0.5 s (as in SoftControl); a full read now takes about 3.5 instead of 8.5 s.

## 1.1.0 – 2026-10-15

### Breaking changes

- **Home Assistant 2026.10 or newer** is required (Home Assistant's serial port picker).
- The connection is now stored as a single value (`serial_port`, for TCP as `socket://host:port`); the unique ID is the connection itself. Existing entries are migrated automatically. The baud rate is now part of the connection and changed via **Reconfigure**; the options only contain the polling intervals.
- The integration depends on `usb` (loaded automatically).

### New

- Setup and reconfiguration start with a menu **USB / serial** or **Network (ser2net / TCP)**; the connection type can be switched later.
- Serial port selection through Home Assistant's port picker.
- Diagnostic sensors “Last successful poll” and “Failed polls”.
- Repair issue when no poll has succeeded for over 10 minutes.
- The device can be removed from the UI.

### Internal

- Tests and CI run on Python 3.14 and Home Assistant 2026.10.

## 1.0.0 – 2026-10-15

### Breaking changes

- **Device type** and **regeneration step** are now enum sensors. The state is a key (`type_12`, `step_0`), the UI shows the translated label. Automations or templates that compare against the previous German texts must be adjusted. Unknown values no longer produce a state.
- The **sensor classes** changed: 24 h water consumption and nominal/remaining capacity are plain measurements without the water device class. Peak flow uses the volume flow rate device class.
- TCP entries are migrated automatically (unique ID without `.0` on the port).
- Liter values are displayed without decimals for **new** entities, salt consumption with two. Existing entities keep their display until the display precision is changed in the entity settings.

### New

- “Remaining capacity column 1/2 (percent)” sensors and a “Regeneration active” binary sensor.
- The regeneration step is polled faster (default 15 s) than the other values (default 60 s); both intervals are configurable.
- Detected serial ports are offered in the wizard; documentation and texts for ser2net.
- The connection (port, host, TCP port) can be reconfigured.
- Diagnostics download with redacted configuration, values and raw frames.
- Sensors are only created for values the appliance actually reports.
- The device is named after the config entry.
- Icons for the sensors and an own logo for the README.

### Fixed

- Replies to a different command (echo, late or foreign replies with a second client) no longer abort the poll.
- A single failing command no longer makes every sensor unavailable; values expire only after three consecutive misses.
- Scaled values (salt consumption) without floating-point noise.
- The TCP port was stored as a float (`8899.0`) and ended up in the unique ID.

### Internal

- CI with pytest and ruff, Dependabot, Home Assistant integration tests.

## 0.3.0

Previous version (state of the first publication in the repository).
