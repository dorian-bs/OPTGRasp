# Benchmarking Sensorized Fingertips
This data accompanies our recent paper on benchmarking sensorized robotic fingertips.

Written using MATLAB 2023a.

## Form Factors
The "_CAD/_" folder contains STEP files of the form factors used for the fingertips in this work. Internal structures vary with each of the 15 fingertips, though external dimensions remain consistent throughout. The STEP files also contain the lower parts of the automated finger, which forms a standardized set of electrical and mechanical connections.

## Benchmarking Data
The file "_Extracted.mat_" contains the measurements taken from all 15 fingertips, with variable names matching the alphanumeric designations from the manuscript. Each is stored in a custom MATLAB class, as described in "_Fingertip.m_." Data from individual tests is stored using the class "_Run_results.m_;" each fingertip contains up to 5 of these tests:
 
- *normal*: Mechanical and sensor responses during deformation in the normal orientation.
- *bent*: Mechanical and sensor responses during deformation in the bent configuration.
- *straight*: Mechanical and sensor responses during deformation in the straight configuration.
- *temp*: Sensor responses during the temperature benchmarking using a heated probe.
- *human*: Sensor responses during the human benchmarking (0.2 N presses onto the surface of a human fingertip).


## Localization Data
For fingertips A2 and G1, data from the localization benchmarking (i.e. sensor responses and ground truths from 1000 randomly-located presses) are provided in the "_Localize/_" folder. No custom class is used, and these datasets can be loaded into MATLAB directly.