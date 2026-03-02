% extract_database.m
clear; clc;

inputFile = 'Extracted.mat';
outputDir = '../../data/'; % Adjust this path to point to your Python data/ folder

if ~exist(outputDir, 'dir')
    mkdir(outputDir);
end

fprintf('Loading master database: %s\n', inputFile);
S = load(inputFile);

% 1. Get all top-level variables (e.g., 'N1', 'A1', 'G1')
sensorNames = fieldnames(S);
count = 0;

for i = 1:length(sensorNames)
    sensorName = sensorNames{i};
    sensorContainer = S.(sensorName);
    
    % 2. Find the test conditions (normal, bent, straight, etc.)
    % They might be object properties or struct fields
    try
        testConditions = properties(sensorContainer);
        if isempty(testConditions)
            testConditions = fieldnames(sensorContainer);
        end
        
        % 3. Loop through each test condition
        for j = 1:length(testConditions)
            conditionName = testConditions{j};
            runResultObj = sensorContainer.(conditionName);
            
            % 4. Extract the raw data from the Run_results object
            try
                forces = runResultObj.forces;
                times = runResultObj.times;
                measurements = runResultObj.measurements;
                positions = runResultObj.positions;
                
                % Grab temps (default to NaN if it fails)
                try temps = runResultObj.temps; catch; temps = NaN; end
                
                % 5. Save the file with a clean, descriptive name!
                fileName = sprintf('sensor_%s_%s.mat', sensorName, conditionName);
                outFile = fullfile(outputDir, fileName);
                
                save(outFile, 'forces', 'times', 'measurements', 'positions', 'temps', '-v7');
                fprintf('  -> Extracted: %s\n', fileName);
                count = count + 1;
                
            catch
                % Skip if it's not a valid Run_results object
            end
        end
    catch
        % Skip if the top-level variable isn't a sensor container
    end
end

fprintf('\nExtraction complete! %d specific test files generated.\n', count);