import random
from src.xml_generator import generate_active_xml
from src.environment import PinchTaskEnv

ALL_SENSORS = [
    "tactile_left_tip", "tactile_right_tip",
    "torque_left_j1", "torque_left_j2",
    "torque_right_j1", "torque_right_j2"
]

def evaluate_layout(active_sensors):
    # 1. Generate XML
    xml_string = generate_active_xml('assets/pincer.xml', active_sensors)
    
    # 2. Initialize Environment
    env = PinchTaskEnv(xml_string, active_sensors)
    env.reset()
    
    total_fitness = 0.0
    
    # 3. Run the task (e.g., 500 timesteps of pinching)
    for _ in range(500):
        action = [1.0, 1.0, -1.0, -1.0] # Hardcoded pinch command
        obs, fitness = env.step(action)
        
        # We track the maximum fitness achieved during the grasp
        if fitness > total_fitness:
            total_fitness = fitness
            
    return total_fitness

if __name__ == "__main__":
    best_score = -999
    best_layout = []
    
    print("Running Optimization...")
    for trial in range(20):
        # Generate random genome
        config = [s for s in ALL_SENSORS if random.choice([True, False])]
        if not config: config = ["tactile_left_tip"] # Prevent empty
        
        score = evaluate_layout(config)
        print(f"Trial {trial} | Sensors: {len(config)} | Score: {score:.2f}")
        
        if score > best_score:
            best_score = score
            best_layout = config

    print(f"\n🏆 BEST LAYOUT: {best_layout} (Score: {best_score:.2f})")