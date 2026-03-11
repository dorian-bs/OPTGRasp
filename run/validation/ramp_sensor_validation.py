"""Ramp-profile validation application for modeled sensor response."""

import time

import mujoco
from mujoco import viewer

from robot_grasp.plotting.sensor_validation import plot_ramp_validation
from robot_grasp.config.system.paths import ASSETS_DIR, DATA_DIR, PLOTS_DIR
from robot_grasp.robotics.sensing.models import ModeledDataSensor


def main() -> None:
    """Run a ramp-force simulation and generate validation plots."""

    show_viewer = False
    xml_path = ASSETS_DIR / "validation/sensor_validation.xml"
    sensor = "sensor_N1_normal"
    sensor_data_file = f"{DATA_DIR}/sensor_data/{sensor}.mat"
    plot_save_path = f"{PLOTS_DIR}/validations/ramp_validation_{sensor}.png"

    if not xml_path.exists():
        raise FileNotFoundError(f"MuJoCo XML file not found: {xml_path}")

    max_simulation_time = 6.0
    log_interval = 0.05
    sensor_channel = 0

    print(f"Initializing Sim2Real digital twin from {sensor_data_file}...")
    modeled_sensor = ModeledDataSensor(sensor_data_file, channel_idx=sensor_channel, method="isotonic", clean_data=False, noise=False)

    model = mujoco.MjModel.from_xml_path(str(xml_path))
    data = mujoco.MjData(model)
    sensor_adr = model.sensor_adr[mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SENSOR, "tactile_tip")]

    history_time, history_cmd_force, history_ideal_force, history_adc = [], [], [], []
    last_log_time = 0.0

    def simulation_step() -> None:
        nonlocal last_log_time
        sim_time = data.time
        if sim_time < 1.0:
            command = 0.5
        elif sim_time < 4.0:
            command = 0.5 + (2.0 * (sim_time - 1.0))
        elif sim_time < 5.0:
            command = 6.5
        else:
            command = 0.0

        data.ctrl[0] = command
        mujoco.mj_step(model, data)

        ideal_force = data.sensordata[sensor_adr]
        simulated_adc = modeled_sensor.read(ideal_force)

        if sim_time - last_log_time >= log_interval:
            last_log_time = sim_time
            history_time.append(sim_time)
            history_cmd_force.append(abs(command))
            history_ideal_force.append(ideal_force)
            history_adc.append(simulated_adc)

    print(f"Starting ramp profile validation. Duration: {max_simulation_time:.1f}s | Viewer: {show_viewer}")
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
    plot_ramp_validation(history_time, history_cmd_force, history_ideal_force, history_adc, plot_save_path)


if __name__ == "__main__":
    main()