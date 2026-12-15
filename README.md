# EliPilot 1.0

EliPilot is a personal fork of [openpilot 1.0](https://github.com/commaai/openpilot/commit/5df3948e31e94c423a7402d06a19d7c3cf64383d)
for a Ford Focus Mk4 and a comma four. It combines [BluePilot](https://github.com/BluePilotDev/bluepilot-lateral)
steering with a choice of Ford or EliPilot cruise control.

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
| Driving → Low-speed steering | In Angle mode, choose the steering strength. With a boost selected, **Low-speed steering below** sets the speed threshold. |
| Driving → Driving personality | In Self-drive, Aggressive follows more closely. Relaxed uses Standard’s following distance with gentler acceleration. |
| Driving → Always-on driver monitor | Enable attention monitoring while disengaged. Version 1.0 can still issue sleep alerts with this setting off. |
| Device → Stay on after car off | Choose Default, 15, 30 or 60 minutes. Low battery voltage can trigger an earlier shutdown. |
| Software → Update error | If an update fails, tap this tile to see the latest error before rebooting. |

Change steering and speed-sign settings with the car off. They apply on the next drive.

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

<details>
<summary>Upstream openpilot documentation, installers and test badges from comma.ai</summary>

<div align="center" style="text-align: center;">

<h1>openpilot</h1>

<p>
  <b>openpilot is an operating system for robotics.</b>
  <br>
  Currently, it upgrades the driver assistance system in 325+ supported cars.
</p>

<h3>
  <a href="https://docs.comma.ai">Docs</a>
  <span> · </span>
  <a href="https://docs.comma.ai/contributing/roadmap/">Roadmap</a>
  <span> · </span>
  <a href="https://github.com/commaai/openpilot/blob/master/docs/CONTRIBUTING.md">Contribute</a>
  <span> · </span>
  <a href="https://discord.comma.ai">Community</a>
  <span> · </span>
  <a href="https://comma.ai/shop">Try it on a comma four</a>
</h3>

Quick start: `bash <(curl -fsSL openpilot.comma.ai)`

[![openpilot tests](https://github.com/commaai/openpilot/actions/workflows/tests.yaml/badge.svg)](https://github.com/commaai/openpilot/actions/workflows/tests.yaml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![X Follow](https://img.shields.io/twitter/follow/comma_ai)](https://x.com/comma_ai)
[![Discord](https://img.shields.io/discord/469524606043160576)](https://discord.comma.ai)

</div>

<table>
  <tr>
    <td><a href="https://youtu.be/NmBfgOanCyk" title="Video By Greer Viau"><img src="https://github.com/commaai/openpilot/assets/8762862/2f7112ae-f748-4f39-b617-fabd689c3772"></a></td>
    <td><a href="https://youtu.be/VHKyqZ7t8Gw" title="Video By Logan LeGrand"><img src="https://github.com/commaai/openpilot/assets/8762862/92351544-2833-40d7-9e0b-7ef7ae37ec4c"></a></td>
    <td><a href="https://youtu.be/SUIZYzxtMQs" title="A drive to Taco Bell"><img src="https://github.com/commaai/openpilot/assets/8762862/05ceefc5-2628-439c-a9b2-89ce77dc6f63"></a></td>
  </tr>
</table>


## Using openpilot in a car

To use openpilot in a car, you need four things:
1. **Supported Device:** a comma four, available at [comma.ai/shop/comma-four](https://comma.ai/shop/comma-four).
2. **Software:** The setup procedure for the comma four allows users to enter a URL for custom software. Use the URL `openpilot.comma.ai` to install the release version.
3. **Supported Car:** Ensure that you have one of [the 325+ supported cars](docs/CARS.md).
4. **Car Harness:** You will also need a [car harness](https://comma.ai/shop/car-harness) to connect your comma four to your car.

We have detailed instructions for [how to install the harness and device in a car](https://comma.ai/setup). Note that it's possible to run openpilot on [other hardware](https://blog.comma.ai/self-driving-car-for-free/), although it's not plug-and-play.


### Branches

Running `master` and other branches directly is supported, but it's recommended to run one of the following prebuilt branches:

| comma four branch      | comma 3X branch        | URL                                    | description                                                                         |
|------------------------|------------------------|----------------------------------------|-------------------------------------------------------------------------------------|
| `release-mici`         | `release-tizi`         | openpilot.comma.ai                     | This is openpilot's release branch.                                                 |
| `release-mici-staging` | `release-tizi-staging` | openpilot-test.comma.ai                | This is the staging branch for releases. Use it to get new releases slightly early. |
| `nightly`              | `nightly`              | openpilot-nightly.comma.ai             | This is the bleeding edge development branch. Do not expect this to be stable.      |
| `nightly-dev`          | `nightly-dev`          | installer.comma.ai/commaai/nightly-dev | Same as nightly, but includes experimental development features for some cars.      |

For [chestnut](https://comma.ai/shop/chestnut), use the following installer URLs:

| branch                       | URL                                                        | description                                                                         |
|------------------------------|------------------------------------------------------------|-------------------------------------------------------------------------------------|
| `nightly-chestnut`           | installer.comma.ai/commaai/nightly-chestnut                | This is the bleeding edge development branch. Do not expect this to be stable.      |
| `nightly-chestnut-dev`       | installer.comma.ai/commaai/nightly-chestnut-dev            | Same as nightly, but includes experimental development features for some cars.      |

## To start developing openpilot

openpilot is developed by [comma](https://comma.ai/) and by users like you. We welcome both pull requests and issues on [GitHub](https://github.com/commaai/openpilot).

* Join the [community Discord](https://discord.comma.ai)
* Check out [the contributing docs](docs/CONTRIBUTING.md)
* Check out the [openpilot tools](tools/)
* Code documentation lives at [docs.comma.ai](https://docs.comma.ai)
* Information about running openpilot lives on the [community wiki](https://github.com/commaai/openpilot/wiki)

Want to get paid to work on openpilot? [comma is hiring](https://comma.ai/jobs#open-positions) and offers lots of [bounties](https://comma.ai/bounties) for external contributors.

## Safety and Testing

* openpilot observes [ISO26262](https://en.wikipedia.org/wiki/ISO_26262) guidelines, see [SAFETY.md](docs/SAFETY.md) for more details.
* openpilot has software-in-the-loop [tests](.github/workflows/tests.yaml) that run on every commit.
* The code enforcing the safety model is written in C, see [opendbc](https://github.com/commaai/opendbc#code-rigor) and [panda](https://github.com/commaai/panda#code-rigor) code rigor for more details.
* opendbc has software-in-the-loop [safety tests](https://github.com/commaai/opendbc/tree/master/opendbc/safety/tests) for every supported car.
* Internally, we have a hardware-in-the-loop [test suite](alfred.toml) that builds and tests openpilot on device.
* panda has additional hardware-in-the-loop [tests](https://github.com/commaai/panda/tree/master/tests/hitl).
* We run the latest openpilot in a testing closet containing 10 comma devices continuously replaying routes.

</details>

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

By default, openpilot uploads driving data to our servers. You can also access your data through [comma connect](https://connect.comma.ai/). We use your data to train better models and improve openpilot for everyone.

openpilot is open source software, and users can disable data collection if they wish.

openpilot logs the road-facing cameras, CAN, GPS, IMU, magnetometer, thermal sensors, crashes, and operating system logs.
The driver-facing camera and microphone are only logged if you explicitly opt-in in settings.

By using openpilot, you agree to [our Privacy Policy](https://comma.ai/privacy). You understand that use of this software or its related services will generate certain types of user data, which may be logged and stored at the sole discretion of comma. By accepting this agreement, you grant an irrevocable, perpetual, worldwide right to comma for the use of this data.
</details>
