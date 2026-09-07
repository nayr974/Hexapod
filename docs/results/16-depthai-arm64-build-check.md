# Task 16 results: DepthAI driver build check on arm64, no camera

Brief: `docs/tasks/16-depthai-arm64-build-check.md`. Logs: `bench/16/logs/`.
Workspace: `base/ros2_ws/` (`src/`, `build/`, `install/`, `log/` gitignored;
`bench/16/ws-manifest.txt` is what recreates `src/`).

**Run window** 2026-09-07, **00:29:39Z – 00:43Z UTC**, about **14 minutes** of
box time against a one-hour box. No camera was attached at any point and none
exists; every device enumeration below returned empty.

**Box** `gx10-1`, DGX OS / Ubuntu 24.04, kernel `6.17.0-1032-nvidia`, `aarch64`,
20 cores, 121 GiB RAM (18 GiB available — the GPU work and the robot were live
throughout), 632 GB free on `/` at start.
**Docker 29.2.1**, CDI spec dir `/var/run/cdi` (`/etc/cdi` does not exist), as
task 02 Part G recorded. **The GPU was deliberately not attached** — no
`--device nvidia.com/gpu=…`, no `--gpus`. Nothing here needs it.
**No sudo was used.** `uv 0.12.9`. Host Python 3.12.3 was never installed into.

**Politeness** Every build ran `nice -n 19` with `MAKEFLAGS=-j6` and
`colcon build --parallel-workers 2 --executor sequential`. `apt-get` runs were
`nice -n 19` too.

---

## Part A: ROS 2 Jazzy on this box

`bench/16/logs/A-docker-pull-jazzy.log`, `A-image-inspect.log`,
`A-container-start.log`, `A-ros2-checks.log`.

**Image** `ros:jazzy-ros-base`, pulled 00:29:39Z–00:29:55Z (**16 s**).

| | |
|---|---|
| manifest-list digest | `sha256:2589a8fba5257307857890173c069852c2abf913a0be7970f172478baecb09e4` |
| arm64 manifest digest | `sha256:d849b6203853848bf20f5e5d6d77c1275bff1ff727d93ab055799cb33c2dac7a` |
| image id | `sha256:cc9b02bb6caecebb32ca3c3cfce11d6a4b90b0bd7e904e168e9c23819a2cfffb` |
| arch / os | `arm64/linux`, built 2026-08-18T20:24:25Z |
| size on disk | 895,511,831 B (896 MB) |

Every container below was started **by that digest**, not by tag. Inside:
`uname -m` = `aarch64`, `Ubuntu 24.04.4 LTS`, `ROS_DISTRO=jazzy`,
`ros-jazzy-ros-base 0.11.0-1noble.20260614.091815`,
`ros-jazzy-rclcpp 28.1.21-1noble.20260612.095833`.

**`ros2 --version` does not exist in Jazzy.** Verbatim:

```
$ ros2 --version
usage: ros2 [-h] [--use-python-default-buffering]
ros2: error: unrecognized arguments: --version
```

The distribution is identified instead by `ros2 doctor --report` —
`distribution name: jazzy`, `distribution type: ros2`,
`distribution status: active`, `middleware name: rmw_fastrtps_cpp`,
`platform info: Linux-6.17.0-1032-nvidia-aarch64-with-glibc2.39` — and by the
`dpkg` versions above. `ros2 doctor --report` also printed 194 package
version rows; nothing was reported missing.

**`ros2 topic list` runs**, exit 0, in a default-bridge container:

```
/parameter_events
/rosout
```

Sourcing `/opt/ros/jazzy/setup.bash` is required for every `ros2` call — the
image sets `ROS_DISTRO` but does not source the overlay in a non-interactive
`docker exec`. `ROS_LOCALHOST_ONLY=1` was set, and **it is deprecated in Jazzy**;
it is honoured but prints, on every node start:

```
[WARN] [rcl]: ROS_LOCALHOST_ONLY is deprecated but still honored if it is enabled.
              Use ROS_AUTOMATIC_DISCOVERY_RANGE and ROS_STATIC_PEERS instead.
[WARN] [rcl]: 'localhost_only' is enabled, 'automatic_discovery_range' and
              'static_peers' will be ignored.
```

`ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST` is the replacement and was also set;
`ROS_LOCALHOST_ONLY` wins while present, so a future workspace should set only
the new variable. `ROS_DOMAIN_ID` 99/98/97 was used to keep the three containers
apart. `base/ros2_ws` was bind-mounted at `/ws` and is writable; the container's
uid 0 wrote build artefacts and they were `chown`ed back to 1000:1000 from
inside the container, so **no host root was needed for the mount either**.

---

## Part B: the OAK-D Pro path, DepthAI v2

### B.1 — the Jazzy binary exists on arm64

`bench/16/logs/B-apt-cache-policy.log`, `B-apt-install.log`.
`apt-get update` inside the container fetched 38.4 MB in 2 s.

| package | candidate (all `arm64`, `packages.ros.org/ros2/ubuntu noble/main`) |
|---|---|
| `ros-jazzy-depthai-ros` | **2.12.2**-1noble.20260614.095454 |
| `ros-jazzy-depthai-ros-driver` | **2.12.2**-1noble.20260614.093752 |
| `ros-jazzy-depthai` (the core) | **2.31.1**-1noble.20260305.233843 |
| `ros-jazzy-depthai-bridge` | 2.12.2-1noble.20260614.073844 |
| `ros-jazzy-depthai-ros-msgs` | 2.12.2-1noble.20260612.102853 |
| `ros-jazzy-depthai-descriptions` | 2.12.2-1noble.20260614.092049 |
| `ros-jazzy-depthai-examples` | 2.12.2-1noble.20260614.092328 |

So: **an arm64 binary exists, and the DepthAI core it pins is v2, at 2.31.1**
(`apt-cache show ros-jazzy-depthai`: `Architecture: arm64`, 24,271,976 B, depends
only on `libc6`, `libgcc-s1`, `libopencv-core406t64`, `libopencv-imgproc406t64`,
`libstdc++6`, `libopencv-dev`, `libusb-1.0-0-dev`, `nlohmann-json3-dev`,
`ros-jazzy-ros-workspace`). `apt-cache depends ros-jazzy-depthai-ros-driver`
lists 30 dependencies, all of them stock Jazzy plus the depthai family.

**Installed**: `apt-get install -y ros-jazzy-depthai-ros` succeeded in **37 s**,
pulling the whole family plus `depthai-filters 2.12.2`, `image-pipeline`,
`depth-image-proc`, `stereo-image-proc`, `image-transport-plugins`. Nothing was
resolved by hand.

### B.2 — the aarch64 Python wheel

`bench/16/logs/B-venv-depthai-v2.log`, `C-venv-depthai-v3-probe.log`.
Host venv `venv-dai2`, `uv venv --python 3.12` (CPython **3.12.14**, uv's own,
not the system 3.12.3), then `uv pip install "depthai==2.33.0.0"`.

- **Wheel**: `depthai-2.33.0.0-cp312-cp312-manylinux_2_28_aarch64.whl`,
  13.4 MiB, from PyPI. 2.33.0.0 is the newest 2.x on PyPI; aarch64
  `manylinux_2_28` wheels exist for cp39–cp314 at every recent 2.x.
- Installed in 3 s; **`depthai` is the only package in the venv** (no numpy).
- `depthai.__version__` = `2.33.0.0`; the extension is
  `depthai.cpython-312-aarch64-linux-gnu.so`.
- `__device_version__` = `6632d3a2dbdfbede61251ad5a448a8faa8dc18b9`.
- **`Device.getAllAvailableDevices()` → `[]`, cleanly** — exit 0, **stderr
  empty**, no XLink warning, no udev complaint. `getAllConnectedDevices()` → `[]`
  likewise.
- `hasattr(depthai, 'Platform')` = **False** — v2 has no platform enum, so it
  has no way to name RVC4. The OAK 4 is not addressable from this wheel.

### B.3 — device-less launch

`bench/16/logs/B-launch-deviceless.log`.
`timeout 60 ros2 launch depthai_ros_driver camera.launch.py`, no camera.

