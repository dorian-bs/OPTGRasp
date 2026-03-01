import numpy as np
import scipy.io as sio
import warnings
from scipy.interpolate import interp1d, UnivariateSpline
from scipy.signal import savgol_filter
from sklearn.isotonic import IsotonicRegression

class BaseSensor:
    def read(self, ideal_force):
        raise NotImplementedError

class IdealSensor(BaseSensor):
    """Perfect MuJoCo physics sensor. No noise, infinite range."""
    def read(self, ideal_force):
        return ideal_force
        
    def infer_force(self, reading):
        return reading

class ModeledDataSensor(BaseSensor):
    """
    Sim2Real Sensor model utilizing empirical MATLAB datasets.
    Supports Polynomial, Spline, Linear, and Isotonic Regression.
    """
    def __init__(self, mat_file_path, channel_idx=0, poly_degree=3, noise=False, method='isotonic', clean_data=True):
        """
        Args:
            mat_file_path (str): Path to empirical .mat data.
            channel_idx (int): Sensor channel index for multiplexed sensors.
            poly_degree (int): Degree of polynomial (used if method='poly').
            noise (bool): Inject empirical Gaussian noise into the readout.
            method (str): 'poly', 'interp', 'spline', or 'isotonic'.
            clean_data (bool): Apply Savitzky-Golay filtering to remove raw sensor jitter.
        """
        self.method = method
        self.noise_enabled = noise

        # 1. Load MATLAB data
        try:
            data = sio.loadmat(mat_file_path)
            forces = data['forces'].flatten()
            measurements = data['measurements']
            
            if measurements.ndim > 1 and measurements.shape[1] > 1:
                measurements = measurements[:, channel_idx]
            else:
                measurements = measurements.flatten()
                
        except Exception as e:
            raise FileNotFoundError(f"Failed to load {mat_file_path}. Error: {e}")

        # Extract empirical saturation bounds
        self.min_val = np.min(measurements)
        self.max_val = np.max(measurements)
        
        # ---------------------------------------------------------
        # 2. DATA CLEANING (Dynamic Savitzky-Golay Filter)
        # ---------------------------------------------------------
        if clean_data:
            # 1. Optimal Dynamic Window (Sub-linear scaling)
            dynamic_window = int(np.sqrt(len(measurements)))
            if dynamic_window % 2 == 0:
                dynamic_window += 1
                
            # Safety bound: Window must be at least 5, and smaller than the dataset
            dynamic_window = max(5, min(dynamic_window, len(measurements) - 1))
            if dynamic_window % 2 == 0: 
                dynamic_window += 1
                
            # 2. Fixed Polyorder: 3 (Cubic) prevents overcompensation/flattening
            poly_order = 3
            if dynamic_window <= poly_order:
                dynamic_window = poly_order + 2
                
            # 3. Apply Filter with 'nearest' to protect the flat baselines!
            measurements = savgol_filter(
                measurements, 
                window_length=dynamic_window, 
                polyorder=poly_order,
                mode='nearest'
            )
        # ---------------------------------------------------------
        # Sort data for interpolation requirements
        sort_idx = np.argsort(forces)
        forces_sorted = forces[sort_idx]
        measurements_sorted = measurements[sort_idx]
        
        forces_unique, unique_indices = np.unique(forces_sorted, return_index=True)
        measurements_unique = measurements_sorted[unique_indices]

        # ---------------------------------------------------------
        # 3. GENERATE THE TRANSFER FUNCTION
        # ---------------------------------------------------------
        if self.method == 'isotonic':
            # Isotonic Regression: Forces the curve to be strictly increasing.
            # out_of_bounds='clip' handles MuJoCo pushing harder than the training data.
            iso_reg = IsotonicRegression(out_of_bounds='clip')
            iso_reg.fit(forces_sorted, measurements_sorted)
            
            # Isotonic predict method acts as our transfer function
            self.transfer_function = iso_reg.predict
            
        elif self.method == 'poly':
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                coeffs = np.polyfit(forces, measurements, poly_degree)
                self.transfer_function = np.poly1d(coeffs)
                
        elif self.method == 'interp':
            self.transfer_function = interp1d(
                forces_unique, measurements_unique, 
                kind='linear', fill_value='extrapolate'
            )
            
        elif self.method == 'spline':
            self.transfer_function = UnivariateSpline(forces_unique, measurements_unique, s=None)
            
        else:
            raise ValueError(f"Unknown regression method: {method}.")
            
        # 4. Extract Empirical Noise Variance
        predicted_measurements = self.transfer_function(forces)
        if self.noise_enabled:
            residuals = measurements - predicted_measurements
            self.noise_std = np.std(residuals)
        else:
            self.noise_std = 0.0

        # ---------------------------------------------------------
        # 5. GENERATE THE INVERSE TRANSFER FUNCTION (ADC -> Force)
        # ---------------------------------------------------------
        # To reliably map from ADC back to Force, we must ensure the 
        # X-axis (measurements) is strictly increasing.
        sort_idx_inv = np.argsort(measurements_sorted)
        meas_sorted_inv = measurements_sorted[sort_idx_inv]
        forces_sorted_inv = forces_sorted[sort_idx_inv]
        
        meas_unique_inv, unique_indices_inv = np.unique(meas_sorted_inv, return_index=True)
        forces_unique_inv = forces_sorted_inv[unique_indices_inv]
        
        # Isotonic Regression is perfect here again to ensure monotonicity
        iso_inv = IsotonicRegression(out_of_bounds='clip')
        iso_inv.fit(meas_unique_inv, forces_unique_inv)
        self.inverse_transfer_function = iso_inv.predict

    def read(self, ideal_force):
        ideal_force = np.atleast_1d(ideal_force)
        reading = self.transfer_function(ideal_force)
        
        if self.noise_enabled:
            reading += np.random.normal(0, self.noise_std, size=reading.shape)
            
        reading = np.clip(reading, self.min_val, self.max_val)
        return reading[0] if len(reading) == 1 else reading
    
    def infer_force(self, reading):
        """Converts a noisy digital ADC reading back into an inferred physical force (Newtons)"""
        reading = np.atleast_1d(reading)
        inferred_f = self.inverse_transfer_function(reading)
        return float(inferred_f[0]) if len(inferred_f) == 1 else inferred_f