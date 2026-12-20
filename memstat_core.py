"""Pure data-collection and grouping utilities for MemStat."""

import ctypes
import ctypes.util
import os
import re
import sys
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import psutil

BYTES_PER_GIB = 1024 ** 3
BYTES_PER_MIB = 1024 ** 2


@dataclass(frozen=True)
class ProcessRecord:
    """A process and its identity at the time it was sampled."""

    pid: int
    ppid: int
    name: str
    username: str
    rss: int
    created: float
    bundle_path: str = ""
    footprint: int | None = None


@dataclass
class ProcessGroup:
    """A bundle of processes with attributed physical footprints."""

    key: str
    name: str
    bundle_path: str = ""
    records: list = field(default_factory=list)
    rss: int = 0
    app_pid: int = 0

    @property
    def footprint(self):
        return sum(r.footprint or 0 for r in self.records)

    @property
    def missing_footprints(self):
        return sum(r.footprint is None for r in self.records)


@dataclass(frozen=True)
class MemorySnapshot:
    total: int
    used: int | None
    available: int | None
    wired: int | None
    swap_used: int
    pressure: str
    app_memory: int | None = None
    compressed: int | None = None
    cached: int | None = None

    @property
    def used_percent(self):
        """Match the displayed 'In use' and 'Total' numbers exactly."""
        if not self.total or self.used is None:
            return None
        return 100.0 * self.used / self.total


def format_gib(value):
    """Format byte counts with accurate binary-unit labeling."""
    if value is None:
        return "—"
    return f"{value / BYTES_PER_GIB:.1f} GiB"


def format_process_memory(value):
    """Use MiB for smaller processes and GiB for large ones."""
    if value is None:
        return "—"
    if value >= BYTES_PER_GIB:
        return f"{value / BYTES_PER_GIB:.1f} GiB"
    return f"{value / BYTES_PER_MIB:.0f} MiB"


def bundle_from_executable(path):
    """Return the outermost .app path, not an embedded Helper.app."""
    if not path:
        return ""
    match = re.search(r"(^|/)([^/]+\.app)(?=/|$)", path, re.IGNORECASE)
    if match is None:
        return ""
    return path[:match.end(2)]


class VMStatistics64(ctypes.Structure):
    """Layout of vm_statistics64 from mach/vm_statistics.h."""

    _fields_ = (
        [(name, ctypes.c_uint32) for name in (
            "free_count", "active_count", "inactive_count", "wire_count",
        )]
        + [(name, ctypes.c_uint64) for name in (
            "zero_fill_count", "reactivations", "pageins", "pageouts",
            "faults", "cow_faults", "lookups", "hits", "purges",
        )]
        + [(name, ctypes.c_uint32) for name in (
            "purgeable_count", "speculative_count",
        )]
        + [(name, ctypes.c_uint64) for name in (
            "decompressions", "compressions", "swapins", "swapouts",
        )]
        + [(name, ctypes.c_uint32) for name in (
            "compressor_page_count", "throttled_count",
            "external_page_count", "internal_page_count",
        )]
        + [(name, ctypes.c_uint64) for name in (
            "total_uncompressed_pages_in_compressor", "swapped_count",
        )]
    )


@lru_cache(maxsize=1)
def _mach_host_api():
    """Bind the native VM statistics API and retain one host port."""
    lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
    lib.mach_host_self.argtypes = []
    lib.mach_host_self.restype = ctypes.c_uint32
    query = lib.host_statistics64
    query.argtypes = [
        ctypes.c_uint32, ctypes.c_int, ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_uint32),
    ]
    query.restype = ctypes.c_int
    return query, lib.mach_host_self()


