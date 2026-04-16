# Sandbox Showdown Report — LOCAL DEMO (subprocess — not production-safe)

**Task**: Financial Portfolio Risk Analysis
**Date**: 2026-04-16T15:25:17.525324
**Result**: ❌ FAILED

## Phase Timings

| Phase | Duration |
|-------|----------|
| init | 8 ms |
| execute | 3164 ms |
| teardown | 6 ms |
| **TOTAL** | **3178 ms** |

## Security Configuration

```
internet=BLOCKED | host_fs=NONE | mem=512MB | cpu=1.0cores | timeout=120s
```

## Output

**stderr**:
```
Package install failed:
Traceback (most recent call last):
  File "<frozen runpy>", line 198, in _run_module_as_main
  File "<frozen runpy>", line 88, in _run_code
  File "C:\Users\user\Documents\GenAIProjects\sandbox\.venv\Lib\site-packages\pip\__main__.py", line 24, in <module>
    sys.exit(_main())
             ^^^^^^^
  File "C:\Users\user\Documents\GenAIProjects\sandbox\.venv\Lib\site-packages\pip\_internal\cli\main.py", line 77, in main
    command = create_command(cmd_name, isolated=("--isolated" in cmd_args))
              ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "C:\Users\user\Documents\GenAIProjects\sandbox\.venv\Lib\site-packages\pip\_internal\commands\__init__.py", line 114, in create_command
    module = importlib.import_module(module_path)
             ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "C:\Program Files\WindowsApps\PythonSoftwareFoundation.Python.3.11_3.11.2544.0_x64__qbz5n2kfra8p0\Lib\importlib\__init__.py", line 126, in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "<frozen importlib._bootstrap>", line 1204, in _gcd_import
  File "<frozen importlib._bootstrap>", line 1176, in _find_and_load
  File "<frozen importlib._bootstrap>", line 1147, in _find_and_load_unlocked
  File "<frozen importlib._bootstrap>", line 690, in _load_unlocked
  File "<frozen importlib._bootstrap_external>", line 940, in exec_module
  File "<frozen importlib._bootstrap>", line 241, in _call_with_frames_removed
  File "C:\Users\user\Documents\GenAIProjects\sandbox\.venv\Lib\site-packages\pip\_internal\commands\install.py", line 12, in <module>
    from pip._internal.cache import WheelCache
  File "C:\Users\user\Documents\GenAIProjects\sandbox\.venv\Lib\site-packages\pip\_internal\cache.py", line 16, in <module>
  File "<frozen importlib._bootstrap>", line 1176, in _find_and_load
  File "<frozen importlib._bootstrap>", line 1147, in _find_a
```
