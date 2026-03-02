import os
import math
import torch
import torch.nn as nn
import torch.optim as optim
from torch.distributions import Normal

class MPCTuningNet(nn.Module):
    """
    A PyTorch Neural Network mapping physical environment "contexts" 
    to optimal MPC hyperparameters. It predicts a probabilistic distribution 
    over the parameters to be used for Deep Reinforcement Learning.
    """
    def __init__(self, input_dim=3, hidden_dim=64, output_dim=4):
        super().__init__()
        # Context input could be physical parameters: [target_force, block_mass, friction_coefficient]
        self.net = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.ReLU(),
            nn.LayerNorm(hidden_dim),
            nn.Linear(hidden_dim, hidden_dim),
            nn.ReLU(),
            nn.LayerNorm(hidden_dim)
        )
        
        # Two heads predicting the Normal distribution configuration
        self.mean_head = nn.Linear(hidden_dim, output_dim)
        self.log_std_head = nn.Linear(hidden_dim, output_dim)

        # Physically plausible bounds for the robust MPC tracking parameters
        self.param_bounds = {
            "Q":   (1.0, 500.0), # Penalty on state tracking
            "R":   (0.01, 10.0), # Penalty on input slew rate
            "L_f": (0.01, 1.0),  # Extended State observer gain 
            "L_d": (0.01, 1.0)   # Disturbance Observer gain
        }
        
    def forward(self, x):
        feat = self.net(x)
        mean = self.mean_head(feat)
        
        # Clamp std deviations so the model doesn't collapse to 0 exploration prematurely, 
        # nor explode in a diverging loss
        log_std = self.log_std_head(feat)
        log_std = torch.clamp(log_std, min=-5, max=1) 
        
        return mean, log_std

    def sample_params(self, x):
        """Samples MPC parameters dynamically for environment exploration and scores its probability."""
        mean, log_std = self.forward(x)
        std = log_std.exp()
        
        dist = Normal(mean, std)
        action = dist.sample()
        
        # Sum log probabilities of the Gaussian components
        log_prob = dist.log_prob(action).sum(dim=-1)
        entropy = dist.entropy().sum(dim=-1)
        
        # Constrain unconstrained sampled actions to physical limits via Sigmoid
        actions_sigmoid = torch.sigmoid(action)
        
        params = {}
        for i, (key, (low, high)) in enumerate(self.param_bounds.items()):
            val = low + (high - low) * actions_sigmoid[..., i]
            params[key] = val.item() if x.ndim == 1 else val
            
        return params, log_prob, entropy


class MPCTunerRL:
    """
    A Reinforcement Learning based Optimizer acting as Meta-Learning layer. 
    It leverages Vanilla Policy Gradients (REINFORCE) to optimize parameter 
    trajectories given a physical simulator callback.
    """
    def __init__(
        self,
        input_dim=3,
        lr=5e-3,
        device="cpu",
        qr_reg_weight=0.08,
        obs_reg_weight=0.02,
        entropy_coef=0.01,
    ):
        self.device = torch.device(device)
        self.net = MPCTuningNet(input_dim=input_dim).to(self.device)
        self.optimizer = optim.Adam(self.net.parameters(), lr=lr)
        self.qr_reg_weight = qr_reg_weight
        self.obs_reg_weight = obs_reg_weight
        self.entropy_coef = entropy_coef

    @staticmethod
    def _edge_penalty(value, low, high):
        """0 near the center of bounds, 1 near extremes."""
        norm = (float(value) - float(low)) / max(float(high - low), 1e-12)
        norm = min(max(norm, 0.0), 1.0)
        return 4.0 * (norm - 0.5) ** 2
        
    def train_step(self, context_vector, eval_callback, n_samples=4, baseline=None):
        """
        Runs one iteration of gradient descent by sampling environments paths.
        Minimizes Mean Squared Error by maximizing Negative Realized MSE.
        """
        self.net.train()
        context_tensor = torch.tensor(context_vector, dtype=torch.float32).to(self.device)
        
        log_probs = []
        entropies = []
        losses = []
        sampled_params = []
        
        # Simulate different parameters based on current network configuration
        for _ in range(n_samples):
            params, log_prob, entropy = self.net.sample_params(context_tensor)
            
            # Execute physical simulation to evaluate MPC Tracking
            # 'mse' measures tracking deviation. (Lower is better)
            mse = float(eval_callback(params))
            if not math.isfinite(mse):
                mse = 1e6

            q_low, q_high = self.net.param_bounds["Q"]
            r_low, r_high = self.net.param_bounds["R"]
            lf_low, lf_high = self.net.param_bounds["L_f"]
            ld_low, ld_high = self.net.param_bounds["L_d"]

            penalty_qr = self._edge_penalty(params["Q"], q_low, q_high) + self._edge_penalty(params["R"], r_low, r_high)
            penalty_obs = self._edge_penalty(params["L_f"], lf_low, lf_high) + self._edge_penalty(params["L_d"], ld_low, ld_high)
            shaped_loss = mse + (self.qr_reg_weight * penalty_qr) + (self.obs_reg_weight * penalty_obs)
            
            log_probs.append(log_prob)
            entropies.append(entropy)
            losses.append(shaped_loss)
            sampled_params.append(params)
        
        losses = torch.tensor(losses, dtype=torch.float32).to(self.device)
        
        # REINFORCE: Maximize expected reward based on negative loss (MSE -> neg MSE)
        rewards = -losses
        
        if baseline is None:
            baseline_reward = rewards.mean()
        else:
            # `baseline` is passed as historical loss (MSE), convert to reward space.
            baseline_reward = torch.tensor(-float(baseline), dtype=torch.float32, device=self.device)
        
        advantages = rewards - baseline_reward
        
        advantages_std = advantages.std(unbiased=False)
        if torch.isfinite(advantages_std) and advantages_std > 1e-8:
            advantages = advantages / (advantages_std + 1e-8)
        advantages = torch.clamp(advantages, -5.0, 5.0)
            
        # PPO/REINFORCE surrogate objective
        pg_loss = []
        for log_prob, advantage in zip(log_probs, advantages):
            pg_loss.append(-log_prob * advantage)
            
        entropy_bonus = torch.stack(entropies).mean()
        loss = torch.stack(pg_loss).mean() - (self.entropy_coef * entropy_bonus)
        
        self.optimizer.zero_grad()
        loss.backward()
        
        # Prevent unstable gradients ruining the weights 
        torch.nn.utils.clip_grad_norm_(self.net.parameters(), max_norm=1.0)
        self.optimizer.step()

        best_idx = int(torch.argmin(losses).item())
        best_sampled_params = sampled_params[best_idx]
        
        return losses.mean().item(), best_sampled_params
        
    def get_best_params(self, context_vector):
        """Gets deterministic parameters directly from the mean without probabilistic exploration"""
        self.net.eval()
        with torch.no_grad():
            context_tensor = torch.tensor(context_vector, dtype=torch.float32).to(self.device)
            mean, _ = self.net(context_tensor)
            
            actions_sigmoid = torch.sigmoid(mean)
            params = {}
            for i, (key, (low, high)) in enumerate(self.net.param_bounds.items()):
                val = low + (high - low) * actions_sigmoid[..., i]
                params[key] = val.item()
                
        return params
        
    def save(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        torch.save(self.net.state_dict(), path)
        
    def load(self, path):
        if os.path.exists(path):
            self.net.load_state_dict(torch.load(path, map_location=self.device))
        else:
            print(f"[Warning] Neural Net weights at {path} not found. Utilizing fresh ones.")