**Pass.** Clean composable-node load, then the expected device error:

```
[oak_container]: Load Library: /opt/ros/jazzy/lib/libdepthai_ros_driver.so
[oak_container]: Found class: rclcpp_components::NodeFactoryTemplate<depthai_ros_driver::Camera>
[oak_container]: Instantiate class: ...
[launch_ros.actions.load_composable_nodes]: Loaded node '/oak' in container '/oak_container'
[oak]: Starting camera.
[depthai] [warning] USB protocol not available - If running in a container, make sure that
  the following is set: "-v /dev/bus/usb:/dev/bus/usb --device-cgroup-rule='c 189:* rmw'"
[oak]: No ip/mxid specified, connecting to the next available device.
[ERROR] [oak]: Cannot find any device with given deviceInfo
```

No import error, no missing symbol, no `dlopen` failure. `librobot_state_publisher_node.so`
and `librectify.so` also loaded, and `/oak_state_publisher` and `/rectify_color_node`
came up. **Exit path: it spins.** The driver retries every ~4.05 s forever
(14 retries in the window); nothing exits on its own, so `timeout 60` killed it
and the exit code was **124**. A supervisor or a `--ros-args` timeout is the
base's problem to solve later, not a driver defect.

The USB warning is a container artefact and is the correct one to see: with a
real OAK-D Pro Wide the container must be given
`-v /dev/bus/usb:/dev/bus/usb --device-cgroup-rule='c 189:* rmw'`, and the host
needs the Luxonis udev rule (`/etc/udev/rules.d/80-movidius.rules`) — **that
step needs root on the host and was not taken**. The command Ryan would run is:

```
echo 'SUBSYSTEM=="usb", ATTRS{idVendor}=="03e7", MODE="0666"' \
  | sudo tee /etc/udev/rules.d/80-movidius.rules
sudo udevadm control --reload-rules && sudo udevadm trigger
```

---

## Part C: the OAK 4 path, DepthAI v3

### C.1 — the v3 aarch64 Python wheel

`bench/16/logs/C-venv-depthai-v3.log`, `C-venv-depthai-v3-probe.log`.
Host venv `venv-dai3`, same `uv venv --python 3.12`.

**aarch64 wheels for 3.x exist on PyPI proper — no Luxonis index is needed.**
PyPI's `depthai` stream is one project carrying both majors: 79 releases, latest
**3.10.0**. Every 3.x from `3.0.0rc2` on ships exactly two binary wheels, one of
them `manylinux_2_28_aarch64`, tagged for cp39–cp314 in a single file.

- **Wheel**:
  `depthai-3.10.0-cp39.cp310.cp311.cp312.cp313.cp314-cp39.cp310.cp311.cp312.cp313.cp314-manylinux_2_28_aarch64.whl`,
  **82,579,808 B**, resolved and installed by uv in 9 s.
- Pulls one dependency, `numpy<3.0.0` (got 2.5.3). v2 pulled none.
- `depthai.__version__` = **3.10.0**, `__build_datetime__` =
  `2026-09-01 23:41:41 +0000` — six days old at time of test.

**RVC4 support is reported, explicitly:**

```
Platform enum           = ['RVC2', 'RVC3', 'RVC4', 'name', 'value']
Platform.RVC4           = Platform.RVC4  (value 2)
XLinkPlatform RVC4      = XLinkPlatform.X_LINK_RVC4
__device_rvc4_version__ = 0.0.1+71b86d25a6d031b508784bd12d98b4623d613afa
__device_rvc3_version__ = 0.0.1+462021e2f146d868dfe59cdf9230c3b733bef115
__device_version__      = 40f5e0b83ee8148d5871e08a74521f05ee0760cd
__bootloader_version__  = 0.0.29
```

The RVC4 firmware blob ships **inside the wheel** — that is most of the 82 MB
against v2's 13 MB. Note `Platform.RVC2` is in the same enum: **the v3 stack
drives the OAK-D Pro Wide as well as the OAK 4.**

**`Device.getAllAvailableDevices()` → `[]`, cleanly** — exit 0, **stderr
empty**, no RVC4 discovery noise. `getAllConnectedDevices()` → `[]` likewise.

