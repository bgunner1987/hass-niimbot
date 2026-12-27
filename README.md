<!-- hass-standards:header:start -->
# Niimbot for Home Assistant

A Home Assistant custom integration that prints labels on Niimbot Bluetooth printers using imagespec layouts.

**English** | [한국어](README.ko.md)

<!-- hass-standards:badges:start -->
[![Release](https://img.shields.io/github/v/release/eigger/hass-niimbot?style=flat)](https://github.com/eigger/hass-niimbot/releases)
[![HACS Default](https://img.shields.io/badge/HACS-Default-41BDF5?style=flat)](#installation)
[![Home Assistant minimum](https://img.shields.io/badge/HA-%E2%89%A5%202026.12.0-41BDF5?style=flat)](hacs.json)
[![Tests](https://img.shields.io/github/actions/workflow/status/eigger/hass-niimbot/tests.yml?branch=master&style=flat&label=Tests)](https://github.com/eigger/hass-niimbot/actions/workflows/tests.yml)
[![Validate](https://img.shields.io/github/actions/workflow/status/eigger/hass-niimbot/validate.yml?branch=master&style=flat&label=Validate)](https://github.com/eigger/hass-niimbot/actions/workflows/validate.yml)
[![License](https://img.shields.io/github/license/eigger/hass-niimbot?style=flat)](LICENSE)
[![Downloads](https://img.shields.io/github/downloads/eigger/hass-niimbot/latest/total?style=flat&color=41BDF5&label=Downloads)](https://github.com/eigger/hass-niimbot/releases)
<!-- hass-standards:badges:end -->
<!-- hass-standards:header:end -->

| B1 / B1 Pro | B21 Pro | D110 |
|---|---|---|
| <img src="docs/images/b1.jpg" width="280" alt="B1 / B1 Pro"> | <img src="docs/images/b21pro.jpg" width="280" alt="B21 Pro"> | <img src="docs/images/d110.jpg" width="280" alt="D110"> |

## Requirements

- **Home Assistant:** 2026.12.0 or later.
- **Bluetooth:** A connectable Home Assistant Bluetooth adapter or an active ESPHome Bluetooth proxy.
- **Device:** A supported Niimbot BLE printer.

<!-- ha-marketplace:exclude-start -->
## Installation

<!-- hass-standards:installation:start -->
[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=eigger&repository=hass-niimbot)
<!-- hass-standards:installation:end -->

1. Click the badge above to open the repository in Marketplace.
2. If you need to add it yourself, go to **Settings → Marketplace → Add from link** and enter <https://github.com/eigger/hass-niimbot>. Connect GitHub if prompted.
3. Select **Install**. Restart Home Assistant if prompted, then continue to [Configuration](#configuration).
<!-- ha-marketplace:exclude-end -->

## Configuration

Turn the printer on, wake it and disconnect the NIIMBOT phone app. Select **Settings → Devices & services → Add integration → Niimbot** and choose a discovered printer.

### Setup parameters

| Field | Description |
|---|---|
| Device | The printer to add. Only shown when you add the integration yourself; a discovered printer is already chosen. |
| Keep BLE Connection | Stay connected instead of disconnecting after each poll and print. Prints start sooner, but the printer's battery drains faster and no other app can connect. Off by default. |
| Fetch Label Info Online | Look up the loaded label's name and size at NIIMBOT by its product code. Off by default. |

Home Assistant connects to the printer once before it is added, so it has to stay on until the form closes.

### Options

**Settings → Devices & services → Niimbot → Configure** changes **Keep BLE Connection** and **Fetch Label Info Online** later, and adds:

| Option | Description |
|---|---|
| Allow AI printing | Let AI agents print real labels on this printer, see [AI agents / MCP](#ai-agents-mcp). Off by default. |

See [Bluetooth proxy setup](https://github.com/eigger/blesession/blob/main/docs/bluetooth.md), [Niimbot setup](docs/setup.md#bluetooth-connection) and [troubleshooting](docs/troubleshooting.md).

## Quick start

Enable **Fetch Label Info Online** in the integration options to automatically use the loaded label's size after a successful lookup. Run this from **Developer tools → Actions** and replace the target with your printer:

```yaml
action: niimbot.print
target:
  device_id: <your device>
data:
  payload:
    - type: text
      value: Hello World!
      x: 10
      y: 10
      size: 28
```

See [payload guide](docs/payload.md) and [examples](examples/README.md) for more print and automation recipes. See [Actions](docs/actions.md) for parameters and [imagespec's element reference](https://github.com/eigger/imagespec/blob/main/docs/elements.md) for payload syntax.

## Supported printers

The integration talks to Niimbot printers over Bluetooth Low Energy.

- **Verified:** B1, B1 Pro, B2 Pro, B21 Pro and D110.
- **May work:** the other Niimbot models in the [device reference](docs/devices.md), which lists print widths, densities and label types.
- **Not expected to work:** models with an ID in the 51xxx, 52xxx and 53xxx ranges (for example B11, S1, S3, B50, T6, T7 and T8). They are rebadged hardware with a different protocol. Printing over USB or Wi-Fi is not supported.

## Supported functionality

Each printer becomes one device. Which entities it gets depends on the model; the [entity reference](docs/entities.md) has the details.

- **Sensors:** battery, label type, print density and speed, print progress and duration, last error, last failure and error count. Printers that read the roll's RFID tag add the remaining, used and total labels, and ribbon printers the same for the ribbon.
- **Binary sensors:** connection, cover, paper, RFID and ribbon.
- **Image:** the last printed or previewed label.
- **Select:** auto shutdown time. **Switch:** connection sound.
- **Buttons:** settings reset, test page and calibration, on models that support them.
- **Event:** `niimbot_roll_changed` is fired on the event bus when another label roll is detected.

### Actions

- `niimbot.print` renders a payload and prints it, or only returns a preview.
- `niimbot.refresh_info` reads the printer's settings and device information again.

All fields, targets and responses are described in [Actions](docs/actions.md).

## Use cases

- Print storage, food or address labels from a script, a dashboard button or a voice command.
- Print a label when something happens, for example the date when a jar is filled.
- Get a message before the label roll or the battery runs out.
- Check how a label looks in Home Assistant before using up a real one.

## Automation examples

Tell someone when the label roll is almost empty:

```yaml
alias: Label roll almost empty
triggers:
  - trigger: numeric_state
    entity_id: sensor.<your printer>_labels_remaining
    below: 10
actions:
  - action: notify.send_message
    target:
      entity_id: notify.<your phone>
    data:
      message: "Only {{ trigger.to_state.state }} labels left on the roll."
```

Print today's date with a button helper:

```yaml
alias: Print a date label
triggers:
  - trigger: state
    entity_id: input_button.date_label
actions:
  - action: niimbot.print
    target:
      device_id: <your device>
    data:
      width: 400
      height: 240
      payload:
        - type: text
          value: "{{ now().strftime('%Y-%m-%d') }}"
          x: 20
          y: 90
          size: 60
```

More: [examples](examples/README.md).

## Data updates

The integration polls the printer over Bluetooth every 10 minutes and reads it again after each print. Without **Keep BLE Connection** it connects only for the poll or the print and disconnects afterwards.

Most Niimbot printers switch themselves off between jobs. Home Assistant then keeps polling, and the values that do not change while the printer is off, such as the battery level and the remaining labels, keep showing the last known state. Live values such as the cover become unavailable. **Connection** shows whether the printer is connected right now. See [While the printer is off](docs/entities.md).

<a name="ai-agents-mcp"></a>

## AI agents / MCP

The integration registers a **Niimbot** LLM API, so an AI agent can see your label printers, design a label and preview it. Enable it in either place:

- **Assist:** Settings > Voice assistants > your assistant > *Control Home Assistant* > add **Niimbot**.
- **MCP Server:** add the [Model Context Protocol Server](https://www.home-assistant.io/integrations/mcp_server/) integration and select **Niimbot** as an exposed API (the API-specific endpoint is `/api/mcp/niimbot`).

Tools: `list_printers` (printers, label size, supplies, battery, last error), `get_payload_guide` (the element reference for 1-bit black and white labels) and `print_label`.

- **Administrators only.** Every tool checks that the caller is an active administrator.
- **Preview first.** `print_label` renders only and returns the picture by default (`preview=true`). Nothing is printed until the agent repeats the call with `preview=false`.
- **Printing is opt-in per printer.** Printing consumes labels and cannot be undone, so *Allow AI printing* (Settings > Devices & services > Niimbot > Configure) is **off** by default. While it is off an agent can still list printers and preview.
- **Limits.** At most 3 copies per call, one print per printer every 30 s (one preview every 5 s). A label wider than the printhead is refused before the printer is contacted.
- **Untrusted payloads.** What an agent writes is rendered in a resource-limited child process with a reduced element set (everything except `plot`), no local files and only public `https` images.

<a name="important-limits"></a>

## Important limitations

B1, B1 Pro, B2 Pro, B21 Pro and D110 are the representative verified models; other models and firmware may behave differently. See [model settings and label sizing](docs/label-sizing.md) and the [full device reference](docs/devices.md).

Online label lookup is optional and off by default. When enabled, only the label product barcode is sent to NIIMBOT's catalogue. If lookup fails, specify dimensions explicitly: the legacy `400×240` px fallback does not fit every roll. A reported BLE success does not verify physical print quality.

- Labels are printed in black and white; the second colour of two-colour rolls is not used.
- A printer that is switched off cannot be turned on from Home Assistant.
- The printer accepts one Bluetooth connection at a time.

## Troubleshooting

| Problem | What to do |
|---|---|
| The printer is not found | Turn it on, keep it close to the adapter or an active proxy, and close the NIIMBOT app on your phone. |
| *The connection failed* while adding it | Another app or Home Assistant is still connected. Close it, press the power button and try again. |
| A label does not print | Open the attributes of **Last Failure**: `likely_cause` says what to check. |
| Entities are unavailable | The printer is off. They come back with the next poll after it is turned on, or right away with `niimbot.refresh_info`. |

For a bug report, use **⋮ → Download diagnostics** on the Niimbot integration page. Addresses, serial numbers and tag IDs are removed from the file. The [troubleshooting guide](docs/troubleshooting.md) explains each failure in detail.

## Removing the integration

1. Go to **Settings → Devices & services → Niimbot**, open the **⋮** menu of the printer and select **Delete**.
2. To remove the integration itself, delete all its printers first. Then open **Niimbot** in **Settings → Marketplace**, select **Remove** and restart Home Assistant.

The printer keeps its settings.

<a name="documentation-and-support"></a>

## Documentation

- [Documentation index](docs/README.md)
- [Setup and options](docs/setup.md)
- [Troubleshooting](docs/troubleshooting.md) ([한국어](docs/ko/troubleshooting.md))
- [Development and tests](CONTRIBUTING.md)

<!-- hass-standards:support:start -->
## Support

- [Issues](https://github.com/eigger/hass-niimbot/issues): Report bugs or request features.
- [Discussions](https://github.com/eigger/hass-niimbot/discussions): Ask questions and share your experience.
<!-- hass-standards:support:end -->

<!-- hass-standards:related-projects:start -->
## Related Projects

- [imagespec](https://github.com/eigger/imagespec): payload renderer and element reference
- [niimblue](https://github.com/MultiMote/niimblue): Niimbot protocol implementation
- [Stash](https://github.com/eigger/stash): inventory manager with Niimbot printing support
<!-- hass-standards:related-projects:end -->

<!-- hass-standards:license:start -->
## License

Released under the [MIT License](LICENSE).
<!-- hass-standards:license:end -->
