"""
core/registry.py
────────────────
Single source of truth for provider → harness class mapping.
Adding a new provider = one line here + one new file in providers/.
"""

from __future__ import annotations
from typing import Type
from core.base_harness import BaseSandboxHarness


class ProviderRegistry:
    _registry: dict[str, str] = {
        "e2b":      "provider.e2b_harness:E2BHarness",
        "modal":    "provider.modal_harness:ModalHarness",
        "koyeb":    "provider.koyeb_harness:KoyebHarness",
        "alibaba":  "provider.alibaba_harness:AlibabaHarness",
        "nvidia":   "provider.nvidia_harness:NvidiaHarness",
        "demo":     "provider.demo_harness:DemoHarness",
    }

    def get(self, provider: str) -> Type[BaseSandboxHarness]:
        if provider not in self._registry:
            raise ValueError(
                f"Unknown provider '{provider}'. "
                f"Available: {list(self._registry.keys())}"
            )
        module_path, class_name = self._registry[provider].split(":")
        import importlib
        module = importlib.import_module(module_path)
        return getattr(module, class_name)

    def list_providers(self) -> list[str]:
        return list(self._registry.keys())

    def register(self, name: str, module_path: str, class_name: str) -> None:
        """Extensibility hook: register a custom provider at runtime."""
        self._registry[name] = f"{module_path}:{class_name}"