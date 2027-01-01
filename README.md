# EliPilot 1.0

EliPilot is a personal fork of [openpilot 1.0](https://github.com/commaai/openpilot/commit/5df3948e31e94c423a7402d06a19d7c3cf64383d)
for a Ford Focus Mk4 and a comma four. It combines [BluePilot](https://github.com/BluePilotDev/bluepilot-lateral)
steering with a choice of Ford or EliPilot cruise control, and adds optional low-speed turns and navigation.

**Check your installation** in **Settings → Software**. The version should read **1.0** and the branch
should be **`elipilot`**. The installer at `openpilot.comma.ai` installs comma.ai’s standard release.

> **Driver assistance only.** Stay attentive and ready to steer or brake. EliPilot can miss traffic lights,
> stop signs and speed signs. Its modified Ford safety code allows some signals and ranges that upstream
> openpilot blocks. EliPilot is independent of comma.ai and Ford Motor Company. Neither endorses it.

## Choosing who controls speed

Select **Settings → Developer → Cruise control mode** with the car switched off. The change takes
effect on the next drive. Your steering selection stays the same in both modes.

| Mode | What happens when engaged |
| --- | --- |
| **Ford** | Ford’s adaptive cruise controls acceleration and braking, including Ford’s intelligent speed-sign mode when enabled. EliPilot assists with steering. |
| **Self-drive** | EliPilot controls acceleration and braking. Autospeed treats the set speed as a maximum and can slow for curves, traffic or red lights. |

In **Self-drive**, **Settings → Driving → Follow speed signs** lets a new sign change the maximum
speed using the tolerance learned from Ford’s camera. The tile shows the saved tolerance once known.
Cruise buttons let you override the maximum until the next sign change. Check the displayed speed.

## Other comma four settings

| Where to look | What you can change |
| --- | --- |
| Driving → Ford steering | **Angle** and **Curvature (Ford)** use BluePilot. **Curvature (default)** uses openpilot’s standard Ford steering. |
| Driving → Low-speed turns | Off by default. See [Low-speed turns](#low-speed-turns). |
| Driving → Driving personality | In Self-drive, Aggressive follows more closely. Relaxed uses Standard’s following distance with gentler acceleration. |
| Driving → Always-on driver monitor | Enable attention monitoring while disengaged. Version 1.0 can still issue sleep alerts with this setting off. |
| Device → Stay on after car off | Choose Default, 15, 30 or 60 minutes. Low battery voltage can trigger an earlier shutdown. |
| Developer → Navigation (alpha) | Off by default. See [Navigation](#navigation). |
| Software → Update error | If an update fails, tap this tile to see the latest error before rebooting. |

Change steering, low-speed turn and speed-sign settings with the car off. They apply on the next drive.

## Low-speed turns

Below 32 km/h, the indicator asks the driving model to turn into a side street or at an intersection.
In Angle mode, the car uses its full steering effort while it turns to the side of the indicator. The rack still
turns the wheel slowly and not all the way, so expect to help in tight turns at any speed. This is experimental. The car
may not turn, or may turn too little.

You can push the wheel along with the turn and EliPilot keeps steering. If you turn further than it plans, or push the
other way, it lets go and you steer.

- **It does not give way for you.** Watch for traffic and pedestrians, and be ready to steer or brake.
- **Cancelling the indicator does not cancel the turn at once.** The model remembers a request for up to 6.6 seconds.
- **In Self-drive, it waits after a stop.** If the car stops with the indicator on, it moves off only when you press
  the accelerator. A chime sounds when the car ahead moves or the model wants to go. It does not mean that the light
  is green or that the way is clear, and it can stay silent.
- **In Ford mode, there is no wait and no chime.** Ford’s cruise decides when to move off.

## Navigation

Navigation shows a route map and turn-by-turn directions. It is display only: the car does not follow the route.
It works without comma prime and has no live traffic. Routes are planned on the device.

The map covers Australia. It downloads over Wi-Fi with the car off and takes about 1.8 GB.
**Developer → Send destinations** shows the address and code that an iPhone shortcut needs to send a destination.

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available under the
Open Database License.

## Updates and testing

The **`elipilot`** branch delivers updates to the device. It uses the standard driving and driver-monitoring
models on the comma four. [EliPilot’s downloader](lfs.py) skips the three files for the Chestnut external GPU
by default. For version 1.0 this saves about **766 MB** when all three files would otherwise download.
It leaves previously cached files in place. Operating system updates are separate.

The [release notes](RELEASES.md) describe the 1.0 changes. Ford vehicle integration and safety checks
live in [EliPilot’s opendbc fork](https://github.com/eliant-code/opendbc/tree/elipilot).
Its [GitHub checks](https://github.com/eliant-code/opendbc/actions/workflows/bluepilot.yml?query=branch%3Aelipilot)
cover BluePilot steering, vehicle interfaces, safety test coverage and MISRA C analysis.
Software tests alone cannot verify how a particular car will behave on the road.

---

## About openpilot

openpilot is made by [comma.ai](https://comma.ai) and its contributors. See the
[openpilot repository](https://github.com/commaai/openpilot), [documentation](https://docs.comma.ai) and
[installation guide](https://comma.ai/setup). Its notes on [safety](docs/SAFETY.md) and
[limitations](docs/LIMITATIONS.md) also apply here.

<details>
<summary>MIT Licensed</summary>

openpilot is released under the MIT license. Some parts of the software are released under other licenses as specified.

Any user of this software shall indemnify and hold harmless Comma.ai, Inc. and its directors, officers, employees, agents, stockholders, affiliates, subcontractors and customers from and against all allegations, claims, actions, suits, demands, damages, liabilities, obligations, losses, settlements, judgments, costs and expenses (including without limitation attorneys’ fees and costs) which arise out of, relate to or result from any use of this software by user.

**THIS IS ALPHA QUALITY SOFTWARE FOR RESEARCH PURPOSES ONLY. THIS IS NOT A PRODUCT.
YOU ARE RESPONSIBLE FOR COMPLYING WITH LOCAL LAWS AND REGULATIONS.
NO WARRANTY EXPRESSED OR IMPLIED.**
</details>

<details>
<summary>User Data and comma Account</summary>

EliPilot still sends driving data to comma.ai. The text below is comma.ai’s, so “we” and “our” mean comma.ai.

By default, openpilot uploads driving data to our servers. You can also access your data through [comma connect](https://connect.comma.ai/). We use your data to train better models and improve openpilot for everyone.

openpilot is open source software, and users can disable data collection if they wish.

openpilot logs the road-facing cameras, CAN, GPS, IMU, magnetometer, thermal sensors, crashes, and operating system logs.
The driver-facing camera and microphone are only logged if you explicitly opt-in in settings.

By using openpilot, you agree to [our Privacy Policy](https://comma.ai/privacy). You understand that use of this software or its related services will generate certain types of user data, which may be logged and stored at the sole discretion of comma. By accepting this agreement, you grant an irrevocable, perpetual, worldwide right to comma for the use of this data.
</details>