### C.2 — the driver, and a finding that changes the question

The brief's premise is that the v3 ROS 2 driver "was released for Kilted while
the plan runs Jazzy." **That is no longer true.** Luxonis ships the v3 driver for
Jazzy too, as a parallel `*-v3` package set, and it is on arm64 today.
`bench/16/logs/C-apt-v3-jazzy.log`, `C-apt-v3-jazzy-clean.log`.

`apt-cache search depthai` on noble/arm64 returns three complete families:
`ros-jazzy-depthai-*` (v2), **`ros-jazzy-depthai-*-v3`**, and
`ros-kilted-depthai-*`.

| package | candidate, `arm64` |
|---|---|
| **`ros-jazzy-depthai-ros-driver-v3`** | **3.2.1**-1noble.20260615.074949 |
| `ros-jazzy-depthai-ros-v3` | 3.2.1-1noble.20260615.092417 |
| `ros-jazzy-depthai-bridge-v3` | 3.2.1-1noble.20260614.073937 |
| `ros-jazzy-depthai-ros-msgs-v3` | 3.2.1-1noble.20260612.102845 |
| `ros-jazzy-depthai-descriptions-v3` | 3.2.1-1noble.20260614.092102 |
| **`ros-jazzy-depthai-v3`** (core) | **3.6.1**-2noble.20260514.121653 |
| `ros-kilted-depthai` (core) | 3.9.0-1noble.20260817.191235 |
| `ros-kilted-depthai-ros-driver` | 3.3.0-1noble.20260817.213243 |

This matches the repository: `luxonis/depthai-ros` has a **`v3_jazzy`** branch
whose `depthai_ros_driver/package.xml` reads `<version>3.3.0</version>` with
`<depend version_gte="3.7.1">depthai_v3</depend>`, and whose CMake project is
literally `depthai_ros_driver_v3` — a rename so the two majors can be installed
side by side under one distro.

`apt-get install -y ros-jazzy-depthai-ros-v3` into a **clean** Jazzy container
succeeded in **49 s**, eight packages, nothing resolved by hand.

**They cannot coexist with the v2 core.** Installing the v3 set into the Part B
container, which already had v2, failed. First error, verbatim:

```
dpkg: error processing archive
  /var/cache/apt/archives/ros-jazzy-depthai-v3_3.6.1-2noble.20260514.121653_arm64.deb (--unpack):
 trying to overwrite '/opt/ros/jazzy/include/depthai/build/version.hpp', which is also in
 package ros-jazzy-depthai 2.31.1-1noble.20260305.233843
dpkg-deb: error: paste subprocess was killed by signal (Broken pipe)
E: Sub-process /usr/bin/dpkg returned an error code (1)
```

The ROS-level packages rename cleanly; the **core** debs collide on a header
path and neither declares `Conflicts:`, so the failure is a half-unpacked state
(`iU` in `dpkg -l`), not a refusal. **One depthai core per rootfs.** Fine here —
the base runs one camera — but it means a single image cannot serve both a
v2 OAK-D and a v3 OAK 4 for a side-by-side comparison.

### C.3 — the source build against Jazzy

The brief asked for the **Kilted release branch** built from source against
Jazzy, so that was done regardless of the binary above.
`bench/16/logs/C-clone-depthai-ros.log`, `C-deps-install.log`, `C-rosdep.log`,
`C-colcon-build.log`, `C-colcon-test.log`, `bench/16/ws-manifest.txt`.

- **Branch `kilted`, commit `89333065b9b17a80698069240d40a2e640fddc45`**,
  2026-06-10T10:55:48+02:00, "Update maintainer and changelogs".
  Seven packages, all at `VERSION 3.3.0`. **No git submodules** (`git submodule
  status` is empty), and `underlay.repos` points only back at the project's own
  `ros-release` branch, so it carries no vendored depthai-core.
