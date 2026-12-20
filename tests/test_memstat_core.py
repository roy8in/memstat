"""Cross-platform tests for Mac-independent MemStat logic."""

import ctypes
import os
import sys
import unittest
from collections import namedtuple
from unittest.mock import Mock, patch

from memstat_core import (
    BYTES_PER_GIB,
    MemorySnapshot,
    RUsageInfoV0,
    VMStatistics64,
    ProcessRecord,
    bundle_from_executable,
    format_process_memory,
    format_group_footprint,
    group_processes,
    memory_from_pages,
    read_process_footprint,
    read_vm_statistics,
    sample_memory,
    process_identity_matches,
    sample_processes,
)


class MemoryTests(unittest.TestCase):
    def test_used_percent_uses_displayed_used_value(self):
        snapshot = MemorySnapshot(
            total=24 * BYTES_PER_GIB,
            used=9 * BYTES_PER_GIB,
            available=12 * BYTES_PER_GIB,
            wired=0,
            swap_used=0,
            pressure="Normal",
        )
        self.assertEqual(snapshot.used_percent, 37.5)

    def test_zero_total(self):
        snapshot = MemorySnapshot(0, 0, 0, 0, 0, "Unavailable")
        self.assertIsNone(snapshot.used_percent)

    def test_apple_silicon_memory_accounting(self):
        page_size = 16384
        per_gib = BYTES_PER_GIB // page_size
        stats = VMStatistics64(
            active_count=3 * per_gib,
            inactive_count=6 * per_gib,
            wire_count=2 * per_gib,
            internal_page_count=8 * per_gib,
            purgeable_count=per_gib,
            external_page_count=2 * per_gib,
            compressor_page_count=2 * per_gib,
            total_uncompressed_pages_in_compressor=5 * per_gib,
        )
        snapshot = memory_from_pages(
            16 * BYTES_PER_GIB, page_size, stats, BYTES_PER_GIB, "Normal"
        )
        self.assertEqual(snapshot.app_memory, 7 * BYTES_PER_GIB)
        self.assertEqual(snapshot.compressed, 2 * BYTES_PER_GIB)
        self.assertEqual(snapshot.cached, 3 * BYTES_PER_GIB)
        self.assertEqual(snapshot.used, 11 * BYTES_PER_GIB)
        self.assertEqual(snapshot.available, 5 * BYTES_PER_GIB)
        self.assertEqual(snapshot.used_percent, 68.75)
        self.assertEqual(snapshot.swap_used, BYTES_PER_GIB)

    def test_reserved_memory(self):
        stats = VMStatistics64(wire_count=2, internal_page_count=4)
        snapshot = memory_from_pages(100, 10, stats, 0, "Normal", 10)
        self.assertEqual(snapshot.wired, 30)
        self.assertEqual(snapshot.used, 70)

    def test_failed_native_query_does_not_use_psutil_used(self):
        with patch('memstat_core.read_vm_statistics', return_value=None):
            snapshot = sample_memory()
        self.assertIsNone(snapshot.used)
        self.assertIsNone(snapshot.used_percent)
        self.assertIsNone(snapshot.compressed)

    def test_impossible_memory_total(self):
        stats = VMStatistics64(wire_count=10)
        with self.assertRaises(ValueError):
            memory_from_pages(100, 16, stats, 0, "Normal")

    def test_native_layouts(self):
        self.assertEqual(ctypes.sizeof(VMStatistics64), 160)
        self.assertEqual(VMStatistics64.internal_page_count.offset, 140)
        self.assertEqual(ctypes.sizeof(RUsageInfoV0), 96)
        self.assertEqual(RUsageInfoV0.phys_footprint.offset, 72)

    @unittest.skipUnless(sys.platform == "darwin", "macOS native API")
    def test_real_macos_collectors(self):
        stats = read_vm_statistics()
        self.assertIsNotNone(stats)
        memory = sample_memory()
        self.assertIsNotNone(memory.used_percent)
        self.assertGreater(memory.used, 0)
        self.assertLessEqual(memory.used, memory.total)
        self.assertEqual(
            memory.used,
            memory.app_memory + memory.wired + memory.compressed,
        )
        self.assertGreater(read_process_footprint(os.getpid()), 0)

    def test_binary_units(self):
        self.assertEqual(format_process_memory(BYTES_PER_GIB), '1.0 GiB')


