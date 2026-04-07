"""Redirect: Python doc gate tests are now in test_hook_markdown_and_agentic_integrity_gates.py.

Role in runtime architecture:
    This file existed for the old separate post_tool_python_doc_gate.py script.
    All tests are now consolidated in test_hook_markdown_and_agentic_integrity_gates.py.
Key collaborators:
    - `.github/hooks/scripts/post_tool_gate.py` (unified gate)
Invariants and safety constraints:
    - Kept as an empty module to avoid import errors from test discovery.
"""
