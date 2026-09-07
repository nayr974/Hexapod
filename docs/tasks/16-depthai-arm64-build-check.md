# Task 16: DepthAI driver build check on arm64, no camera

Ryan is choosing the base's depth camera between the OAK-D Pro Wide and
the OAK 4 D Pro. The OAK 4's on-camera compute is the argument for it on a
box whose GPU has no spare time; its risk is driver maturity, since
DepthAI v3 is a new API and its ROS 2 driver with RVC4 support was
released for Kilted while the plan runs Jazzy. This task answers what can
be answered without the camera: does each driver build, install and load
on this box's arm64 under Jazzy. Bounded to about an hour of box time, no
sudo, everything in a container or a venv. Run it next, between the
current work's parts, since Ryan is ordering on the answer.

Results go to `docs/results/16-depthai-arm64-build-check.md`. Logs under
`bench/16/`. Any workspace under `base/ros2_ws/`.

## Part A: ROS 2 Jazzy on this box

The official ROS 2 Jazzy image for arm64 in Docker through CDI (task 02
Part G's route), with `base/ros2_ws/` mounted. Record the image digest,
`ros2 --version`, and that a trivial `ros2 topic list` runs. If the GPU is
not needed, do not attach it.

## Part B: the OAK-D Pro path, DepthAI v2

1. `apt-cache policy ros-jazzy-depthai-ros` inside the container: whether
   an arm64 binary exists, its version, and the DepthAI core version it
   pins. Install it if it exists.
2. The `depthai` Python wheel for aarch64: install in a venv on the box,
   `import depthai`, version, `depthai.Device.getAllAvailableDevices()`
   returning an empty list cleanly.
3. Device-less launch of the ROS driver: `ros2 launch depthai_ros_driver
   camera.launch.py` with no device; the pass is a clean load followed by
   "no device found", not an import or symbol error. Record the log.

## Part C: the OAK 4 path, DepthAI v3

1. The DepthAI v3 Python wheel for aarch64: install in a separate venv,
   import, version, and whether it reports RVC4 support; device
   enumeration returns empty cleanly.
2. `depthai-ros` from the branch that carries RVC4 support (the Kilted
   release; record the commit), built from source with colcon against
   Jazzy in the container under `base/ros2_ws/`, with `depthai-core` v3 as
   its dependency however the branch expects it. Record every dependency
   that had to be resolved by hand, the build time, and the unit tests'
   result. If it does not build against Jazzy, record the first error
   verbatim and try once against the Kilted image; record whether the base
   would have to run Kilted for this camera.
3. Device-less launch as in Part B.

## Part D: the answer

One paragraph per camera: builds on arm64 under Jazzy yes or no, binary or
source, what it took, what the device-less launch said, and what remains
unverifiable without the unit (calibration, the depth pipeline, on-camera
models). One sentence for Ryan: which camera's software is safe to order
against today, and what the other needs.

## Acceptance

- Parts A to C recorded with versions, digests, commits and build times.
- Part D written.
- Nothing installed into the system; the container and the venvs are the
  only footprints, and `base/ros2_ws/` holds the workspace.

## Out of scope

Any camera hardware, ROS 2 nodes beyond the driver, nav2 and slam_toolbox,
and any engine or model change.