- **How the branch expects depthai-core v3**: not a submodule and not
  FetchContent — `depthai_bridge/CMakeLists.txt:17` is
  `find_package(depthai CONFIG REQUIRED)` and every package.xml carries
  `<depend version_gte="3.7.1">depthai</depend>`. It wants a *system* v3 core.
  Upstream's own `Dockerfile` satisfies that by `git clone --branch kilted
  https://github.com/luxonis/depthai-core.git` plus recursive submodules, then
  building it in the workspace — a large source build.
- **Dependency resolved by hand: exactly one.** Instead of the source clone, the
  core was taken from apt as **`ros-kilted-depthai 3.9.0-1noble.20260817.191235`
  (arm64)**, installed into the *Jazzy* container at `/opt/ros/kilted` (it is a
  plain C++ library; its only ROS dependency is `ros-kilted-ros-workspace`, and
  it was **never sourced as a distribution**), and exposed with
  `CMAKE_PREFIX_PATH=/opt/ros/kilted:$CMAKE_PREFIX_PATH`. `depthaiConfig.cmake`
  lands at `/opt/ros/kilted/lib/aarch64-linux-gnu/cmake/depthai/`;
  `depthaiConfigVersion.cmake` reports `PACKAGE_VERSION 3.9.0`, satisfying
  `version_gte="3.7.1"`. Install: **30 s**, mostly `libopencv-dev`.
- **Everything else came from `rosdep`, unattended**:
  `rosdep install --from-paths src --ignore-src -y --skip-keys depthai`,
  **35 s**, `#All required rosdeps installed successfully`. It resolved
  `ros-jazzy-{vision-msgs, cv-bridge, image-transport, backward-ros,
  camera-info-manager, foxglove-msgs, rviz-imu-plugin, depth-image-proc, xacro,
  ffmpeg-image-transport-msgs, camera-calibration, image-transport-plugins,
  image-pipeline, diagnostic-updater}` and `libboost-dev`. **`--skip-keys
  depthai` is load-bearing**: unskipped, rosdep resolves the key `depthai` to
  `ros-jazzy-depthai`, which is the **v2** core 2.31.1 and would both fail the
  version gate and collide as in C.2.

**It builds against Jazzy. `colcon build` exit code 0.**

```
colcon build --merge-install --parallel-workers 2 --executor sequential \
  --cmake-args -DCMAKE_BUILD_TYPE=RelWithDebInfo -DBUILD_TESTING=ON \
    -DTEST_DEPTHAI_ROS_DRIVER=OFF -DCMAKE_EXPORT_COMPILE_COMMANDS=ON \
    -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DBUILD_SHARED_LIBS=ON
# nice -n 19, MAKEFLAGS=-j6, CMAKE_PREFIX_PATH=/opt/ros/kilted:...
```

| package | time |
|---|---|
| `depthai_descriptions` | 0.61 s |
| `depthai_ros_msgs` | 8.34 s |
| `depthai_bridge` | 26.3 s |
| `depthai_filters` | 24.5 s |
| `depthai_examples` | 37.9 s |
| `depthai_ros_driver` | 2 min 28 s |
| `depthai-ros` (metapackage) | 0.74 s |
| **total** | **4 min 06 s** (wall 246 s) |

**Warnings vs errors: 0 errors, 12 warning lines** — 10
`[-Wdeprecated-declarations]`, 2 `[-Wunused-parameter]`. Every deprecation is
the *same* one, and it is the version skew: `dai::PointCloudData::setSparse()`,
declared deprecated at `/opt/ros/kilted/include/depthai/pipeline/datatype/PointCloudData.hpp:209`.

**Unit tests: `colcon test` exit 0, `colcon test-result --all` exit 1 —
51 tests, 0 errors, 5 failures, 0 skipped.** Only `depthai_bridge` has tests
(11 ctest targets); 10 pass, 1 fails, and inside it 4 of 5 gtest cases fail.
All four fail identically, at runtime, with:

```
C++ exception with description "PointCloudData::setSparse() is deprecated and removed.
Organization is now determined by width/height: set height=1 for sparse (N×1) or
height>1 for organized." thrown in the test body.
```

