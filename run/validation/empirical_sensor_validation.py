"""Empirical replay validation application for modeled sensor response."""

import time

import mujoco
import numpy as np
import scipy.io as sio
from mujoco import viewer

from robot_grasp.plotting.sensor_validation import plot_empirical_validation
from robot_grasp.config.system.paths import ASSETS_DIR, DATA_DIR, PLOTS_DIR
from robot_grasp.robotics.sensing.models import ModeledDataSensor


def main() -> None:
    """Replay empirical force trajectories in simulation and compare measured outputs."""

    show_viewer = False
    xml_path = ASSETS_DIR / "validation/sensor_validation.xml"
    sensor = "sensor_N1_normal"
    sensor_data_file = f"{DATA_DIR}/sensor_data/{sensor}.mat"
    plot_save_path = f"{PLOTS_DIR}/validations/empirical_validation_{sensor}.png"

    if not xml_path.exists():
        raise FileNotFoundError(f"MuJoCo XML file not found: {xml_path}")

    sample_rate = 5.0
    time_step = 1.0 / sample_rate
    sensor_channel = 0

    print(f"Loading empirical data from {sensor_data_file}...")
    mat_data = sio.loadmat(sensor_data_file)

    real_forces = mat_data["forces"].flatten()
    real_measurements = mat_data["measurements"]
    if real_measurements.ndim > 1:
        real_measurements = real_measurements[:, sensor_channel]
    else:
        real_measurements = real_measurements.flatten()

    num_samples = len(real_forces)
    real_times = np.arange(0, num_samples) * time_step
    max_simulation_time = real_times[-1]

    modeled_sensor = ModeledDataSensor(sensor_data_file, channel_idx=sensor_channel, method="isotonic", clean_data=True)

    model = mujoco.MjModel.from_xml_path(str(xml_path))
    data = mujoco.MjData(model)
    sensor_adr = model.sensor_adr[mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SENSOR, "tactile_tip")]

    log_times, log_mujoco_forces, log_simulated_adc = [], [], []

    def simulation_step() -> None:
        sim_time = data.time
        target_force = np.interp(sim_time, real_times, real_forces)

        data.ctrl[0] = target_force
        mujoco.mj_step(model, data)

        ideal_mujoco_force = data.sensordata[sensor_adr]
        simulated_adc = modeled_sensor.read(ideal_mujoco_force)

        log_times.append(sim_time)
        log_mujoco_forces.append(ideal_mujoco_force)
        log_simulated_adc.append(simulated_adc)

    print(f"Starting empirical validation. Duration: {max_simulation_time:.1f}s | Viewer: {show_viewer}")
    if show_viewer:
        with viewer.launch_passive(model, data) as launched_viewer:
            launched_viewer.cam.azimuth, launched_viewer.cam.elevation, launched_viewer.cam.distance = 90, -20, 0.5
            launched_viewer.cam.lookat[:] = [0.1, 0, 0.05]
            while launched_viewer.is_running() and data.time < max_simulation_time:
                step_start = time.time()
                simulation_step()
                launched_viewer.sync()
                time.sleep(max(0, model.opt.timestep - (time.time() - step_start)))
    else:
        while data.time < max_simulation_time:
            simulation_step()

    print("Simulation complete. Generating validation graphs...")
    plot_empirical_validation(
        real_times,
        real_forces,
        log_times,
        log_mujoco_forces,
        real_measurements,
        log_simulated_adc,
        plot_save_path,
    )


if __name__ == "__main__":
    main()