def read_vm_statistics():
    """Read all page categories in one kernel snapshot."""
    if sys.platform != "darwin":
        return None
    try:
        query, host = _mach_host_api()
        stats = VMStatistics64()
        count = ctypes.c_uint32(ctypes.sizeof(stats) // 4)
        # HOST_VM_INFO64 = 4; count is in 32-bit integer units.
        result = query(host, 4, ctypes.byref(stats), ctypes.byref(count))
        required = VMStatistics64.internal_page_count.offset + 4
        if result != 0 or count.value * 4 < required:
            return None
        return stats
    except (OSError, AttributeError, ValueError):
        return None


def read_reserved_memory(total):
    """Estimate RAM reserved outside VM page accounting, when exposed."""
    if sys.platform != "darwin":
        return 0
    try:
        lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
        query = lib.sysctlbyname
        query.argtypes = [
            ctypes.c_char_p, ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_size_t), ctypes.c_void_p,
            ctypes.c_size_t,
        ]
        query.restype = ctypes.c_int
        usable = ctypes.c_uint64()
        size = ctypes.c_size_t(ctypes.sizeof(usable))
        result = query(
            b"hw.memsize_usable", ctypes.byref(usable), ctypes.byref(size),
            None, 0,
        )
        if (result == 0 and size.value == ctypes.sizeof(usable)
                and 0 < usable.value <= total):
            return total - usable.value
    except (OSError, AttributeError, ValueError):
        pass
    return 0


def memory_from_pages(total, page_size, stats, swap_used, pressure,
                      reserved=0):
    """Estimate Activity Monitor's RAM categories from Mach page counts.

    Anonymous non-purgeable pages approximate App Memory. File-backed and
    purgeable pages are treated as cached, not as committed app memory.
    Compressor storage uses physical occupied pages, never logical pages.
    """
    app = max(0, stats.internal_page_count - stats.purgeable_count)
    app *= page_size
    wired = stats.wire_count * page_size + reserved
    compressed = stats.compressor_page_count * page_size
    cached = (stats.external_page_count + stats.purgeable_count) * page_size
    used = app + wired + compressed
    if total <= 0 or page_size <= 0 or reserved < 0 or used > total:
        raise ValueError("Invalid physical memory snapshot")
    return MemorySnapshot(
        total=total,
        used=used,
        available=total - used,
        wired=wired,
        swap_used=swap_used,
        pressure=pressure,
        app_memory=app,
        compressed=compressed,
        cached=cached,
    )


class RUsageInfoV0(ctypes.Structure):
    """Layout of rusage_info_v0 from sys/resource.h."""

    _fields_ = (
        [("uuid", ctypes.c_uint8 * 16)]
        + [(name, ctypes.c_uint64) for name in (
            "user_time", "system_time", "pkg_idle_wkups",
            "interrupt_wkups", "pageins", "wired_size", "resident_size",
            "phys_footprint", "proc_start_abstime", "proc_exit_abstime",
        )]
    )


@lru_cache(maxsize=1)
def _proc_rusage_api():
    lib = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
    query = lib.proc_pid_rusage
    query.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
    query.restype = ctypes.c_int
    return query


def read_process_footprint(pid):
    """Read the kernel's attributed physical footprint, if accessible."""
    if sys.platform != "darwin":
        return None
    try:
        info = RUsageInfoV0()
        if _proc_rusage_api()(pid, 0, ctypes.byref(info)) == 0:
            return info.phys_footprint
    except (OSError, AttributeError, ValueError):
        pass
    return None


def format_group_footprint(records):
    """Do not present an incomplete sum as a complete footprint."""
    values = [r.footprint for r in records if r.footprint is not None]
    if not values:
        return "—"
    prefix = "≥ " if len(values) < len(records) else ""
    return prefix + format_process_memory(sum(values))