That is **not a Jazzy problem** — it is the June driver (3.3.0) against the
August core (3.9.0), which turned a deprecation into a throw between the two.
Pairing driver 3.3.0 with core 3.6.1/3.7.1 (what the branch asks for, and what
`ros-jazzy-depthai-v3` ships) would not hit it. It is a straight illustration of
the OAK 4 stack's maturity risk: the v3 API is still removing things.
`PointCloudConverterTest.TestDepthUnits` and all of the disparity, image, IMU,
detection, tracking, transform and grid-map converter tests pass.
`TEST_DEPTHAI_ROS_DRIVER=OFF` was used, so the driver's own
`test_vio.py` / `test_neural_depth.py` / `test_segmentation.py` launch tests were
**not** run — they need a device.

**The Kilted image was not needed and was not pulled.** The brief's fallback
("if it does not build against Jazzy, try once against `ros:kilted`") never
triggered. **The base does not have to run Kilted for this camera** — twice over:
the Kilted-branch source builds under Jazzy, and `ros-jazzy-depthai-ros-driver-v3`
is a Jazzy binary.

### C.4 — device-less launch, both v3 routes

`bench/16/logs/C-launch-deviceless-apt-v3.log`,
`C-launch-deviceless-source.log`. **The v3 launch file is `driver.launch.py`;
`camera.launch.py` is the v2 name and does not exist in v3.**

**Both pass.** apt route (`ros2 launch depthai_ros_driver_v3 driver.launch.py`):

```
[oak_container]: Load Library: /opt/ros/jazzy/lib/libdepthai_ros_driver_v3.so
[oak_container]: Found class: rclcpp_components::NodeFactoryTemplate<depthai_ros_driver::Driver>
[launch_ros.actions.load_composable_nodes]: Loaded node '/oak' in container '/oak_container'
[oak]: Starting driver.
[oak]: No ip/ID specified, connecting to the next available device.
[host] [error] Searched, but no actual device found by given DeviceInfo:
  DeviceInfo(name=, deviceId=, X_LINK_ANY_STATE, X_LINK_ANY_PROTOCOL,
             X_LINK_ANY_PLATFORM, X_LINK_SUCCESS)
[ERROR] [oak]: Cannot find any device with given deviceInfo
```

Source route (`/ws/install/lib/libdepthai_ros_driver.so`, the 3.3.0 build): the
same lines, same error, from the workspace overlay. Both retry forever —
**every ~21.3 s**, against v2's ~4.05 s, because v3's discovery sweeps
`X_LINK_ANY_PLATFORM` over RVC2, RVC3 and RVC4 transports — and both were killed
by `timeout 60`, **exit 124**. No import error, no symbol error, no crash.
Note `X_LINK_ANY_PLATFORM` in the error: the v3 driver looked for an RVC4 device
and correctly found nothing.

---

## Part D: the answer

**OAK-D Pro Wide (DepthAI v2).** Nothing to build. `ros-jazzy-depthai-ros`
**2.12.2** is a released arm64 binary on `packages.ros.org` pinning DepthAI core
**2.31.1**, and `apt-get install` put the whole family on this box in **37 s**
with zero hand-resolved dependencies. The `depthai` **2.33.0.0** aarch64
`manylinux_2_28` wheel installs from PyPI in three seconds, imports, and returns
an empty device list with a completely silent stderr. `ros2 launch
depthai_ros_driver camera.launch.py` loads `libdepthai_ros_driver.so`,
instantiates `depthai_ros_driver::Camera`, brings up `/oak`,
`/oak_state_publisher` and `/rectify_color_node`, and then says `Cannot find any
device with given deviceInfo` every 4 seconds — a clean load and an honest
device error, which is the pass. This is a mature, boring, binary-install path
on Jazzy/arm64 and it carries no build risk at all. What no amount of box time
can check: that the camera calibration loads and publishes sane
`camera_info`, that the stereo depth pipeline actually produces disparity at the
frame rate the base needs, USB3 enumeration and bandwidth through whatever hub
the hexapod ends up with, thermal behaviour of the Pro's IR projector, and the
one host step still owed — the `80-movidius.rules` udev file, which needs root
and was **not** installed.

