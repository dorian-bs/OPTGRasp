import scipy.io as sio

# 1. Load the data
print("Loading data...")
data = sio.loadmat('Extracted.mat', squeeze_me=True, struct_as_record=False)

# 2. Print out all the keys (variable names) that Python can actually see
# We filter out the built-in MATLAB headers that start with '__'
keys = [k for k in data.keys() if not k.startswith('__')]
print(f"Variables found by Python: {keys}")

# 3. If the variables are hidden inside an array, let's look at what 'None' contains
if 'None' in data:
    print("\nWarning: Python grouped some data under 'None' due to MATLAB classes.")
    print(f"Type of 'None' data: {type(data['None'])}")