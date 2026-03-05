import os
import time
import numpy as np
import scipy.io as sio
import mujoco

from robot_grasp.config.settings import ROOT_DIR, ASSETS_DIR, DATA_DIR, CONFIG_DIR, PLOTS_DIR

from scipy.signal import savgol_filter
from sklearn.preprocessing import PolynomialFeatures
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import make_pipeline
from sklearn.model_selection import GridSearchCV

from robot_grasp.sensors.models import ModeledDataSensor
from robot_grasp.validation.plotting.sensor_validation import plot_regression_comparison

# --- 1. CONFIGURATION ---
XML_PATH = ASSETS_DIR / 'validation/sensor_validation.xml'

if not XML_PATH.exists():
    raise FileNotFoundError(f"MuJoCo XML file not found: {XML_PATH}")

SENSORS_CONFIG = {
    'sensor_N1_normal': {'channel': 0},
    'sensor_Z1_normal': {'channel': 0}, 
    'sensor_G1_normal': {'channel': 0}
}

SAMPLE_RATE = 20.0  # Hz
TIME_STEP = 1.0 / SAMPLE_RATE
MAX_POLY_SEARCH_DEGREE = 20  

for sensor_name, sensor_config in SENSORS_CONFIG.items():
    sensor_data_file = f'{DATA_DIR}/sensor_data/{sensor_name}.mat'
    plot_save_path = f'{PLOTS_DIR}/comparison_{sensor_name}.html' 
    
    if not os.path.exists(sensor_data_file):
        continue

    # --- 2. DATA INITIALIZATION ---
    print(f"\n{'='*40}\nEvaluating: {sensor_name}\n{'='*40}")
    mat_data = sio.loadmat(sensor_data_file)
    
    real_forces = mat_data['forces'].flatten()
    real_measurements = mat_data['measurements']
    if real_measurements.ndim > 1:
        real_measurements = real_measurements[:, sensor_config['channel']]
    else:
        real_measurements = real_measurements.flatten()

    num_samples = len(real_forces)
    real_times = np.arange(0, num_samples) * TIME_STEP
    max_simulation_time = real_times[-1]

    window_len = min(51, len(real_measurements) - 1)
    if window_len % 2 == 0: window_len += 1
    cleaned_measurements = savgol_filter(real_measurements, window_length=window_len, polyorder=3)

    # --- 3. OPTIMAL POLYNOMIAL SEARCH ---
    print("Searching for optimal polynomial degree (5-Fold CV)...")
    poly_pipeline = make_pipeline(PolynomialFeatures(), LinearRegression())
    grid_search = GridSearchCV(poly_pipeline, {'polynomialfeatures__degree': np.arange(1, MAX_POLY_SEARCH_DEGREE + 1)}, cv=5, scoring='neg_mean_squared_error')
    grid_search.fit(real_forces.reshape(-1, 1), real_measurements)
    best_degree = grid_search.best_params_['polynomialfeatures__degree']
    print(f"--> Optimal Polynomial Degree Selected: {best_degree}")

    models_to_compare = {
        f'Optimal (Poly-{best_degree})': {'method': 'poly', 'poly_degree': best_degree, 'clean_data': True},
        'Smooth (Spline)':               {'method': 'spline', 'poly_degree': None, 'clean_data': False},
        'Linear (Interp)':               {'method': 'interp', 'poly_degree': None, 'clean_data': False},
        'Isotonic (Raw Data)':           {'method': 'isotonic', 'poly_degree': None, 'clean_data': False},
        'Isotonic (Cleaned Data)':       {'method': 'isotonic', 'poly_degree': None, 'clean_data': True}
    }

    sensor_models = {label: ModeledDataSensor(sensor_data_file, channel_idx=sensor_config['channel'], **config) 
                     for label, config in models_to_compare.items()}

    # --- 4. MUJOCO SETUP & SIMULATION LOOP ---
    model = mujoco.MjModel.from_xml_path(str(XML_PATH))
    data = mujoco.MjData(model)
    sensor_adr = model.sensor_adr[mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SENSOR, "tactile_tip")]

    log_times, log_mujoco_forces = [], []

    print(f"Running physics simulation for {max_simulation_time:.1f}s...")
    while data.time < max_simulation_time:
        t = data.time
        data.ctrl[0] = np.interp(t, real_times, real_forces)
        mujoco.mj_step(model, data)
        log_times.append(t)
        log_mujoco_forces.append(data.sensordata[sensor_adr])

    model_outputs = {label: [s_model.read(f) for f in log_mujoco_forces] for label, s_model in sensor_models.items()}

    # --- 5. VISUALIZATION ---
    print(f"Generating interactive Plotly graph: {plot_save_path}")
    plot_regression_comparison(sensor_name, sensor_config['channel'], real_times, real_forces, log_times, 
                               log_mujoco_forces, real_measurements, cleaned_measurements, model_outputs, plot_save_path)