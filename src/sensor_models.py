import numpy as np
import scipy.io as sio
import warnings

class BaseSensor:
    def read(self, ideal_force):
        raise NotImplementedError

class IdealSensor(BaseSensor):
    """Perfect MuJoCo physics sensor. No noise, infinite range."""
    def read(self, ideal_force):
        return ideal_force

class ModeledDataSensor(BaseSensor):
    """
    Sim2Real Sensor that dynamically builds its profile directly from 
    your real-world MATLAB database (.mat files).
    """
    def __init__(self, mat_file_path, channel_idx=0, poly_degree=3, noise=False):
        """
        Loads the .mat file, fits a transfer function, and extracts noise/saturation.
        - channel_idx: For sensors with multiple channels (like G1), pick which one to model.
        - poly_degree: How complex the Force->Reading curve should be (3 is usually good).
        """
        # 1. Load MATLAB data
        try:
            data = sio.loadmat(mat_file_path)
            # Flatten turns 2D column arrays (N, 1) into simple 1D lists (N,)
            forces = data['forces'].flatten()
            measurements = data['measurements']
            
            # Handle multi-channel sensors (The paper mentions some have 1680 channels!)
            if measurements.ndim > 1 and measurements.shape[1] > 1:
                measurements = measurements[:, channel_idx]
            else:
                measurements = measurements.flatten()
                
        except Exception as e:
            raise FileNotFoundError(f"Could not load or parse {mat_file_path}. Error: {e}")

        # 2. Extract physical saturation bounds
        self.min_val = np.min(measurements)
        self.max_val = np.max(measurements)
        
        # 3. Create Transfer Function (Curve Fitting Force -> Measurement)
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')  # <--- UPDATED: Just ignore everything for the next 2 lines
            coeffs = np.polyfit(forces, measurements, poly_degree)
            self.transfer_function = np.poly1d(coeffs)
            
        # 4. Calculate Real-World Noise 
        # (Standard deviation of the difference between the perfect curve and real data)
        predicted_measurements = self.transfer_function(forces)
        
        if noise:
            residuals = measurements - predicted_measurements
        else:
            residuals = 0

        self.noise_std = np.std(residuals)
        
        # print(f"Loaded {mat_file_path} | Noise STD: {self.noise_std:.2f} | Saturation: {self.max_val:.1f}")

    def read(self, ideal_force):
        # 1. Convert ideal physics force to raw sensor reading using the MATLAB equation
        reading = self.transfer_function(ideal_force)
        
        # 2. Add real-world Gaussian noise extracted from the .mat file
        reading += np.random.normal(0, self.noise_std)
        
        # 3. Apply physical saturation limits observed in the real sensor
        reading = np.clip(reading, self.min_val, self.max_val)
        
        return reading