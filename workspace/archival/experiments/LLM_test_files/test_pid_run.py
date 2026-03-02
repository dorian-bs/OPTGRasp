import numpy as np
from sim.config.settings import ROOT_DIR, ASSETS_DIR, DATA_DIR, CONFIG_DIR, PLOTS_DIR
from sim.utils.xml_generator import generate_active_xml
from sim.envs.pinch_env import PinchTaskEnv
from sim.control.controllers import PIDController
from sim.utils.sim_runner import TaskRunner
import time
import json

TEST_CONFIG = {"tactile_left_tip": "N1_normal", "tactile_right_tip": "N1_normal", "torque_left_j1": "ideal", "torque_right_j1": "ideal"}
FORCE_CONTROL_MAPPING = {"tactile_left_tip":  {"target_force": 1.5, "joints": [1, 2], "direction": 1.0}, "tactile_right_tip": {"target_force": 1.5, "joints": [3, 4], "direction": -1.0}}
a, b = 0.20, 0.20
z_down, z_up = -0.035, 0.10
keyframes = np.array([[0.0, 0.0, 0.0, 0.0, 0.0, 0.0], [1.0, z_down, 0.0, 0.0, 0.0, 0.0], [1.5, z_down, 0.0, 0.0, 0.0, 0.0], [2.5, z_down, -a, -b, a, b], [3.0, z_down, -a, -b, a, b], [4.5, z_up, -a, -b, a, b], [5.0, z_up, -a, -b, a, b], [6.0, z_down, -a, -b, a, b], [6.5, z_down, -a, -b, a, b], [7.0, z_down, 0.0, 0.0, 0.0, 0.0], [7.5, z_down, 0.0, 0.0, 0.0, 0.0], [8.5, 0.0, 0.0, 0.0, 0.0, 0.0]])
xml_string = generate_active_xml(f'{ASSETS_DIR}/pincer/lifting_pincer.xml', list(TEST_CONFIG.keys()))
env = PinchTaskEnv(xml_string, TEST_CONFIG)

with open('pid_cache.json', 'r') as f:
    gains = json.load(f)["best_gains"]

controllers = {
    s: PIDController(kp=gains[s]["kp"], ki=gains[s]["ki"], kd=gains[s]["kd"], setpoint=1.5)
    for s in ["tactile_left_tip", "tactile_right_tip"]
}

runner = TaskRunner(env=env, tf_times=keyframes[:, 0], tf_actions=keyframes[:, 1:], control_mapping=FORCE_CONTROL_MAPPING, control_rate=50.0, control_window=(2.0, 6.5))
log_data = runner.run(controllers, logging_enabled=True, viewer_obj=None)
print("PID FINISHED!!")
print("Max force left:", np.max(log_data['t_left']))
for t, f_l, out in zip(log_data['time'], log_data['t_left'], log_data['pid_total']):
    if 1.9 <= t <= 4.0:
        print(f"t={t:.2f}  f_left={f_l:.2f}  out={out:.4f}")
