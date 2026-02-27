import scipy.io as sio
import os

# 1. Ensure the output directory exists
os.makedirs('data', exist_ok=True)

# 2. Load the master database
print("Loading master database: Extracted.mat...")
file_path = 'Extracted.mat'

try:
    data = sio.loadmat(file_path, squeeze_me=True, struct_as_record=False)
except FileNotFoundError:
    print(f"Error: Could not find {file_path}. Please check the path!")
    exit()

sensors_extracted = 0

# 3. Loop through all variables in the MATLAB workspace
for key, val in data.items():
    # Ignore MATLAB built-in headers
    if key.startswith('__'):
        continue
        
    # Check if this variable is one of the 'Run_results' objects
    # It must have 'forces', 'measurements', and 'times' inside it
    if hasattr(val, 'forces') and hasattr(val, 'measurements') and hasattr(val, 'times'):
        print(f"Extracting data for sensor: {key}...")
        
        # Pull the arrays out of the MATLAB struct safely
        forces = getattr(val, 'forces', [])
        measurements = getattr(val, 'measurements', [])
        times = getattr(val, 'times', [])
        positions = getattr(val, 'positions', []) # Super useful for stiffness later!
        
        # 4. Save to a clean, MuJoCo-friendly .mat file!
        save_path = f'data/sensor_{key}.mat'
        sio.savemat(save_path, {
            'forces': forces,
            'measurements': measurements,
            'times': times,
            'positions': positions
        })
        print(f"  -> Saved {len(forces)} data points to {save_path}")
        sensors_extracted += 1

# --- Fallback just in case MATLAB hid them in the 'None' array ---
if 'None' in data and sensors_extracted == 0:
    print("\nSensors are hidden inside a MATLAB array under the 'None' key. Extracting...")
    # Loop through the array of objects
    for i, obj in enumerate(data['None']):
        if hasattr(obj, 'forces'):
            # If the name isn't available, name them sensor_0, sensor_1, etc.
            name = f"unknown_{i}" 
            
            sio.savemat(f'data/sensor_{name}.mat', {
                'forces': getattr(obj, 'forces', []),
                'measurements': getattr(obj, 'measurements', []),
                'times': getattr(obj, 'times', []),
                'positions': getattr(obj, 'positions', [])
            })
            print(f"  -> Saved to data/sensor_{name}.mat")
            sensors_extracted += 1

print(f"\nExtraction complete! Successfully generated {sensors_extracted} clean sensor files.")