**OAK 4 D Pro (DepthAI v3, RVC4).** Better than the brief assumed, and the
Kilted worry is stale. The `depthai` **3.10.0** aarch64 wheel is on PyPI proper
— no Luxonis index — installs in nine seconds, and reports RVC4 as a
first-class platform (`Platform.RVC4`, `XLinkPlatform.X_LINK_RVC4`,
`__device_rvc4_version__ 0.0.1+71b86d25`, the RVC4 firmware shipped inside the
82 MB wheel), with `getAllAvailableDevices()` empty and stderr silent. The ROS
driver reaches Jazzy two ways, and **both worked here**: the Kilted release
branch (`89333065b9b17a80698069240d40a2e640fddc45`, all packages 3.3.0) built
from source with colcon against Jazzy in **4 min 06 s**, exit 0, **zero errors**
and 12 warnings, needing exactly one dependency resolved by hand — depthai-core
v3, taken as the `ros-kilted-depthai 3.9.0` arm64 deb dropped at `/opt/ros/kilted`
and put on `CMAKE_PREFIX_PATH`, with `rosdep --skip-keys depthai` so it did not
grab the v2 core instead; and, simpler, **`ros-jazzy-depthai-ros-driver-v3`
3.2.1** with `ros-jazzy-depthai-v3` 3.6.1 is a released arm64 Jazzy binary that
installed in 49 s with nothing resolved by hand. Both launch device-lessly to
the same clean `Cannot find any device with given deviceInfo`, retrying every
21 s, having loaded `depthai_ros_driver::Driver` without an import or symbol
error. The maturity risk is real but now has a measurement attached to it: the
driver's own unit tests fail — 4 of 51, all `PointCloudConverterTest` —
because `PointCloudData::setSparse()` went from deprecated to *throwing* between
core 3.6/3.7 and core 3.9, i.e. the v3 API is still removing surface between
point releases and driver and core must be version-matched. Also unverifiable
here, beyond everything listed for the OAK-D: whether the on-camera RVC4 compute
— the actual reason to buy this camera — runs a useful model at a useful rate,
the neural-depth pipeline, and the `.superblob`/NN-archive toolchain; and the
driver source already warns that on RVC4 "Diagnostics not yet available",
"Segmentation is not supported yet", and the IMU converter "currently support
COPY method" only.