class GroupingTests(unittest.TestCase):
    @staticmethod
    def make_record(pid, ppid, name, rss, bundle="", created=1.0,
                    footprint=None):
        return ProcessRecord(
            pid, ppid, name, "user", rss, created, bundle, footprint
        )

    def test_executable_path_picks_outer_app_bundle(self):
        path = (
            '/Applications/Google Chrome.app/Contents/Frameworks/'
            'Google Chrome Helper.app/Contents/MacOS/Helper'
        )
        self.assertEqual(
            bundle_from_executable(path), '/Applications/Google Chrome.app'
        )

    def test_bundle_groups_chrome_helper_and_parentless_helper(self):
        bundle = '/Applications/Google Chrome.app'
        records = [
            self.make_record(10, 1, 'Google Chrome', 100, bundle),
            self.make_record(11, 10, 'Google Chrome Helper', 200),
            self.make_record(12, 1, 'Google Chrome Helper', 300, bundle),
        ]
        groups = group_processes(records, {bundle: ('Google Chrome', 10)})
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].rss, 600)
        self.assertEqual(groups[0].app_pid, 10)
        self.assertEqual(len(groups[0].records), 3)

    def test_footprint_ranking_not_rss(self):
        a = self.make_record(10, 1, 'A', 900, footprint=100)
        b = self.make_record(11, 1, 'B', 100, footprint=900)
        c = self.make_record(12, 1, 'C', 9999)
        groups = group_processes([a, b, c])
        self.assertEqual([g.name for g in groups], ['B', 'A', 'C'])

    def test_partial_group_footprint(self):
        a = self.make_record(10, 1, 'A', 900, footprint=BYTES_PER_GIB)
        b = self.make_record(11, 1, 'B', 100)
        self.assertEqual(format_group_footprint([a, b]), '≥ 1.0 GiB')
        self.assertEqual(format_group_footprint([b]), '—')
        self.assertEqual(format_group_footprint([a]), '1.0 GiB')

    def test_unrelated_same_named_processes_do_not_merge(self):
        records = [
            self.make_record(1, 0, 'Worker', 250),
            self.make_record(2, 0, 'Worker', 200),
        ]
        self.assertEqual(len(group_processes(records)), 2)

    def test_cyclic_ppid_terminates(self):
        records = [
            self.make_record(1, 2, 'A', 100),
            self.make_record(2, 1, 'B', 200),
        ]
        self.assertEqual(len(group_processes(records)), 2)

    def test_identity_rejects_reused_pid(self):
        record = self.make_record(10, 1, 'Chrome', 100, created=1.0)
        process = Mock(pid=10)
        process.create_time.return_value = 2.0
        process.username.return_value = 'user'
        self.assertFalse(process_identity_matches(process, record, 'user'))

    def test_identity_accepts_matching_pid_and_start_time(self):
        record = self.make_record(10, 1, 'Chrome', 100, created=1.0)
        process = Mock(pid=10)
        process.create_time.return_value = 1.0
        process.username.return_value = 'user'
        self.assertTrue(process_identity_matches(process, record, 'user'))

    def test_user_filter_and_self_exclusion(self):
        memory = namedtuple('Mem', 'rss')(100)
        sample = {
            'pid': 8, 'ppid': 1, 'name': 'Other', 'username': 'user',
            'memory_info': memory, 'create_time': 100.0, 'exe': None,
        }
        other = dict(sample, pid=10, username='somebody-else')
        own = dict(sample, pid=11, name='MemStat')
        processes = [Mock(info=sample), Mock(info=other), Mock(info=own)]
        with patch('memstat_core.psutil.process_iter', return_value=processes):
            records = sample_processes('user', excluded_pid=11)
        self.assertEqual([record.pid for record in records], [8])


if __name__ == '__main__':
    unittest.main()
