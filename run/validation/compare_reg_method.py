"""Regression-method comparison application for sensor model calibration."""

import os

import mujoco
import numpy as np
import scipy.io as sio
from scipy.signal import savgol_filter
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import GridSearchCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import PolynomialFeatures

from robot_grasp.plotting.sensor_validation import plot_regression_comparison
from robot_grasp.config.system.paths import ASSETS_DIR, DATA_DIR, PLOTS_DIR
from robot_grasp.robotics.sensing.models import ModeledDataSensor


def main() -> None:
    """Compare multiple regression methods and export interactive validation plots."""

    xml_path = ASSETS_DIR / "validation/sensor_validation.xml"
    if not xml_path.exists():
        raise FileNotFoundError(f"MuJoCo XML file not found: {xml_path}")

    sensors_config = {
        "sensor_N1_normal": {"channel": 0},
        "sensor_Z1_normal": {"channel": 0},
        "sensor_G1_normal": {"channel": 0},
    }

    sample_rate = 20.0
    time_step = 1.0 / sample_rate
    max_poly_search_degree = 20

    for sensor_name, sensor_config in sensors_config.items():
        sensor_data_file = f"{DATA_DIR}/sensor_data/{sensor_name}.mat"
        plot_save_path = f"{PLOTS_DIR}/comparison_{sensor_name}.html"

        if not os.path.exists(sensor_data_file):
            continue

        print(f"\n{'=' * 40}\nEvaluating: {sensor_name}\n{'=' * 40}")
        mat_data = sio.loadmat(sensor_data_file)

        real_forces = mat_data["forces"].flatten()
        real_measurements = mat_data["measurements"]
        if real_measurements.ndim > 1:
            real_measurements = real_measurements[:, sensor_config["channel"]]
        else:
            real_measurements = real_measurements.flatten()

        num_samples = len(real_forces)
        real_times = np.arange(0, num_samples) * time_step
        max_simulation_time = real_times[-1]

        window_len = min(51, len(real_measurements) - 1)
        if window_len % 2 == 0:
            window_len += 1
        cleaned_measurements = savgol_filter(real_measurements, window_length=window_len, polyorder=3)

        print("Searching for optimal polynomial degree (5-Fold CV)...")
        poly_pipeline = make_pipeline(PolynomialFeatures(), LinearRegression())
        grid_search = GridSearchCV(
            poly_pipeline,
            {"polynomialfeatures__degree": np.arange(1, max_poly_search_degree + 1)},
            cv=5,
            scoring="neg_mean_squared_error",
        )
        grid_search.fit(real_forces.reshape(-1, 1), real_measurements)
        best_degree = grid_search.best_params_["polynomialfeatures__degree"]
        print(f"--> Optimal Polynomial Degree Selected: {best_degree}")

        models_to_compare = {
            f"Optimal (Poly-{best_degree})": {"method": "poly", "poly_degree": best_degree, "clean_data": True},
            "Smooth (Spline)": {"method": "spline", "poly_degree": None, "clean_data": False},
            "Linear (Interp)": {"method": "interp", "poly_degree": None, "clean_data": False},
            "Isotonic (Raw Data)": {"method": "isotonic", "poly_degree": None, "clean_data": False},
            "Isotonic (Cleaned Data)": {"method": "isotonic", "poly_degree": None, "clean_data": True},
        }

        sensor_models = {
            label: ModeledDataSensor(sensor_data_file, channel_idx=sensor_config["channel"], **config)
            for label, config in models_to_compare.items()
        }

        model = mujoco.MjModel.from_xml_path(str(xml_path))
        data = mujoco.MjData(model)
        sensor_adr = model.sensor_adr[mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SENSOR, "tactile_tip")]

        log_times, log_mujoco_forces = [], []

        print(f"Running physics simulation for {max_simulation_time:.1f}s...")
        while data.time < max_simulation_time:
            sim_time = data.time
            data.ctrl[0] = np.interp(sim_time, real_times, real_forces)
            mujoco.mj_step(model, data)
            log_times.append(sim_time)
            log_mujoco_forces.append(data.sensordata[sensor_adr])

        model_outputs = {
            label: [sensor_model.read(force_value) for force_value in log_mujoco_forces]
            for label, sensor_model in sensor_models.items()
        }

        print(f"Generating interactive Plotly graph: {plot_save_path}")
        plot_regression_comparison(
            sensor_name,
            sensor_config["channel"],
            real_times,
            real_forces,
            log_times,
            log_mujoco_forces,
            real_measurements,
            cleaned_measurements,
            model_outputs,
            plot_save_path,
        )


if __name__ == "__main__":
    main()