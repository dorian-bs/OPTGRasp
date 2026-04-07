#!/usr/bin/env python3
"""Automated fixer for LLM agentic development debt in the OPT codebase.

Run phases independently or all at once:
    python fix_llm_debt.py --phase all        # everything
    python fix_llm_debt.py --phase init       # dead __init__.py facades
    python fix_llm_debt.py --phase dead       # dead code, imports, params
    python fix_llm_debt.py --phase defensive  # defensive coding cleanup
    python fix_llm_debt.py --phase wrappers   # pass-through wrapper removal
    python fix_llm_debt.py --phase tests      # test cleanup (stdlib tests, getattr)
    python fix_llm_debt.py --phase typing     # redundant typing imports
    python fix_llm_debt.py --dry-run          # preview without writing
"""
from __future__ import annotations

import argparse
import ast
import re
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"


# ---------------------------------------------------------------------------
# Utility
# ---------------------------------------------------------------------------

class FixReport:
    def __init__(self):
        self.changes: list[tuple[str, str, str]] = []  # (file, action, detail)

    def record(self, filepath: str, action: str, detail: str = ""):
        self.changes.append((filepath, action, detail))

    def summary(self) -> str:
        lines = [f"\n{'='*70}", "FIX REPORT", f"{'='*70}"]
        for fp, action, detail in self.changes:
            rel = str(Path(fp).relative_to(ROOT)) if fp.startswith(str(ROOT)) else fp
            lines.append(f"  [{action:20s}] {rel}")
            if detail:
                for dline in detail.split("\n"):
                    lines.append(f"                         {dline}")
        lines.append(f"\nTotal changes: {len(self.changes)}")
        return "\n".join(lines)


report = FixReport()
DRY_RUN = False


def write_file(path: Path, content: str, action: str = "REWRITE"):
    report.record(str(path), action)
    if not DRY_RUN:
        path.write_text(content, encoding="utf-8")


