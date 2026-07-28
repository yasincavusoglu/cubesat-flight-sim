# cubesat-flight-sim

[![smoke](https://github.com/yasincavusoglu/cubesat-flight-sim/actions/workflows/smoke.yml/badge.svg)](https://github.com/yasincavusoglu/cubesat-flight-sim/actions/workflows/smoke.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)

An end-to-end **CubeSat autonomous flight-software simulator** — on-board computer (OBC) +
ground station — built for the Turkish Space Agency (TUA) Astro Hackathon (4th place). It
models the software stack of a small satellite: a multi-rate scheduler over a software bus,
electrical power, attitude GNC, fault detection & recovery (FDIR), an uplink/downlink comms
link, and an **on-board edge-AI detection payload**.

> This is a **simulation** — no flight hardware required. Trained weights and the image
> dataset are not included; the AI payload runs in a self-contained simulation mode without them.

## Architecture

```mermaid
flowchart LR
    SCH["scheduler<br/>multi-rate tasks"] --> BUS["software_bus<br/>in-process message bus"]
    BUS --> EPS["eps_guc<br/>power, battery, safe mode"]
    BUS --> GNC["gnc_kinematik<br/>attitude kinematics + PID"]
    BUS --> FDIR["adcs_fdir<br/>fault detect, watchdog"]
    BUS --> PAY["ai_detection<br/>IR small-target payload"]
    BUS --> MODE["gorev_kontrol<br/>mission modes"]
    BUS --> COM["haberlesme<br/>packet link"]
    FDIR -.->|virtual sensor fallback| GNC
    FDIR -.->|safe mode trigger| MODE
    COM -->|telemetry downlink| GS["yer_istasyonu<br/>ground station + GUI"]
    GS -->|command uplink| COM
```

**On-board computer (`main_otonom.py`)** runs the autonomous loop over these modules:

| Module | Role |
|---|---|
| `scheduler.py` | multi-rate cooperative task scheduler |
| `software_bus.py` | in-process message bus between subsystems |
| `eps_guc.py` | EPS — electrical power state (battery, load, safe mode) |
| `gnc_kinematik.py` | GNC — attitude kinematics + PID pointing control |
| `adcs_fdir.py` | ADCS + **FDIR**: fault detection/isolation/recovery, watchdog, virtual-sensor fallback |
| `haberlesme.py` | comms — uplink command / downlink telemetry (X-band packet model) |
| `gorev_kontrol.py` | mission control / mode management |
| `ai_detection.py` + `ir_target_net.py` | on-board edge-AI: IR small-target detection (PyTorch, CPU) |
| `canli_veri_motoru.py` | live telemetry engine |

**Ground segment:** `yer_istasyonu.py` (ground station), `baslatici_pc1.py` (satellite side)
and `baslatici_pc2.py` (ground side) launchers, plus optional **PyQt6 panels**
(`gui_obc.py`, `gui_yer_istasyonu.py`, `canli_veri_motoru_gui.py`) for OBC monitoring and a
3D mission-control view.

`ir_target_net.py` and `deneme.py` implement a **DNANet-style Dense Nested Attention Network**
for infrared small-target detection (reference: Li et al., *IEEE TIP* 2023) — a from-scratch
reimplementation used as the satellite's imaging payload.

## What it demonstrates
- Flight-software thinking: multi-rate scheduling, a subsystem message bus, explicit modes.
- **FDIR / autonomy:** fault detection, a watchdog, and an analytical virtual-sensor fallback.
- Edge-AI on a constrained target: CPU-only PyTorch inference as an on-board payload.
- A full OBC ↔ ground-station telemetry/command loop with GUI panels.

## Run
Requires Python 3, `numpy`, `torch`, `opencv-python`, and (for the panels) `PyQt6`.

```bash
# satellite / on-board computer side
python3 baslatici_pc1.py
# ground station side (separate process/terminal)
python3 baslatici_pc2.py
```
Set `CUBESAT_GUI_MODE=1` to launch with the Qt panels. Without trained weights or a camera
buffer, the AI payload runs in simulation mode.

## Notes
- Developed for the TUA Astro Hackathon (team project); this repository is the software stack.
- Model weights (`*.pth`) and the training image dataset are intentionally not included.

## License
MIT — see [LICENSE](LICENSE).
