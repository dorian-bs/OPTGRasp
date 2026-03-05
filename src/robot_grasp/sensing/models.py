"""Sensor abstractions and empirical Sim2Real transfer models."""

import numpy as np
import scipy.io as sio
import warnings
from scipy.interpolate import interp1d, UnivariateSpline
from scipy.signal import savgol_filter
from sklearn.isotonic import IsotonicRegression



class BaseSensor:
    """Base sensor interface used by runtime sensing pipelines."""

    def read(self, ideal_force):
        """Convert ideal physical input to sensor-space reading."""

        raise NotImplementedError
        
    def infer_force(self, reading):
        """Infers the physical force (Newtons) from a simulated sensor reading (ADC)."""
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
    def __init__(self, mat_file_path, channel_idx=0, poly_degree=3, noise=False, method='isotonic', clean_data=True, saturate_limits=True):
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
        self.saturate_limits = bool(saturate_limits)
        self.force_deadzone = 0.02

        # 1. Load MATLAB data
        try:
            data = sio.loadmat(mat_file_path)
            forces = data['forces'].flatten()
            measurements = data['measurements']

            try:
                requested_channel_idx = int(channel_idx)
            except (TypeError, ValueError):
                requested_channel_idx = 0

            if measurements.ndim > 1 and measurements.shape[1] > 1:
                max_channel_idx = int(measurements.shape[1] - 1)
                safe_channel_idx = int(np.clip(requested_channel_idx, 0, max_channel_idx))
                if safe_channel_idx != requested_channel_idx:
                    warnings.warn(
                        (
                            f"Requested channel {requested_channel_idx} is out of range for "
                            f"'{mat_file_path}' (available: 0..{max_channel_idx}). "
                            f"Using channel {safe_channel_idx} instead."
                        ),
                        RuntimeWarning,
                    )
                measurements = measurements[:, safe_channel_idx]
                self.channel_idx = safe_channel_idx
            else:
                if requested_channel_idx != 0:
                    warnings.warn(
                        (
                            f"Requested channel {requested_channel_idx} for '{mat_file_path}', "
                            "but dataset is single-channel. Using channel 0 instead."
                        ),
                        RuntimeWarning,
                    )
                measurements = measurements.flatten()
                self.channel_idx = 0
                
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
            out_of_bounds = 'clip' if self.saturate_limits else 'nan'
            iso_reg = IsotonicRegression(out_of_bounds=out_of_bounds)
            iso_reg.fit(forces_sorted, measurements_sorted)

            if self.saturate_limits:
                self.transfer_function = iso_reg.predict
            else:
                x_thr = np.asarray(getattr(iso_reg, "X_thresholds_", []), dtype=np.float64)
                y_thr = np.asarray(getattr(iso_reg, "y_thresholds_", []), dtype=np.float64)

                def _iso_predict_extrap(values):
                    x = np.asarray(values, dtype=np.float64)
                    if x_thr.size < 2 or y_thr.size < 2:
                        return iso_reg.predict(x)

                    y = np.interp(x, x_thr, y_thr)

                    left_mask = x < float(x_thr[0])
                    if np.any(left_mask):
                        left_den = float(x_thr[1] - x_thr[0])
                        left_slope = 0.0 if abs(left_den) <= 1e-12 else float((y_thr[1] - y_thr[0]) / left_den)
                        y[left_mask] = float(y_thr[0]) + (x[left_mask] - float(x_thr[0])) * left_slope

                    right_mask = x > float(x_thr[-1])
                    if np.any(right_mask):
                        right_den = float(x_thr[-1] - x_thr[-2])
                        right_slope = 0.0 if abs(right_den) <= 1e-12 else float((y_thr[-1] - y_thr[-2]) / right_den)
                        y[right_mask] = float(y_thr[-1]) + (x[right_mask] - float(x_thr[-1])) * right_slope

                    return y

                self.transfer_function = _iso_predict_extrap
            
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
        # 5. GENERATE INVERSE TRANSFER FUNCTION (ADC -> Force)
        # ---------------------------------------------------------
        # Sort by measurements to create a mapping from ADC back to Force
        sort_meas_idx = np.argsort(measurements)
        meas_sorted_inv = measurements[sort_meas_idx]
        forces_sorted_inv = forces[sort_meas_idx]
        
        # Ensure uniqueness for interpolation
        meas_unique_inv, unique_inv_indices = np.unique(meas_sorted_inv, return_index=True)
        forces_unique_inv = forces_sorted_inv[unique_inv_indices]
        
        self.inverse_transfer_function = interp1d(
            meas_unique_inv,
            forces_unique_inv,
            kind='linear',
            bounds_error=False,
            fill_value=(forces_unique_inv[0], forces_unique_inv[-1]) if self.saturate_limits else 'extrapolate',
        )

        # ---------------------------------------------------------
        # 6. ZERO-FORCE CALIBRATION (ADC baseline -> 0 N)
        # ---------------------------------------------------------
        # Real sensors often have a non-zero baseline ADC value at no contact.
        # Without calibration, inverse mapping can report a residual positive force,
        # preventing finger release/opening in closed-loop control.
        try:
            zero_adc = float(np.asarray(self.transfer_function(np.array([0.0]))).reshape(-1)[0])
        except Exception:
            zero_adc = float(self.min_val)

        if self.saturate_limits:
            self.zero_adc = float(np.clip(zero_adc, self.min_val, self.max_val))
        else:
            self.zero_adc = float(zero_adc)

        try:
            baseline_force = float(self.inverse_transfer_function(self.zero_adc))
        except Exception:
            baseline_force = 0.0
        self.force_offset = baseline_force

    def read(self, ideal_force):
        """Project ideal force value(s) into modeled sensor reading domain."""

        ideal_force = np.atleast_1d(ideal_force)
        reading = self.transfer_function(ideal_force)
        
        if self.noise_enabled:
            reading += np.random.normal(0, self.noise_std, size=reading.shape)

        if self.saturate_limits:
            reading = np.clip(reading, self.min_val, self.max_val)
        return reading[0] if len(reading) == 1 else reading
    
    def infer_force(self, reading):
        """Converts a raw ADC reading back into an estimated physical force in Newtons."""
        reading_val = float(np.asarray(reading).reshape(-1)[0])
        inferred = float(self.inverse_transfer_function(reading_val)) - self.force_offset

        # Dead-zone around zero to avoid sticky residual contact estimates.
        if inferred <= self.force_deadzone:
            return 0.0
        return inferred