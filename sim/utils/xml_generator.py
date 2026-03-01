import xml.etree.ElementTree as ET

def generate_active_xml(base_xml_path, active_sensors):
    """
    Reads the super-hull XML, removes inactive sensors, and returns the XML string.
    """
    tree = ET.parse(base_xml_path)
    root = tree.getroot()
    
    sensor_block = root.find('sensor')
    
    if sensor_block is not None:
        for child in list(sensor_block):
            name = child.get('name')
            if name not in active_sensors:
                sensor_block.remove(child)
                
    return ET.tostring(root, encoding='unicode')