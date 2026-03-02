import xml.etree.ElementTree as ET

def generate_active_xml(base_xml_path, active_sensors, **kwargs):
    """
    Reads the super-hull XML, removes inactive sensors, and returns the XML string.
    Optionally, dynamic properties like cube mass or friction can be overriden via **kwargs.
    
    Example kwargs: target_cube_mass=0.1, target_cube_size="0.03 0.03 0.03"
    """
    tree = ET.parse(base_xml_path)
    root = tree.getroot()
    
    # 1. Parse and Remove Inactive Sensors
    sensor_block = root.find('sensor')
    if sensor_block is not None:
        for child in list(sensor_block):
            name = child.get('name')
            if name not in active_sensors:
                sensor_block.remove(child)

    # 1b. Global gravity override (for interactive tuning and test setup recipes)
    gravity_scale = kwargs.get('gravity_scale', None)
    gravity_vec = kwargs.get('gravity', None)
    option_block = root.find('option')
    if option_block is not None:
        if gravity_vec is not None:
            option_block.set('gravity', str(gravity_vec))
        elif gravity_scale is not None:
            try:
                scale = float(gravity_scale)
            except (TypeError, ValueError):
                scale = 1.0
            scale = max(0.10, min(2.00, scale))
            curr_gravity = str(option_block.get('gravity', '0 0 -9.81')).strip().split()
            if len(curr_gravity) == 3:
                try:
                    gx = float(curr_gravity[0])
                    gy = float(curr_gravity[1])
                    gz = float(curr_gravity[2])
                except (TypeError, ValueError):
                    gx, gy, gz = 0.0, 0.0, -9.81
            else:
                gx, gy, gz = 0.0, 0.0, -9.81
            option_block.set('gravity', f"{gx} {gy} {gz * scale}")

    # 2. Dynamic Property Injections based on kwargs
    # Useful for experiments that sweep across different object sizes and weights
    if any(k in kwargs for k in ["target_cube_mass", "target_cube_friction", "target_cube_size"]):
        for body in root.iter('body'):
            if body.get('name') == 'target_cube':
                for geom in body.findall('geom'):
                    if 'target_cube_mass' in kwargs:
                        geom.set('mass', str(kwargs['target_cube_mass']))
                    if 'target_cube_friction' in kwargs:
                        geom.set('friction', str(kwargs['target_cube_friction']))
                        
                    if 'target_cube_size' in kwargs:
                        geom.set('size', str(kwargs['target_cube_size']))
                        z_extent = float(kwargs['target_cube_size'].split(" ")[-1])
                        current_pos = body.get('pos').split(" ")
                        current_pos[2] = str(z_extent)
                        body.set('pos', " ".join(current_pos))

    # 3. Fingertip Softness Controls (solref / solimp)
    # This allows sweeping the stiffness and impact damping of your sensors independently
    if "fingertip_solref" in kwargs or "fingertip_solimp" in kwargs:
        for geom in root.iter('geom'):
            # This generally looks for standard fingertip geometries in your hands
            if 'dist_geom' in geom.get('name', ''):
                if "fingertip_solref" in kwargs:
                    geom.set('solref', str(kwargs['fingertip_solref']))
                if "fingertip_solimp" in kwargs:
                    geom.set('solimp', str(kwargs['fingertip_solimp']))
                    
    # Re-serialize to string
    rough_string = ET.tostring(root, encoding='utf-8')
    return rough_string.decode('utf-8')
