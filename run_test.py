import traceback
from interactive_tuning import build_gui
try:
    build_gui()
except Exception as e:
    traceback.print_exc()