**For Ryan: both cameras' software is safe to order against today on this box's
Jazzy/arm64 — the OAK-D Pro Wide by plain `apt install` of the released v2
driver (2.12.2, and it needed nothing resolved by hand), and the OAK 4 D Pro by an equally plain `apt install` of
`ros-jazzy-depthai-ros-driver-v3`, so the "v3 is Kilted-only" objection is gone
and the decision can be made on the on-camera compute you actually want; what
the OAK 4 needs is that you pin the driver and core versions together (a v3
point release turned a deprecation into a thrown exception and broke four of the
driver's own unit tests here) and accept that diagnostics, segmentation and the
RVC4 model pipeline are still landing.**

---

## Acceptance, item by item

| the brief asks | result |
|---|---|
| **Parts A–C recorded with versions, digests, commits and build times.** | **Met.** Image `sha256:2589a8fb…` (arm64 `sha256:d849b620…`); Jazzy `ros-jazzy-ros-base 0.11.0-1noble.20260614.091815`; v2 driver 2.12.2 / core 2.31.1 / wheel 2.33.0.0; v3 wheel 3.10.0 / Jazzy binary driver 3.2.1 + core 3.6.1 / Kilted core deb 3.9.0; branch `kilted` commit `89333065b9b17a80698069240d40a2e640fddc45`; build 4 min 06 s total, per-package table in C.3; tests 51/0 errors/5 failures. |
| **Part D written.** | **Met** — a paragraph per camera and one sentence for Ryan. |
| **Nothing installed into the system; the container and the venvs are the only footprints, and `base/ros2_ws/` holds the workspace.** | **Met** — see footprint below. |
| Part A: image digest, `ros2 --version`, trivial `ros2 topic list` | Met, with the caveat that **`ros2 --version` is not a Jazzy command**; the verbatim error and the substitute identification are in Part A. |
| Part B: `apt-cache policy`, install, wheel + empty enumeration, device-less launch | Met. |
| Part C: v3 wheel + RVC4 indication, source build of the RVC4 branch, hand-resolved deps, build time, tests, device-less launch | Met, plus the unasked-for finding that a **Jazzy v3 binary exists**. |
| "if it does not build against Jazzy … try once against the Kilted image" | **Not triggered** — it built. `ros:kilted` was never pulled. |
| "record whether the base would have to run Kilted for this camera" | **No.** Recorded in C.3. |
| No sudo; no camera hardware | Met. Every enumeration returned `[]`. The one root step that exists (the udev rule) was **recorded, not run** — command in B.3. |

## Footprint

- **Images pulled: one.** `ros:jazzy-ros-base`, manifest-list digest
  `sha256:2589a8fba5257307857890173c069852c2abf913a0be7970f172478baecb09e4`,
  896 MB. No GPU attached to anything. `ros:kilted` was **not** pulled. No other
  image on the box was touched; `qwen3-tts-vc` kept running throughout.
- **Containers: three**, all from that digest, all still running and all
  disposable — `hexa16` (Part A + B, v2 stack, later the v2/v3 collision test),
  `hexa16c` (Part C source build, `/ws` = `base/ros2_ws`), `hexa16v3` (Part C
  clean Jazzy-v3 binary test). `docker rm -f hexa16 hexa16c hexa16v3` removes
  everything apt installed.
- **Venvs: two**, both under the session scratchpad, both `uv venv --python
  3.12` (CPython 3.12.14, uv-managed): `venv-dai2` (25 MB, `depthai 2.33.0.0`)
  and `venv-dai3` (261 MB, `depthai 3.10.0` + `numpy 2.5.3`).
- **Host untouched.** No `sudo`. `dpkg -l | grep -c depthai` on the host = **0**;
  `/opt/ros` **does not exist** on the host; `python3 -c "import depthai"` on the
  host is still `ModuleNotFoundError: No module named 'depthai'`. No udev rule
  written, no daemon config changed, no service touched. `brain.service`, the
  engine units, the robot, `brain/`, `mind/`, `bench/14` and `bench/15` were not
  read from or written to.
- **Disk**: this task's own footprint is about **3.6 GB** — `base/ros2_ws`
  2.4 GB (`src` 281 MB, `build` 1.5 GB, `install` 572 MB, `log` 2.7 MB), the
  image 896 MB, the two venvs 286 MB — plus the three containers' apt writes in
  their writable layers. `df -h /` went 632 GB free → 624 GB free across the run,
  but that is **not** a clean instrument here: the GPU and robot work was
  writing throughout. `build/`, `install/`, `log/` and
  `src/depthai-ros/` are gitignored by the new `base/ros2_ws/.gitignore`; the
  committed record of the sources is `bench/16/ws-manifest.txt` (URL, branch,
  commit, package list), not the 281 MB of source.
- Build artefacts were written by the container's uid 0 and `chown`ed back to
  1000:1000 **from inside the container**, so the mount needed no host root.

## Notes for the next session

- **`bench/16/logs/A-docker-pull-jazzy.log` was committed half-written.** The
  planning session's commit `ec45a10` swept it up at 00:29:4x, mid-`docker pull`,
  so HEAD holds a truncated copy and the working tree holds the complete one.
  Nothing was lost; the file just needs to go in with this task's commit. Worth
  a rule: `bench/NN/` for a task in flight is the worker's, and a planning-side
  `git add -A` will catch it.
- `ROS_LOCALHOST_ONLY` is deprecated in Jazzy and suppresses
  `ROS_AUTOMATIC_DISCOVERY_RANGE`. The base's launch environment should set
  `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST` (and `ROS_STATIC_PEERS`) only.
- Neither driver exits on a missing device; both retry forever. Whatever
  supervises the camera node on the base needs its own give-up policy.
- If the OAK 4 is chosen, the open question this task could not answer is the
  one that justifies it: what the RVC4 actually delivers per watt on-camera.
  That is a task for when the unit is in hand, and it wants a power measurement
  alongside it.
