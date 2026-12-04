"""The entry module names in `runtime/pod.py` are the entries' own names."""

from __future__ import annotations

from ag.runtime import local, pod, pod_entry


def test_each_entry_name_is_its_module_name() -> None:
    assert pod_entry.__name__ == pod.POD_ENTRY
    assert local.__name__ == pod.LOCAL_ENTRY
