import os
import json
import numpy as np

def tune_mpc_with_nn(eval_callback, config_key, active_sensors, 
                     context_vector=None, # default context (target_force, mass, friction)
                     cache_file="mpc_nn_cache.json", 
                     model_file="mpc_tuner_weights.pth", 
                     lr=3e-3,
                     device="cpu",
                     qr_reg_weight=0.08,
                     obs_reg_weight=0.02,
                     entropy_coef=0.01,
                     n_epochs=20, 
                     samples_per_epoch=4):
    """
    A unified wrapper function integrating the PyTorch Meta-Learner with the existing Runner logic.
    Follows identical structure to the Optuna tuner in controllers.py to ensure 
    compatibility.
    """
    # Import locally to prevent circular dependencies or heavy torch load on every run
    from opt_grasp.learning.mpc_nn_tuner import MPCTunerRL

    if context_vector is None:
        context_vector = [2.5, 0.05, 0.1]
    else:
        context_vector = list(context_vector)

    cache_dir = os.path.dirname(cache_file)
    if cache_dir:
        os.makedirs(cache_dir, exist_ok=True)
    
    # 1. Check if we already have perfect parameters saved 
    if os.path.exists(cache_file):
        try:
            with open(cache_file, "r") as f:
                cached_data = json.load(f)
            if cached_data.get("config_key") == config_key and cached_data.get("context") == context_vector:
                print("-> Loaded Optimized MPC NN parameters from cache.")
                return cached_data["best_params"]
        except Exception: 
            pass
            
    print("-> No Cache Found. Firing up the PyTorch Neural Tuner...")
    
    tuner = MPCTunerRL(
        input_dim=len(context_vector),
        lr=lr,
        device=device,
        qr_reg_weight=qr_reg_weight,
        obs_reg_weight=obs_reg_weight,
        entropy_coef=entropy_coef,
    )
    
    # Try recovering previous knowledge if it has been trained before
    model_path = os.path.join(os.path.dirname(cache_file), model_file)
    tuner.load(model_path)
    
    # 2. Re-map the flat parameter dictionary given by NN to what eval_callback expects
    # eval_callback expects: gains[sensor_name][param]
    def mapped_eval(nn_params):
        sim_gains = {}
        for sensor in active_sensors:
            sim_gains[sensor] = nn_params
            
        return eval_callback(sim_gains)
    
    print("\n[NN Training] Optimizing hyperparameters over multi-episode rollouts...")
    baseline_loss = None
    
    for epoch in range(n_epochs):
        avg_loss, latest_params = tuner.train_step(
            context_vector=context_vector,
            eval_callback=mapped_eval,
            n_samples=samples_per_epoch,
            baseline=baseline_loss
        )
        
        # Exponential moving baseline smoothing for stability
        if baseline_loss is None:
            baseline_loss = avg_loss
        else:
            baseline_loss = 0.8 * baseline_loss + 0.2 * avg_loss
            
        print(f"Epoch {epoch+1}/{n_epochs} | MSE: {avg_loss:.4f} | R: {latest_params.get('R', 0):.2f}, Q: {latest_params.get('Q', 0):.1f}")
        
    print("[NN Training] Complete.")
    
    # 3. Retrieve final deterministic mapping
    best_params_flat = tuner.get_best_params(context_vector)
    
    best_gains = {}
    for sensor_name in active_sensors:
        best_gains[sensor_name] = best_params_flat
        
    # Save knowledge 
    tuner.save(model_path)
    
    with open(cache_file, "w") as f:
        json.dump({"config_key": config_key, "context": context_vector, "best_params": best_gains}, f, indent=4)
        
    return best_gains