def read_file(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def replace_in_file(path: Path, old: str, new: str, action: str = "EDIT") -> bool:
    content = read_file(path)
    if old not in content:
        return False
    content = content.replace(old, new, 1)
    write_file(path, content, action)
    return True


def replace_all_in_file(path: Path, old: str, new: str, action: str = "EDIT") -> int:
    content = read_file(path)
    count = content.count(old)
    if count == 0:
        return 0
    content = content.replace(old, new)
    write_file(path, content, action)
    return count


# ---------------------------------------------------------------------------
# PHASE 1: Strip dead __init__.py re-export facades
# ---------------------------------------------------------------------------

DEAD_INITS = [
    SRC / "robot_grasp/config/__init__.py",
    SRC / "robot_grasp/config/xml/__init__.py",
    SRC / "robot_grasp/optimization/__init__.py",
    SRC / "robot_grasp/optimization/core/__init__.py",
    SRC / "robot_grasp/optimization/variables/__init__.py",
    SRC / "robot_grasp/robotics/__init__.py",
    SRC / "robot_grasp/robotics/control/__init__.py",
    SRC / "robot_grasp/robotics/control/inference/__init__.py",
    SRC / "robot_grasp/robotics/robots/__init__.py",
    SRC / "robot_grasp/simulator/__init__.py",
    SRC / "robot_grasp/ui/__init__.py",
    SRC / "robot_grasp/ui/dashboard/analysis/__init__.py",
    SRC / "robot_grasp/ui/dashboard/interaction/__init__.py",
    SRC / "robot_grasp/ui/runtime/physics/mixins/__init__.py",
]


def _extract_module_docstring(content: str) -> str:
    """Extract the module docstring from a Python file."""
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return ""
    if tree.body and isinstance(tree.body[0], ast.Expr) and isinstance(tree.body[0].value, ast.Constant):
        val = tree.body[0].value
        doc = val.value
        return f'"""{doc}"""\n'
    return ""


def fix_dead_inits():
    """Strip dead __init__.py files to bare namespace markers."""
    for init_path in DEAD_INITS:
        if not init_path.exists():
            continue
        content = read_file(init_path)
        # Keep only the module docstring
        docstring = _extract_module_docstring(content)
        if not docstring:
            pkg_name = init_path.parent.name
            docstring = f'"""{pkg_name} package."""\n'
        write_file(init_path, docstring, "STRIP_INIT")


# Also strip the lazy-loading __getattr__ from sensing/__init__.py
def fix_sensing_init():
    """Remove the over-engineered lazy-loading from sensing/__init__.py."""
    path = SRC / "robot_grasp/robotics/sensing/__init__.py"
    if not path.exists():
        return
    content = read_file(path)
    docstring = _extract_module_docstring(content)
    if not docstring:
        docstring = '"""sensing package."""\n'
    write_file(path, docstring, "STRIP_LAZY_INIT")


# ---------------------------------------------------------------------------
# PHASE 2: Dead code removal
# ---------------------------------------------------------------------------

def fix_dead_imports():
    """Remove verified dead imports."""
    # profile_max_timescale.py: unused math import
    for fpath_rel in [
        "run/architecture/profile_max_timescale.py",
        "run/architecture/analyze_codebase_graph.py",
        "run/architecture/profile_unified.py",
    ]:
        fpath = ROOT / fpath_rel
        if not fpath.exists():
            continue
        replace_in_file(fpath, "import math\n", "", "REMOVE_DEAD_IMPORT")

    # profile_max_timescale.py: unused discover_optimizable_xmls
    fpath = ROOT / "run/architecture/profile_max_timescale.py"
    if fpath.exists():
        content = read_file(fpath)
        # Remove discover_optimizable_xmls from the import block
        content = content.replace(
            "from robot_grasp.optimization.headless_runner import (\n    discover_optimizable_xmls,\n    run_headless_optimization_batch,\n)",
            "from robot_grasp.optimization.headless_runner import run_headless_optimization_batch",
        )
        write_file(fpath, content, "REMOVE_DEAD_IMPORT")


def fix_dead_path_constant():
    """Remove dead CONFIG_DIR constant from paths.py."""
    fpath = SRC / "robot_grasp/config/paths.py"
    if not fpath.exists():
        return
    replace_in_file(fpath, 'CONFIG_DIR = ROOT_DIR / "src" / "robot_grasp" / "config"\n', "", "REMOVE_DEAD_CONSTANT")


def fix_backward_compat_alias():
    """Replace CONTROLLER_CONFIG_DIR alias with RUNTIME_PERSISTENCE_DIR everywhere."""
    fpath = SRC / "robot_grasp/config/paths.py"
    if not fpath.exists():
        return
    # Remove the alias definition
    replace_in_file(
        fpath,
        "# Backward-compatible alias used by existing runtime/UI modules.\nCONTROLLER_CONFIG_DIR = RUNTIME_PERSISTENCE_DIR\n",
        "",
        "REMOVE_COMPAT_ALIAS",
    )
    # Also try variant without the comment
    replace_in_file(
        fpath,
        "CONTROLLER_CONFIG_DIR = RUNTIME_PERSISTENCE_DIR\n",
        "",
        "REMOVE_COMPAT_ALIAS",
    )

    # Now replace all usages across the codebase
    for py_file in SRC.rglob("*.py"):
        content = read_file(py_file)
        if "CONTROLLER_CONFIG_DIR" in content:
            new_content = content.replace("CONTROLLER_CONFIG_DIR", "RUNTIME_PERSISTENCE_DIR")
            # Also fix import lines
            new_content = new_content.replace(
                "RUNTIME_PERSISTENCE_DIR as RUNTIME_PERSISTENCE_DIR",
                "RUNTIME_PERSISTENCE_DIR",
            )
            if new_content != content:
                write_file(py_file, new_content, "REPLACE_ALIAS")


def fix_dead_stub_functions():
    """Remove or mark dead stub functions in sensing/utils.py."""
    fpath = SRC / "robot_grasp/robotics/sensing/utils.py"
    if not fpath.exists():
        return
    content = read_file(fpath)

    # Remove sensor_measurement_bounds stub
    stub1 = '''def sensor_measurement_bounds(active_config, data_dir):
    """Execute sensor measurement bounds."""
    _ = active_config
    _ = data_dir
    return None'''
    content = content.replace(stub1, "")

    # Remove sensor_force_bounds stub
    stub2 = '''def sensor_force_bounds(active_config, data_dir):
    """Execute sensor force bounds."""
    _ = active_config
    _ = data_dir
    return None'''
    content = content.replace(stub2, "")

    # Clean up double blank lines
    while "\n\n\n\n" in content:
        content = content.replace("\n\n\n\n", "\n\n\n")

    write_file(fpath, content, "REMOVE_DEAD_STUBS")


def fix_infer_is_electrical_model():
    """Remove always-False stub infer_is_electrical_model."""
    fpath = SRC / "robot_grasp/robotics/sensing/factory.py"
    if not fpath.exists():
        return
    stub = '''def infer_is_electrical_model(model_name: str) -> bool:
    """Execute infer is electrical model."""
    _ = model_name
    return False'''
    replace_in_file(fpath, stub, "", "REMOVE_DEAD_STUB")


def fix_unused_ui_defaults_in_gene_specs():
    """Remove unused ui_defaults local in _controller_gene_specs."""
    fpath = SRC / "robot_grasp/optimization/variables/registry.py"
    if not fpath.exists():
        return
    replace_in_file(fpath, "    ui_defaults = _ui_defaults()\n", "", "REMOVE_UNUSED_VAR")


def fix_identical_if_else_branches():
    """Fix _resolve_material_profile where both branches do the same thing."""
    fpath = SRC / "robot_grasp/robotics/sensing/tip_xml_library.py"
    if not fpath.exists():
        return
    content = read_file(fpath)
    old_pattern = '''    if "tip_material_profile" in explicit:
        raw_profile = params.get("tip_material_profile")
    else:
        raw_profile = params.get("tip_material_profile")'''
    new_pattern = '''    raw_profile = params.get("tip_material_profile")'''
    if old_pattern in content:
        content = content.replace(old_pattern, new_pattern)
        write_file(fpath, content, "FIX_IDENTICAL_BRANCHES")


def fix_duplicate_condition_in_presets():
    """Merge duplicate if-blocks in sensing/presets.py."""
    fpath = SRC / "robot_grasp/robotics/sensing/presets.py"
    if not fpath.exists():
        return
    content = read_file(fpath)
    old_pattern = '''    if model in _SUPPORTED_MODELS:
        cfg["tip_xml"] = {
            "params": _tip_params_for_model(model),
        }
    if model in _SUPPORTED_MODELS:
        cfg["tip_body"] = sensor_defaults.DEFAULT_TIP_BODY_TYPE'''
    new_pattern = '''    if model in _SUPPORTED_MODELS:
        cfg["tip_xml"] = {
            "params": _tip_params_for_model(model),
        }
        cfg["tip_body"] = sensor_defaults.DEFAULT_TIP_BODY_TYPE'''
    if old_pattern in content:
        content = content.replace(old_pattern, new_pattern)
        write_file(fpath, content, "MERGE_DUPLICATE_CONDITIONS")


def fix_pass_through_catalog():
    """Remove pass-through wrappers default_scenario_for_xml / default_camera_for_xml from catalog."""
    fpath = SRC / "robot_grasp/config/scenarios/catalog.py"
    if not fpath.exists():
        return
    content = read_file(fpath)

    # Remove the wrapper functions
    for func_name, delegate_name in [
        ("default_scenario_for_xml", "profile_default_scenario_for_xml"),
        ("default_camera_for_xml", "profile_default_camera_for_xml"),
    ]:
        # Find and remove the wrapper function
        pattern = re.compile(
            rf'\ndef {func_name}\([^)]*\)[^:]*:.*?return {delegate_name}\([^)]*\)\n',
            re.DOTALL,
        )
        match = pattern.search(content)
        if match:
            content = content[:match.start()] + "\n" + content[match.end():]
            report.record(str(fpath), "REMOVE_WRAPPER", func_name)

    write_file(fpath, content, "REMOVE_PASSTHROUGH_WRAPPERS")

    # Update callers to import directly from profiles
    for py_file in SRC.rglob("*.py"):
        if py_file == fpath:
            continue
        file_content = read_file(py_file)
        changed = False
        for func in ["default_scenario_for_xml", "default_camera_for_xml"]:
            old_import = f"from robot_grasp.config.scenarios.catalog import {func}"
            old_import2 = f"from robot_grasp.config.scenarios import {func}"
            new_import = f"from robot_grasp.robotics.robots.profiles import {func}"
            if old_import in file_content:
                file_content = file_content.replace(old_import, new_import)
                changed = True
            if old_import2 in file_content:
                file_content = file_content.replace(old_import2, new_import)
                changed = True
        if changed:
            write_file(py_file, file_content, "UPDATE_IMPORT")


def fix_contradictory_discard():
    """Remove contradictory _ = sensor_name in factory.py where the var is used later."""
    fpath = SRC / "robot_grasp/robotics/sensing/factory.py"
    if not fpath.exists():
        return
    replace_in_file(fpath, "    _ = sensor_name\n", "", "REMOVE_CONTRADICTORY_DISCARD")


def fix_trivial_wrapper_topology():
    """Remove _read_xml_custom_numeric wrapper in topology.py."""
    fpath = SRC / "robot_grasp/robotics/control/inference/topology.py"
    if not fpath.exists():
        return
    content = read_file(fpath)

    # Remove the wrapper definition
    wrapper = '''def _read_xml_custom_numeric(xml_rel_path: str, keys: Sequence[str]) -> Optional[float]:
    return read_custom_numeric(xml_rel_path, keys)'''
    # Also try with docstring
    wrapper_with_doc = '''def _read_xml_custom_numeric(xml_rel_path: str, keys: Sequence[str]) -> Optional[float]:
    """Execute read xml custom numeric."""
    return read_custom_numeric(xml_rel_path, keys)'''

    for w in [wrapper_with_doc, wrapper]:
        if w in content:
            content = content.replace(w, "")
            break

    # Replace all calls
    content = content.replace("_read_xml_custom_numeric(", "read_custom_numeric(")

    write_file(fpath, content, "REMOVE_TRIVIAL_WRAPPER")


def fix_dead_if_pass():
    """Remove if/pass no-op block in profile_unified.py."""
    fpath = ROOT / "run/architecture/profile_unified.py"
    if not fpath.exists():
        return
    replace_in_file(
        fpath,
        '    if "headless" in results and "aggregate" in results["headless"]:\n        pass  # Already correct\n',
        "",
        "REMOVE_DEAD_IF_PASS",
    )


# ---------------------------------------------------------------------------
# PHASE 3: Defensive coding cleanup
# ---------------------------------------------------------------------------

def fix_redundant_formatter_fallbacks():
    """Remove redundant hasattr guards in _TextFormatter.format since filter guarantees them."""
    fpath = SRC / "robot_grasp/config/runtime_logging.py"
    if not fpath.exists():
        return
    content = read_file(fpath)
    # Remove the hasattr guards in _TextFormatter.format
    for attr, fallback in [
        ("run_id", '"unknown"'),
        ("component", '"runtime"'),
        ("event", '"log"'),
    ]:
        old = f'        if not hasattr(record, "{attr}"):\n            record.{attr} = {fallback}\n'
        content = content.replace(old, "")
    write_file(fpath, content, "REMOVE_REDUNDANT_FALLBACKS")


def fix_overly_broad_exceptions_tipinjection():
    """Narrow exception clauses in tip_injection.py and parser.py."""
    for rel_path in [
        "robot_grasp/config/xml/tip_injection.py",
        "robot_grasp/config/xml/parser.py",
    ]:
        fpath = SRC / rel_path
        if not fpath.exists():
            continue
        content = read_file(fpath)
        # Narrow (ET.ParseError, OSError, RuntimeError, TypeError, ValueError) to (ET.ParseError, OSError)
        old = "(ET.ParseError, OSError, RuntimeError, TypeError, ValueError)"
        new = "(ET.ParseError, OSError)"
        if old in content:
            content = content.replace(old, new)
            write_file(fpath, content, "NARROW_EXCEPTIONS")


def fix_redundant_isinstance_pinchtask():
    """Remove redundant isinstance checks after early return in pinch_task.py."""
    fpath = SRC / "robot_grasp/simulator/pinch_task.py"
    if not fpath.exists():
        return
    content = read_file(fpath)
    # Replace patterns like: cfg.get("tip_xml", {}) if isinstance(cfg, dict) else {}
    # after an early return that already guarantees isinstance(cfg, dict)
    old_pattern = 'cfg.get("tip_xml", {}) if isinstance(cfg, dict) else {}'
    new_pattern = 'cfg.get("tip_xml", {})'
    count = replace_all_in_file(fpath, old_pattern, new_pattern, "REMOVE_REDUNDANT_ISINSTANCE")
    if count > 0:
        # Also fix tip_xml patterns
        fpath_content = read_file(fpath)
        fpath_content = fpath_content.replace(
            'tip_xml.get("params", {}) if isinstance(tip_xml, dict) else {}',
            'tip_xml.get("params", {})',
        )
        write_file(fpath, fpath_content, "REMOVE_REDUNDANT_ISINSTANCE")


def fix_getattr_on_self_mpc():
    """Replace getattr(self, attr, default) for attributes set in __init__ of mpc.py."""
    fpath = SRC / "robot_grasp/robotics/control/mpc.py"
    if not fpath.exists():
        return
    content = read_file(fpath)
    # Replace getattr(self, "nominal_pre_contact_velocity_scale", ...)
    old = re.compile(
        r'float\(\s*getattr\(\s*self,\s*"nominal_pre_contact_velocity_scale",\s*[^)]+\)\s*\)',
    )
    match = old.search(content)
    if match:
        content = content.replace(match.group(), "float(self.nominal_pre_contact_velocity_scale)")
        write_file(fpath, content, "REMOVE_DEFENSIVE_GETATTR")


def fix_url_protocol_check():
    """Remove dead URI protocol checks from _is_relative_path."""
    fpath = SRC / "robot_grasp/simulator/pinch_task.py"
    if not fpath.exists():
        return
    replace_in_file(
        fpath,
        '    if text.startswith(("http://", "https://", "package://", "file://")):\n        return False\n',
        "",
        "REMOVE_DEAD_PROTOCOL_CHECK",
    )


# ---------------------------------------------------------------------------
# PHASE 4: Pass-through wrapper removal (optimization.py statics)
# ---------------------------------------------------------------------------

def fix_dead_static_methods_optimization():
    """Remove dead _candidate_category_value static method from optimization.py."""
    fpath = SRC / "robot_grasp/ui/dashboard/analysis/optimization.py"
    if not fpath.exists():
        return
    content = read_file(fpath)
    # Remove the dead static method
    pattern = '''    @staticmethod
    def _candidate_category_value(key, candidate):
        return candidate_category_value(key, candidate)'''
    # Try with docstring
    pattern_with_doc = '''    @staticmethod
    def _candidate_category_value(key, candidate):
        """Execute candidate category value."""
        return candidate_category_value(key, candidate)'''
    for p in [pattern_with_doc, pattern]:
        if p in content:
            content = content.replace(p, "")
            write_file(fpath, content, "REMOVE_DEAD_STATIC")
            break


def fix_module_alias_optimization():
    """Remove _CONTROLLER_GENE_ORDER / _CONTROLLER_GENE_LABELS class-level aliases."""
    fpath = SRC / "robot_grasp/ui/dashboard/analysis/optimization.py"
    if not fpath.exists():
        return
    content = read_file(fpath)
    # Remove class attribute aliases
    for alias, original in [
        ("_CONTROLLER_GENE_ORDER", "CONTROLLER_GENE_ORDER"),
        ("_CONTROLLER_GENE_LABELS", "CONTROLLER_GENE_LABELS"),
    ]:
        # Remove the alias line
        content = content.replace(f"    {alias} = {original}\n", "")
        # Replace all self._ALIAS with ORIGINAL
        content = content.replace(f"self.{alias}", original)
        content = content.replace(f"cls.{alias}", original)
    write_file(fpath, content, "REMOVE_CLASS_ALIASES")


# ---------------------------------------------------------------------------
# PHASE 5: Test cleanup
# ---------------------------------------------------------------------------

def fix_stdlib_tests():
    """Remove tests that test Python stdlib behavior, not project code."""
    fpath = SRC / "tests/test_optimization_parallel_worker_runtime.py"
    if not fpath.exists():
        return
    content = read_file(fpath)

    # Remove test_rng_seeded_produces_deterministic_sequence
    stdlib_test1 = re.compile(
        r'\n    def test_rng_seeded_produces_deterministic_sequence\(self\):.*?(?=\n    def |\nclass |\Z)',
        re.DOTALL,
    )
    match1 = stdlib_test1.search(content)
    if match1:
        content = content[:match1.start()] + "\n" + content[match1.end():]
        report.record(str(fpath), "REMOVE_STDLIB_TEST", "test_rng_seeded_produces_deterministic_sequence")

    # Remove test_global_scored_heap_bounded
    stdlib_test2 = re.compile(
        r'\n    def test_global_scored_heap_bounded\(self\):.*?(?=\n    def |\nclass |\Z)',
        re.DOTALL,
    )
    match2 = stdlib_test2.search(content)
    if match2:
        content = content[:match2.start()] + "\n" + content[match2.end():]
        report.record(str(fpath), "REMOVE_STDLIB_TEST", "test_global_scored_heap_bounded")

    # Remove test_as_completed_imported
    stdlib_test3 = re.compile(
        r'\n    def test_as_completed_imported\(self\):.*?(?=\n    def |\nclass |\Z)',
        re.DOTALL,
    )
    match3 = stdlib_test3.search(content)
    if match3:
        content = content[:match3.start()] + "\n" + content[match3.end():]
        report.record(str(fpath), "REMOVE_STDLIB_TEST", "test_as_completed_imported")

    # Remove test_worker_init_signature_accepts_stop_event
    sig_test = re.compile(
        r'\n    def test_worker_init_signature_accepts_stop_event\(self\):.*?(?=\n    def |\nclass |\Z)',
        re.DOTALL,
    )
    match4 = sig_test.search(content)
    if match4:
        content = content[:match4.start()] + "\n" + content[match4.end():]
        report.record(str(fpath), "REMOVE_SIGNATURE_TEST", "test_worker_init_signature_accepts_stop_event")

    write_file(fpath, content, "CLEAN_TESTS")


def fix_getattr_in_tests():
    """Replace defensive getattr(ui_defaults, X, fallback) with direct imports in tests."""
    test_dir = SRC / "tests"
    if not test_dir.exists():
        return
    for test_file in test_dir.glob("*.py"):
        content = read_file(test_file)
        # Find patterns like: getattr(ui_defaults, "SOME_CONST", fallback)
        # and replace with: ui_defaults.SOME_CONST
        pattern = re.compile(
            r'(?:int|float|str|bool)\(getattr\((\w+),\s*"(\w+)",\s*[^)]+\)\)',
        )
        matches = list(pattern.finditer(content))
        if not matches:
            continue
        for match in reversed(matches):
            module, attr = match.group(1), match.group(2)
            # Check the type wrapper
            full = match.group()
            if full.startswith("float("):
                replacement = f"float({module}.{attr})"
            elif full.startswith("int("):
                replacement = f"int({module}.{attr})"
            elif full.startswith("str("):
                replacement = f"str({module}.{attr})"
            elif full.startswith("bool("):
                replacement = f"bool({module}.{attr})"
            else:
                replacement = f"{module}.{attr}"
            content = content[:match.start()] + replacement + content[match.end():]
        write_file(test_file, content, "FIX_GETATTR_IN_TEST")


# ---------------------------------------------------------------------------
# PHASE 6: typing cleanup (from __future__ import annotations + old typing)
# ---------------------------------------------------------------------------

def fix_typing_imports():
    """Replace old-style typing imports with builtins where __future__ annotations is used."""
    for py_file in SRC.rglob("*.py"):
        content = read_file(py_file)
        if "from __future__ import annotations" not in content:
            continue

        changed = False
        # Replace typing.Dict -> dict, typing.List -> list, typing.Tuple -> tuple, typing.Optional -> X | None
        # But only simple replacements of typing import names in annotations
        for old_type, new_type in [
            ("Dict[", "dict["),
            ("List[", "list["),
            ("Tuple[", "tuple["),
            ("Set[", "set["),
            ("FrozenSet[", "frozenset["),
        ]:
            if old_type in content:
                content = content.replace(old_type, new_type)
                changed = True

        if changed:
            # Clean up now-unused typing imports
            # Remove individual types from typing import
            typing_match = re.search(
                r'from typing import ([^\n]+)',
                content,
            )
            if typing_match:
                imports = [i.strip() for i in typing_match.group(1).split(",")]
                builtins_to_remove = {"Dict", "List", "Tuple", "Set", "FrozenSet"}
                remaining = [i for i in imports if i not in builtins_to_remove]
                if remaining:
                    new_import = f"from typing import {', '.join(remaining)}"
                    content = content.replace(typing_match.group(), new_import)
                else:
                    # Remove entire typing import line
                    content = content.replace(typing_match.group() + "\n", "")
            write_file(py_file, content, "MODERNIZE_TYPING")


# ---------------------------------------------------------------------------
# PHASE 7: Create shared profiler utils for run/ scripts
# ---------------------------------------------------------------------------

def create_profiler_utils():
    """Create shared _profiler_utils.py for run/architecture/ scripts."""
    utils_path = ROOT / "run/architecture/_profiler_utils.py"
    if utils_path.exists():
        return  # Don't overwrite if already created

    content = textwrap.dedent('''\
        """Shared utility functions for architecture profiling scripts.

        Extracted from duplicated code across profile_unified.py,
        profile_mpc_rate_horizon_speed.py, profile_max_timescale.py,
        and profile_parallel_optimization.py.
        """
        from __future__ import annotations

        import statistics
        import time
        from pathlib import Path


        def safe_mean(values, default=0.0):
            """Return the mean of values, or default if empty."""
            vals = [float(v) for v in values if v is not None]
            return statistics.fmean(vals) if vals else float(default)


        def safe_float(value, default=0.0):
            """Safely convert to float with fallback."""
            try:
                return float(value)
            except (TypeError, ValueError):
                return float(default)


        def safe_p95(values, default=0.0):
            """Return approximate 95th percentile, or default if empty."""
            vals = sorted(float(v) for v in values if v is not None)
            if not vals:
                return float(default)
            idx = int(0.95 * (len(vals) - 1))
            return vals[idx]


        def aggregate_dict_means(dicts, default=0.0):
            """Average corresponding numeric values across a list of dicts."""
            if not dicts:
                return {}
            all_keys = set()
            for d in dicts:
                all_keys.update(d.keys())
            result = {}
            for key in sorted(all_keys):
                vals = [float(d[key]) for d in dicts if key in d]
                result[key] = safe_mean(vals, default)
            return result


        def parse_csv_floats(text, default=None):
            """Parse comma-separated floats from text."""
            if not text or not str(text).strip():
                return default if default is not None else []
            parts = str(text).split(",")
            result = []
            for p in parts:
                p = p.strip()
                if p:
                    try:
                        result.append(float(p))
                    except ValueError:
                        pass
            return result if result else (default if default is not None else [])


        def parse_csv_ints(text, default=None):
            """Parse comma-separated ints from text."""
            if not text or not str(text).strip():
                return default if default is not None else []
            parts = str(text).split(",")
            result = []
            for p in parts:
                p = p.strip()
                if p:
                    try:
                        result.append(int(p))
                    except ValueError:
                        pass
            return result if result else (default if default is not None else [])


        def wait_for_runtime(state, timeout_s=10.0, poll_interval=0.1):
            """Block until the physics runtime is ready or timeout."""
            deadline = time.monotonic() + timeout_s
            while time.monotonic() < deadline:
                with state.lock:
                    if state.debug_info.get("sim_time_s", 0.0) > 0.0:
                        return True
                time.sleep(poll_interval)
            return False


        def request_reset_and_wait(state, timeout_s=5.0, poll_interval=0.05):
            """Request an env reset through SharedState and wait for acknowledgment."""
            with state.lock:
                state.reset_flag = True
            deadline = time.monotonic() + timeout_s
            while time.monotonic() < deadline:
                with state.lock:
                    if not state.reset_flag:
                        return True
                time.sleep(poll_interval)
            return False


        def discover_xmls(assets_dir: Path) -> list[str]:
            """Find all optimizable XML files under assets_dir."""
            exclude_prefixes = (
                "mujoco_menagerie/",
                "pincer/more_finger",
                "pincer/unused",
                "robotiq_2f85",
                "validation",
            )
            xmls = []
            for xml_path in sorted(assets_dir.glob("**/*.xml")):
                rel = str(xml_path.relative_to(assets_dir))
                if not any(rel.startswith(p) for p in exclude_prefixes):
                    xmls.append(rel)
            return xmls
    ''')

    write_file(utils_path, content, "CREATE_SHARED_UTILS")


# ---------------------------------------------------------------------------
# PHASE 8: Create shared hook common module
# ---------------------------------------------------------------------------

def create_hook_common():
    """Create shared _hook_common.py for .github/hooks/scripts/."""
    common_path = ROOT / ".github/hooks/scripts/_hook_common.py"
    if common_path.exists():
        return

    content = textwrap.dedent('''\
        """Shared utilities for post-tool hook scripts.

        Extracted from duplicated code across the three governance gate scripts.
        """
        from __future__ import annotations

        import json
        import os
        import re
        import subprocess
        import sys
        from pathlib import Path

        EDIT_TOOL_NAMES = {
            "Write",
            "Edit",
            "MultiEdit",
            "NotebookEdit",
            "create_file",
            "insert",
            "str_replace_editor",
            "write_file",
            "edit_file",
            "patch",
        }


        def repo_root() -> Path:
            """Return the repository root directory."""
            try:
                result = subprocess.run(
                    ["git", "rev-parse", "--show-toplevel"],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                return Path(result.stdout.strip())
            except (subprocess.CalledProcessError, FileNotFoundError):
                return Path(__file__).resolve().parents[3]


        def read_hook_payload() -> dict:
            """Read the JSON hook payload from stdin."""
            raw = sys.stdin.read()
            if not raw.strip():
                return {}
            try:
                return json.loads(raw)
            except (json.JSONDecodeError, TypeError):
                return {}


        def extract_tool_name_candidates(payload: dict) -> list[str]:
            """Extract tool name candidates from the hook payload."""
            candidates = []
            tool_name = payload.get("tool_name") or payload.get("toolName") or ""
            if tool_name:
                candidates.append(str(tool_name))
            tool_input = payload.get("tool_input") or payload.get("input") or {}
            if isinstance(tool_input, dict):
                for key in ("command", "tool", "name"):
                    val = tool_input.get(key)
                    if val:
                        candidates.append(str(val))
            return candidates


        def is_edit_event(payload: dict) -> bool:
            """Return True if the payload represents a file-editing tool invocation."""
            candidates = extract_tool_name_candidates(payload)
            return any(c in EDIT_TOOL_NAMES for c in candidates)


        def normalize_path_to_repo(raw_path: str, root: Path, extension: str = "") -> Path | None:
            """Normalize a path string to a repo-relative Path, optionally filtering by extension."""
            text = str(raw_path or "").strip()
            if not text:
                return None
            p = Path(text)
            if extension and p.suffix != extension:
                return None
            try:
                if p.is_absolute():
                    p = p.relative_to(root)
            except ValueError:
                return None
            return p


        def extract_files_from_payload(payload: dict, root: Path, extension: str = "") -> set[Path]:
            """Extract file paths from a hook payload, optionally filtering by extension."""
            paths: set[Path] = set()
            path_like_keys = {"file_path", "path", "filePath", "old_file_path", "new_file_path"}

            def walk(obj):
                if isinstance(obj, dict):
                    for key, val in obj.items():
                        if key in path_like_keys and isinstance(val, str):
                            normalized = normalize_path_to_repo(val, root, extension)
                            if normalized is not None:
                                paths.add(normalized)
                        else:
                            walk(val)
                elif isinstance(obj, list):
                    for item in obj:
                        walk(item)

            walk(payload)

            # Also scan for paths in patch text / content
            for key in ("content", "new_string", "old_string"):
                val = payload.get("tool_input", {}).get(key, "")
                if isinstance(val, str):
                    for match in re.finditer(r"[\\w./\\\\-]+\\.(?:py|md|yml|yaml|json)", val):
                        normalized = normalize_path_to_repo(match.group(), root, extension)
                        if normalized is not None:
                            paths.add(normalized)

            return paths


        def run_with_fail_open(main_func):
            """Wrap a hook main function with fail-open error handling."""
            try:
                sys.exit(main_func())
            except BrokenPipeError:
                sys.exit(0)
            except Exception:
                # Fail open: do not block the LLM agent on hook errors
                sys.exit(0)
    ''')

    write_file(common_path, content, "CREATE_HOOK_COMMON")


# ---------------------------------------------------------------------------
# Main dispatch
# ---------------------------------------------------------------------------

PHASES = {
    "init": [fix_dead_inits, fix_sensing_init],
    "dead": [
        fix_dead_imports,
        fix_dead_path_constant,
        fix_backward_compat_alias,
        fix_dead_stub_functions,
        fix_infer_is_electrical_model,
        fix_unused_ui_defaults_in_gene_specs,
        fix_identical_if_else_branches,
        fix_duplicate_condition_in_presets,
        fix_pass_through_catalog,
        fix_contradictory_discard,
        fix_trivial_wrapper_topology,
        fix_dead_if_pass,
        fix_dead_static_methods_optimization,
        fix_module_alias_optimization,
    ],
    "defensive": [
        fix_redundant_formatter_fallbacks,
        fix_overly_broad_exceptions_tipinjection,
        fix_redundant_isinstance_pinchtask,
        fix_getattr_on_self_mpc,
        fix_url_protocol_check,
    ],
    "wrappers": [
        create_profiler_utils,
        create_hook_common,
    ],
    "tests": [
        fix_stdlib_tests,
        fix_getattr_in_tests,
    ],
    "typing": [
        fix_typing_imports,
    ],
}


def main():
    global DRY_RUN

    parser = argparse.ArgumentParser(
        description="Fix LLM agentic development debt in the OPT codebase.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
            Phases:
              init       Strip dead __init__.py re-export facades
              dead       Remove dead code, imports, params, aliases
              defensive  Clean up defensive coding (broad exceptions, getattr, isinstance)
              wrappers   Create shared utility modules (profiler utils, hook common)
              tests      Clean test suite (remove stdlib tests, fix getattr)
              typing     Modernize typing imports (Dict->dict, etc.)
              all        Run all phases
        """),
    )
    parser.add_argument(
        "--phase",
        choices=list(PHASES.keys()) + ["all"],
        default="all",
        help="Which phase to run (default: all)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview changes without writing files",
    )
    args = parser.parse_args()
    DRY_RUN = args.dry_run

    if args.phase == "all":
        phases_to_run = list(PHASES.keys())
    else:
        phases_to_run = [args.phase]

    for phase_name in phases_to_run:
        print(f"\n--- Phase: {phase_name} ---")
        for fix_fn in PHASES[phase_name]:
            try:
                fix_fn()
            except Exception as exc:
                print(f"  ERROR in {fix_fn.__name__}: {exc}", file=sys.stderr)

    print(report.summary())

    if DRY_RUN:
        print("\n[DRY RUN] No files were modified.")
    else:
        print(f"\n[DONE] {len(report.changes)} changes applied.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
