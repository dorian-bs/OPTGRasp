import mujoco
import xml.etree.ElementTree as ET
import numpy as np
import random

# 1. Define all possible sensors in your "Super-Hull"
ALL_SENSORS = [
    "tactile_left_tip", "tactile_right_tip",
    "torque_left_j1", "torque_left_j2",
    "torque_right_j1", "torque_right_j2"
]

def generate_custom_xml(active_sensors):
    """
    Reads the base pincer.xml, deletes any sensors NOT in active_sensors,
    and returns the modified XML as a string.
    """
    tree = ET.parse('mymenagerie/pincer/pincer.xml')
    root = tree.getroot()
    
    # Find the <sensor> block in the XML
    sensor_block = root.find('sensor')
    
    if sensor_block is not None:
        # Look at every tag inside <sensor> (like <touch> or <torque>)
        for child in list(sensor_block):
            name = child.get('name')
            # If this sensor is NOT in our active list, delete it from the XML
            if name not in active_sensors:
                sensor_block.remove(child)
                
    # Convert back to string
    return ET.tostring(root, encoding='unicode')

def evaluate_configuration(active_sensors):
    """
    Runs the simulation headless (no GUI) and returns a fitness score.
    """
    # 1. Generate the custom XML string for this specific layout
    xml_string = generate_custom_xml(active_sensors)
    
    # 2. Load it directly into MuJoCo from memory (super fast!)
    model = mujoco.MjModel.from_xml_string(xml_string)
    data = mujoco.MjData(model)
    
    max_touch_force = 0.0
    
    # 3. Run the simulation for 500 steps (1 second of physics)
    for _ in range(500):
        # Command the pincer to close
        data.ctrl[0] = 0.32; data.ctrl[1] = 0.32
        data.ctrl[2] = -0.32; data.ctrl[3] = -0.32
        
        mujoco.mj_step(model, data)
        
        # 4. Check the data of our active sensors
        for sensor_name in active_sensors:
            if "tactile" in sensor_name:
                # Get the sensor ID and read its value
                sensor_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SENSOR, sensor_name)
                adr = model.sensor_adr[sensor_id]
                val = data.sensordata[adr]
                
                # Keep track of the hardest squeeze
                if val > max_touch_force:
                    max_touch_force = val

    # 5. FITNESS FUNCTION (The core of your thesis)
    # We want a high touch force (successful grasp), but sensors cost money/compute!
    # Let's say every sensor penalizes the score by 0.5 points.
    sensor_cost = len(active_sensors) * 0.5
    
    # If we didn't include any tactile sensors, we get 0 information about the grasp
    information_gain = max_touch_force 
    
    fitness = information_gain - sensor_cost
    return fitness, max_touch_force

# ==========================================
# THE OPTIMIZATION LOOP
# ==========================================
if __name__ == "__main__":
    print("Starting Optimization... Testing 10 random configurations.\n")
    
    best_score = -9999
    best_config = []
    
    for trial in range(1, 11):
        # 1. Generate a random configuration (flip a coin for each sensor)
        current_config = [s for s in ALL_SENSORS if random.choice([True, False])]
        
        # Ensure we don't test a completely empty robot
        if len(current_config) == 0:
            current_config = ["tactile_left_tip"]
            
        # 2. Evaluate it
        fitness, max_force = evaluate_configuration(current_config)
        
        print(f"Trial {trial}:")
        print(f"  Sensors used: {len(current_config)} ({current_config})")
        print(f"  Max Force: {max_force:.2f} N | FITNESS SCORE: {fitness:.2f}\n")
        
        # 3. Track the best
        if fitness > best_score:
            best_score = fitness
            best_config = current_config
            
    print("==========================================")
    print(f"🏆 OPTIMIZATION COMPLETE 🏆")
    print(f"Best Configuration: {best_config}")
    print(f"Winning Score: {best_score:.2f}")
    print("==========================================")