def read_memory_pressure():
    """Read macOS's discrete pressure signal when the sysctl is available.

    The sysctl is undocumented and can disappear on future macOS versions.
    Unknown results must be reported as unavailable, not as 'Normal'.
    """
    if sys.platform != "darwin":
        return "Unavailable"
    try:
        library = ctypes.util.find_library("c")
        if not library:
            return "Unavailable"
        libc = ctypes.CDLL(library, use_errno=True)
        sysctl = libc.sysctlbyname
        sysctl.argtypes = [
            ctypes.c_char_p,
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_size_t),
            ctypes.c_void_p,
            ctypes.c_size_t,
        ]
        sysctl.restype = ctypes.c_int
        level = ctypes.c_int32()
        size = ctypes.c_size_t(ctypes.sizeof(level))
        result = sysctl(
            b"kern.memorystatus_vm_pressure_level",
            ctypes.byref(level),
            ctypes.byref(size),
            None,
            0,
        )
        if result != 0 or size.value != ctypes.sizeof(level):
            return "Unavailable"
        return {1: "Normal", 2: "Warning", 4: "Critical"}.get(
            level.value, "Unavailable"
        )
    except (AttributeError, OSError, TypeError, ValueError):
        return "Unavailable"


def sample_memory():
    """Use one native snapshot; never silently substitute psutil.used."""
    mem = psutil.virtual_memory()
    swap = psutil.swap_memory()
    pressure = read_memory_pressure()
    stats = read_vm_statistics()
    if stats is not None:
        try:
            return memory_from_pages(
                mem.total, os.sysconf("SC_PAGE_SIZE"), stats, swap.used,
                pressure, reserved=read_reserved_memory(mem.total),
            )
        except (OSError, ValueError):
            pass
    return MemorySnapshot(
        mem.total, None, None, None, swap.used, pressure,
    )


def sample_processes(username, excluded_pid=None):
    """Collect only processes owned by the current account."""
    attributes = [
        "pid", "ppid", "name", "username", "memory_info",
        "create_time", "exe",
    ]
    records = []
    for process in psutil.process_iter(attributes, ad_value=None):
        try:
            data = process.info
            if data["username"] != username:
                continue
            if data["pid"] == excluded_pid:
                continue
            memory = data["memory_info"]
            if memory is None or data["create_time"] is None:
                continue
            records.append(ProcessRecord(
                pid=data["pid"],
                ppid=data["ppid"] or 0,
                name=data["name"] or f"PID {data['pid']}",
                username=data["username"],
                rss=memory.rss,
                created=data["create_time"],
                bundle_path=bundle_from_executable(data["exe"]),
                footprint=read_process_footprint(data["pid"]),
            ))
        except (psutil.NoSuchProcess, psutil.AccessDenied,
                psutil.ZombieProcess):
            continue
    return records


def group_processes(records, running_apps=None):
    """Group by real outer .app bundle, then by a bundled ancestor.

    Other processes stay separate; matching names alone are not identity.
    running_apps: {bundle_path: (application_name, application_pid)}
    """
    running_apps = running_apps or {}
    by_pid = {record.pid: record for record in records}
    groups = {}

    for record in records:
        bundle = record.bundle_path
        ancestor = record
        seen = {record.pid}
        while not bundle and ancestor.ppid in by_pid:
            if ancestor.ppid in seen:
                break
            seen.add(ancestor.ppid)
            ancestor = by_pid[ancestor.ppid]
            bundle = ancestor.bundle_path

        if bundle:
            key = "app:" + bundle
            default_name = Path(bundle).name[:-4]
            app_name, app_pid = running_apps.get(
                bundle, (default_name, 0)
            )
        else:
            key = f"process:{record.pid}:{record.created}"
            app_name, app_pid = record.name, 0

        if key not in groups:
            groups[key] = ProcessGroup(
                key=key,
                name=app_name,
                bundle_path=bundle,
                app_pid=app_pid,
            )
        group = groups[key]
        group.records.append(record)
        group.rss += record.rss

    for group in groups.values():
        group.records.sort(
            key=lambda item: (item.footprint is not None,
                              item.footprint or 0),
            reverse=True,
        )
    return sorted(
        groups.values(),
        key=lambda item: (item.missing_footprints < len(item.records),
                          item.footprint),
        reverse=True,
    )


def process_identity_matches(process, record, username):
    """Guard against PID reuse or a switch to another account."""
    try:
        return (
            process.pid == record.pid
            and abs(process.create_time() - record.created) < 0.01
            and process.username() == username
        )
    except (psutil.NoSuchProcess, psutil.AccessDenied,
            psutil.ZombieProcess):
        return False
