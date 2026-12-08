# LED Matrix Panel

Python project for the Raspberry Pi `ledi` and local development. Open
`/home/pi/led-matrix-panel` using VS Code's Remote - SSH extension, or open
`led-matrix-panel.code-workspace` in either the remote or local window.

The intended display consists of four 64 × 64 RGB modules arranged as a
128 × 128 display. The project is a starting point only: it does not yet
initialize the matrix or receive Art-Net.

## What the previous setup shows

The Pi is a Raspberry Pi 3 Model B Plus running Debian 11 with Python 3.9.
The user shell history contains experiments with
[rpi-rgb-led-matrix](https://github.com/hzeller/rpi-rgb-led-matrix), including
its demo and image viewer. A copy exists under `/opt/rpi-rgb-led-matrix`, but
this project does not depend on that copy.

The later repeated commands used `--led-rows=64 --led-cols=32 --led-chain=4
--led-parallel=2 --led-scan-mode=0`. These settings describe a logical
128 × 128 canvas, but `cols=32` conflicts with the stated 64 × 64 physical
module size. The history also contains many different experiments, including
conflicting and invalid arguments. A command in the history does not prove
that it worked or that it describes the current wiring.

The existing `/home/pi/art-net.py` is a separate historical experiment. It
uses the `rgbmatrix` Python bindings, Twisted and UDP port 6454 to receive
Art-Net and calls `SetPixel` for RGB data. Its configuration is for a single
64 × 64 panel, not the four-module display. It specifies regular GPIO
mapping, BGR color order, multiplexing 6, GPIO slowdown 1 and disabled
hardware pulsing. These values are evidence of an experiment, not confirmed
settings for the current display. Its sequence and universe handling are
limited, and its display loop excludes the last row. It should not be treated
as a finished receiver.

Before enabling hardware, verify the panel model, adapter, power supply,
connection order, orientation, GPIO mapping, panel dimensions and scan and
multiplexing settings. Do not copy the contradictory experimental settings
into production as if they were confirmed.

## Python setup

Create a Python 3.9 or newer virtual environment, then install this project:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m led_matrix
```

Debian may require its `python3-venv` package for the first command. On this
Pi it was unavailable. For a fresh environment on Python 3.9, the following
alternative uses the [official pip bootstrap script](https://bootstrap.pypa.io/pip/3.9/get-pip.py):

```sh
python3 -m venv --without-pip .venv
mkdir -p .build
curl -fsSL https://bootstrap.pypa.io/pip/3.9/get-pip.py -o .build/get-pip.py
.venv/bin/python .build/get-pip.py
.venv/bin/python -m pip install -e .
```

Do not overwrite an existing environment without checking it first.
The starter command only prints the project status; it does not touch GPIO.
The VS Code workspace selects `.venv/bin/python` as its default interpreter.

## Matrix driver

The `rgbmatrix` binding used by the historical code comes from the
upstream C++ library, not from a verified PyPI distribution. The current
upstream Python package requires Python 3.11 or newer, while this Pi has
Python 3.9. The older upstream revision used on the Pi was built from a
separate source checkout and installed into this project's virtual environment.
Importing the binding and checking its native dependencies succeeded without
using `/opt`. Hardware access and display settings still need separate testing.

To reproduce the driver build in a new environment on this Pi, first create the
virtual environment above. The build also needs Git, make, a C++ compiler and
the Python development headers. Then run:

```sh
.venv/bin/python -m pip install wheel "Cython==0.29.37"
mkdir -p .build
git clone https://github.com/hzeller/rpi-rgb-led-matrix.git .build/rpi-rgb-led-matrix
git -C .build/rpi-rgb-led-matrix checkout --detach e2570789feeea77fbe24a36dd7aaefa496e13d3d
make -C .build/rpi-rgb-led-matrix build-python \
  PYTHON="$PWD/.venv/bin/python" CYTHON="$PWD/.venv/bin/cython"
.venv/bin/python -m pip install --no-build-isolation ./.build/rpi-rgb-led-matrix/bindings/python
.venv/bin/python -c 'import rgbmatrix; print(rgbmatrix.__file__)'
```

The clone command expects `.build/rpi-rgb-led-matrix` not to exist. Neither
the source checkout nor the virtual environment is committed. This legacy
revision is pinned for compatibility, not asserted to be up to date; review
its maintenance and security before relying on it.
