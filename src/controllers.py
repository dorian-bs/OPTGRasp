import numpy as np

class PIDController:
    """
    A standard PID controller with integral anti-windup clamping,
    output saturation (position limits), and slew-rate limiting (velocity limits).
    Used for realistic Admittance/Hybrid Force-Position control.
    """
    def __init__(self, kp, ki, kd, setpoint, 
                 output_limit=0.5,     # Maximum total position offset allowed (radians)
                 max_velocity=2.0):    # Maximum change in position per second (rad/s)
        self.kp = kp
        self.ki = ki
        self.kd = kd
        self.setpoint = setpoint
        
        # Real-world constraints
        self.output_limit = output_limit
        self.max_velocity = max_velocity
        
        self.integral = 0.0
        self.prev_error = 0.0
        
        # Track components for logging
        self.last_p = 0.0
        self.last_i = 0.0
        self.last_d = 0.0
        self.last_error = 0.0
        self.last_output = 0.0

    def update(self, measurement, dt):
        if dt <= 0.0:
            return self.last_output
            
        error = self.setpoint - measurement
        
        # 1. Proportional
        p = self.kp * error
        
        # 2. Integral (with anti-windup clamping based on our output limits)
        # We clamp the integral so it can't wind up past what the motor can physically achieve
        self.integral += error * dt
        self.integral = np.clip(self.integral, -self.output_limit, self.output_limit)
        i = self.ki * self.integral
        
        # 3. Derivative (Filtered slightly by dt to prevent massive noise spikes)
        d = self.kd * ((error - self.prev_error) / dt)
        self.prev_error = error
        
        # 4. Calculate raw desired output
        desired_output = p + i + d
        
        # ==========================================
        # 5. APPLY REAL-WORLD CONSTRAINTS
        # ==========================================
        
        # Constraint A: Slew-Rate Limiting (Velocity Limit)
        # The motor cannot instantly jump to the desired output. It must move over time.
        max_change = self.max_velocity * dt
        desired_change = desired_output - self.last_output
        
        # Clip the change so it doesn't exceed what the motor can physically do in 'dt' seconds
        actual_change = np.clip(desired_change, -max_change, max_change)
        output = self.last_output + actual_change
        
        # Constraint B: Output Saturation (Position Limit)
        # The PID shouldn't command the motor to bend 90 degrees just to fix a tiny force error.
        output = np.clip(output, -self.output_limit, self.output_limit)
        
        # ==========================================
        
        # Update logging components
        self.last_p = p
        self.last_i = i
        self.last_d = d
        self.last_error = error
        self.last_output = output
        
        return self.last_output