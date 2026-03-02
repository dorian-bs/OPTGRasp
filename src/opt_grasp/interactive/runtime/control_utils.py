def normalize_pair(a, b):
    s = abs(a) + abs(b)
    if s <= 1e-9:
        return 0.5, 0.5
    return a / s, b / s


def distribute_side_command(cmd, actuator_indices, actuator_dirs, prox_w=None, dist_w=None):
    offsets = {}
    if not actuator_indices:
        return offsets

    n = len(actuator_indices)
    dirs = list(actuator_dirs) if isinstance(actuator_dirs, (list, tuple)) else [float(actuator_dirs)] * n
    if len(dirs) < n:
        dirs = dirs + [float(dirs[-1] if dirs else 1.0)] * (n - len(dirs))

    if prox_w is None or dist_w is None:
        weights = [1.0] * n
    else:
        if n == 1:
            weights = [1.0]
        else:
            residual = float(dist_w)
            tail = n - 1
            per_tail = residual / max(1, tail)
            weights = [float(prox_w)] + [float(per_tail)] * tail

    for idx, direction, weight in zip(actuator_indices, dirs, weights):
        offsets[int(idx)] = float(cmd) * float(direction) * float(weight)
    return offsets
