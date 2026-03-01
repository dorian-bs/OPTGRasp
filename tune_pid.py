import numpy as np
import time
from benchmark_lift_PID import simulation_loop, env, FORCE_CONTROL_MAPPING, pid_controllers
import benchmark_lift_PID
benchmark_lift_PID.SHOW_VIEWER = False

def test_single(kp, ki, kd):
    env.reset()
    benchmark_lift_PID.history_pid_error.clear()
    benchmark_lift_PID.history_time.clear()
    
    for sensor_name in FORCE_CONTROL_MAPPING:
        if sensor_name in pid_controllers:
            pid_controllers[sensor_name].kp = kp
            pid_controllers[sensor_name].ki = ki
            pid_controllers[sensor_name].kd = kd
            pid_controllers[sensor_name].integral = 0.0
            pid_controllers[sensor_name].prev_error = 0.0
            
    simulation_loop(viewer_obj=None)
    errors = [abs(err) for t, err in zip(benchmark_lift_PID.history_time, benchmark_lift_PID.history_pid_error) if 3.0 <= t <= 5.5]
    print(f"P={kp:.6f} I={ki:.6f} D={kd:.6f} -> Avg Err={np.mean(errors):.2f}, Max Err={np.max(errors):.2f}")

test_single(0.0001, 0.0, 0.0)
test_single(0.00005, 0.0005, 0.0)
test_single(0.00005, 0.0005, 0.0001)
test_single(0.0001, 0.001, 0.0005)
test_single(0.0003, 0.0005, 0.0005)
test_single(0.00008, 0.0003, 0.0001)
