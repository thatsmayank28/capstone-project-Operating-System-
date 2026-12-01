"""Automated tests for OSim: valid, invalid, boundary and integration cases."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from osrm import scheduler, memory, deadlock, storage, bash_bridge, analysis  # noqa: E402
from osrm import validators as v  # noqa: E402
from osrm.validators import ValidationError  # noqa: E402

TEXTBOOK_CPU = [
    {"pid": "P1", "arrival": 0, "burst": 24, "priority": 0},
    {"pid": "P2", "arrival": 0, "burst": 3, "priority": 0},
    {"pid": "P3", "arrival": 0, "burst": 3, "priority": 0},
]
REFS = [7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2, 1, 2, 0, 1, 7, 0, 1]
MAXM = [[7, 5, 3], [3, 2, 2], [9, 0, 2], [2, 2, 2], [4, 3, 3]]
ALLOC = [[0, 1, 0], [2, 0, 0], [3, 0, 2], [2, 1, 1], [0, 0, 2]]
QUEUE = [98, 183, 37, 122, 14, 124, 65, 67]


def P(pid, arrival, burst, priority=0):
    return {"pid": pid, "arrival": arrival, "burst": burst, "priority": priority}


def run_osim(args, stdin="", env_extra=None):
    env = dict(os.environ)
    env["OSIM_LOG"] = os.path.join(tempfile.gettempdir(), "osim_test.log")
    env.update(env_extra or {})
    return subprocess.run([sys.executable, os.path.join(ROOT, "osim.py"), *args],
                          input=stdin, capture_output=True, text=True, timeout=60, env=env)


# =============================================================== VALID - scheduling
class TestSchedulingValid(unittest.TestCase):
    def test_fcfs_textbook_average_wait(self):
        self.assertAlmostEqual(scheduler.fcfs(TEXTBOOK_CPU)["avg_waiting"], 17.0)

    def test_sjf_textbook_average_wait(self):
        self.assertAlmostEqual(scheduler.sjf(TEXTBOOK_CPU)["avg_waiting"], 3.0)

    def test_rr_textbook_average_wait(self):
        self.assertAlmostEqual(scheduler.round_robin(TEXTBOOK_CPU, 4)["avg_waiting"], 17 / 3, places=2)

    def test_fcfs_gantt_order(self):
        g = scheduler.fcfs(TEXTBOOK_CPU)["gantt"]
        self.assertEqual([x[0] for x in g], ["P1", "P2", "P3"])

    def test_sjf_gantt_order(self):
        g = scheduler.sjf(TEXTBOOK_CPU)["gantt"]
        self.assertEqual([x[0] for x in g], ["P2", "P3", "P1"])

    def test_srtf_preempts_on_shorter_arrival(self):
        res = scheduler.srtf([P("A", 0, 8), P("B", 1, 2)])
        self.assertEqual(res["gantt"][:3], [("A", 0, 1), ("B", 1, 3), ("A", 3, 10)])

    def test_priority_lower_number_first(self):
        res = scheduler.priority([P("A", 0, 3, 5), P("B", 0, 3, 1)])
        self.assertEqual(res["gantt"][0][0], "B")

    def test_turnaround_equals_wait_plus_burst(self):
        for r in scheduler.run_all([P("A", 0, 5), P("B", 2, 3), P("C", 4, 1)], 2):
            for row in r["processes"].values():
                self.assertEqual(row["turnaround"], row["waiting"] + row["burst"])

    def test_all_algorithms_complete_every_process(self):
        procs = [P("A", 0, 5, 2), P("B", 1, 3, 1), P("C", 2, 4, 3)]
        for r in scheduler.run_all(procs, 3):
            self.assertEqual(set(r["processes"]), {"A", "B", "C"})

    def test_total_run_time_equals_total_burst(self):
        procs = [P("A", 0, 5), P("B", 1, 3), P("C", 2, 4)]
        for r in scheduler.run_all(procs, 2):
            run = sum(e - s for pid, s, e in r["gantt"] if pid != "idle")
            self.assertEqual(run, 12)

    def test_response_time_rr(self):
        res = scheduler.round_robin(TEXTBOOK_CPU, 4)
        self.assertEqual(res["processes"]["P3"]["response"], 7)  # P1 0-4, P2 4-7, P3 starts at 7

    def test_cpu_utilization_full_when_no_gaps(self):
        self.assertAlmostEqual(scheduler.fcfs(TEXTBOOK_CPU)["cpu_utilization"], 100.0)

    def test_srtf_never_worse_than_fcfs_on_wait(self):
        procs = [P("A", 0, 10), P("B", 1, 2), P("C", 2, 1), P("D", 3, 4)]
        self.assertLessEqual(scheduler.srtf(procs)["avg_waiting"], scheduler.fcfs(procs)["avg_waiting"])


# ============================================================ BOUNDARY - scheduling
class TestSchedulingBoundary(unittest.TestCase):
    def test_single_process(self):
        for r in scheduler.run_all([P("A", 0, 5)], 2):
            self.assertEqual(r["avg_waiting"], 0)
            self.assertEqual(r["context_switches"], 0)

    def test_idle_gap_at_start(self):
        res = scheduler.fcfs([P("A", 5, 3)])
        self.assertEqual(res["gantt"][0], ("idle", 0, 5))
        self.assertEqual(res["processes"]["A"]["waiting"], 0)

    def test_idle_gap_in_middle(self):
        res = scheduler.fcfs([P("A", 0, 2), P("B", 10, 2)])
        self.assertIn(("idle", 2, 10), res["gantt"])
        self.assertLess(res["cpu_utilization"], 100)

    def test_rr_idle_gap(self):
        res = scheduler.round_robin([P("A", 0, 2), P("B", 9, 2)], 4)
        self.assertEqual(res["processes"]["B"]["completion"], 11)

    def test_srtf_idle_gap(self):
        res = scheduler.srtf([P("A", 3, 2)])
        self.assertEqual(res["processes"]["A"]["completion"], 5)

    def test_quantum_one(self):
        res = scheduler.round_robin([P("A", 0, 3), P("B", 0, 3)], 1)
        self.assertEqual(res["context_switches"], 5)

    def test_quantum_larger_than_all_bursts_equals_fcfs(self):
        a = scheduler.round_robin(TEXTBOOK_CPU, 100)["avg_waiting"]
        self.assertAlmostEqual(a, scheduler.fcfs(TEXTBOOK_CPU)["avg_waiting"])

    def test_burst_of_one(self):
        self.assertEqual(scheduler.sjf([P("A", 0, 1)])["makespan"], 1)

    def test_tie_break_is_deterministic(self):
        procs = [P("B", 0, 4), P("A", 0, 4)]
        self.assertEqual(scheduler.sjf(procs)["gantt"][0][0], "A")

    def test_large_burst(self):
        self.assertEqual(scheduler.srtf([P("A", 0, 2000)])["makespan"], 2000)


# ========================================================================== memory
class TestMemoryValid(unittest.TestCase):
    def test_fifo_textbook(self):
        self.assertEqual(memory.fifo(REFS, 3)["faults"], 15)

    def test_lru_textbook(self):
        self.assertEqual(memory.lru(REFS, 3)["faults"], 12)

    def test_opt_textbook(self):
        self.assertEqual(memory.opt(REFS, 3)["faults"], 9)

    def test_opt_is_lower_bound(self):
        for n in range(1, 8):
            o = memory.opt(REFS, n)["faults"]
            self.assertLessEqual(o, memory.fifo(REFS, n)["faults"])
            self.assertLessEqual(o, memory.lru(REFS, n)["faults"])

    def test_belady_anomaly_for_fifo(self):
        s = analysis.BELADY
        self.assertEqual(memory.fifo(s, 3)["faults"], 9)
        self.assertEqual(memory.fifo(s, 4)["faults"], 10)

    def test_lru_has_no_belady_anomaly(self):
        s = analysis.BELADY
        self.assertLessEqual(memory.lru(s, 4)["faults"], memory.lru(s, 3)["faults"])

    def test_hits_plus_faults(self):
        r = memory.lru(REFS, 3)
        self.assertEqual(r["hits"] + r["faults"], len(REFS))

    def test_hit_ratio(self):
        self.assertAlmostEqual(memory.fifo(REFS, 3)["hit_ratio"], 5 / 20)

    def test_trace_length_and_evictions(self):
        r = memory.fifo(REFS, 3)
        self.assertEqual(len(r["trace"]), 20)
        self.assertEqual(sum(1 for t in r["trace"] if t["evicted"] is not None), 12)

    def test_best_fit_textbook(self):
        r = memory.best_fit([100, 500, 200, 300, 600], [212, 417, 112, 426])
        self.assertEqual((r["placed"], r["internal_fragmentation"]), (4, 433))

    def test_first_fit_leaves_one_unplaced(self):
        r = memory.first_fit([100, 500, 200, 300, 600], [212, 417, 112, 426])
        self.assertEqual(r["unplaced"], 1)

    def test_worst_fit_leaves_one_unplaced(self):
        r = memory.worst_fit([100, 500, 200, 300, 600], [212, 417, 112, 426])
        self.assertEqual(r["unplaced"], 1)


class TestMemoryBoundary(unittest.TestCase):
    def test_one_frame_faults_on_every_change(self):
        self.assertEqual(memory.fifo([1, 2, 1, 2], 1)["faults"], 4)

    def test_one_frame_repeated_page(self):
        self.assertEqual(memory.lru([5, 5, 5], 1)["faults"], 1)

    def test_frames_at_least_distinct_pages(self):
        for fn in (memory.fifo, memory.lru, memory.opt):
            self.assertEqual(fn(REFS, 8)["faults"], len(set(REFS)))

    def test_single_reference(self):
        self.assertEqual(memory.opt([3], 2)["faults"], 1)

    def test_page_zero_is_valid(self):
        self.assertEqual(memory.fifo([0, 0], 1)["faults"], 1)

    def test_process_exactly_partition_size(self):
        r = memory.best_fit([100], [100])
        self.assertEqual(r["internal_fragmentation"], 0)

    def test_process_larger_than_every_partition(self):
        r = memory.first_fit([10, 20], [30])
        self.assertEqual(r["unplaced"], 1)

    def test_more_processes_than_partitions(self):
        r = memory.first_fit([50], [10, 10])
        self.assertEqual((r["placed"], r["unplaced"]), (1, 1))


# ======================================================================== deadlock
class TestDeadlock(unittest.TestCase):
    def test_safe_sequence_textbook(self):
        r = deadlock.is_safe([3, 3, 2], MAXM, ALLOC)
        self.assertTrue(r["safe"])
        self.assertEqual(r["sequence"], [1, 3, 4, 0, 2])

    def test_need_matrix(self):
        self.assertEqual(deadlock.need_matrix(MAXM, ALLOC)[0], [7, 4, 3])

    def test_unsafe_state(self):
        r = deadlock.is_safe([0, 0, 0], MAXM, ALLOC)
        self.assertFalse(r["safe"])
        self.assertTrue(r["stuck"])

    def test_request_granted(self):
        r = deadlock.request_resources(1, [1, 0, 2], [3, 3, 2], MAXM, ALLOC)
        self.assertTrue(r["granted"])

    def test_request_denied_unsafe(self):
        r = deadlock.request_resources(4, [3, 3, 0], [3, 3, 2], MAXM, ALLOC)
        self.assertFalse(r["granted"])
        self.assertIn("UNSAFE", r["reason"])

    def test_request_must_wait(self):
        r = deadlock.request_resources(0, [7, 4, 3], [3, 3, 2], MAXM, ALLOC)
        self.assertFalse(r["granted"])
        self.assertIn("wait", r["reason"])

    def test_request_exceeds_claim(self):
        r = deadlock.request_resources(2, [7, 0, 0], [3, 3, 2], MAXM, ALLOC)
        self.assertIn("maximum", r["reason"])

    def test_zero_request_is_granted(self):
        self.assertTrue(deadlock.request_resources(0, [0, 0, 0], [3, 3, 2], MAXM, ALLOC)["granted"])

    def test_request_does_not_mutate_state(self):
        avail, alloc = [3, 3, 2], [row[:] for row in ALLOC]
        deadlock.request_resources(1, [1, 0, 2], avail, MAXM, alloc)
        self.assertEqual((avail, alloc), ([3, 3, 2], ALLOC))

    def test_detection_no_deadlock(self):
        al = [[0, 1, 0], [2, 0, 0], [3, 0, 3], [2, 1, 1], [0, 0, 2]]
        rq = [[0, 0, 0], [2, 0, 2], [0, 0, 0], [1, 0, 0], [0, 0, 2]]
        self.assertFalse(deadlock.detect([0, 0, 0], al, rq)["deadlocked"])

    def test_detection_finds_deadlock(self):
        al = [[0, 1, 0], [2, 0, 0], [3, 0, 3], [2, 1, 1], [0, 0, 2]]
        rq = [[0, 0, 0], [2, 0, 2], [0, 0, 1], [1, 0, 0], [0, 0, 2]]
        r = deadlock.detect([0, 0, 0], al, rq)
        self.assertEqual(r["processes"], [1, 2, 3, 4])

    def test_single_process_safe(self):
        self.assertTrue(deadlock.is_safe([1], [[1]], [[0]])["safe"])


# ========================================================================= storage
class TestStorage(unittest.TestCase):
    def test_textbook_totals(self):
        got = {n: f(QUEUE, 53, 200)["movement"] for n, f in storage.DISK.values()}
        self.assertEqual(got, {"FCFS": 640, "SSTF": 236, "SCAN": 331, "C-SCAN": 382,
                               "LOOK": 299, "C-LOOK": 322})

    def test_sstf_order(self):
        self.assertEqual(storage.sstf(QUEUE, 53, 200)["order"][:3], [65, 67, 37])

    def test_every_request_served_once(self):
        for _, (_n, f) in storage.DISK.items():
            self.assertEqual(sorted(f(QUEUE, 53, 200)["order"]), sorted(QUEUE))

    def test_look_not_worse_than_scan(self):
        self.assertLessEqual(storage.look(QUEUE, 53, 200)["movement"],
                             storage.scan(QUEUE, 53, 200)["movement"])

    def test_scan_down_direction(self):
        self.assertEqual(storage.scan(QUEUE, 53, 200, "down")["movement"], 236)

    def test_head_at_zero(self):
        self.assertEqual(storage.fcfs([10], 0, 200)["movement"], 10)

    def test_head_at_last_cylinder(self):
        self.assertEqual(storage.scan([10], 199, 200)["movement"], 189)

    def test_duplicate_requests(self):
        r = storage.fcfs([50, 50, 50], 50, 200)
        self.assertEqual(r["movement"], 0)

    def test_single_request(self):
        for _, (_n, f) in storage.DISK.items():
            self.assertEqual(len(f([75], 50, 200)["order"]), 1)

    def test_request_equal_to_head(self):
        self.assertEqual(storage.sstf([53], 53, 200)["movement"], 0)


# ======================================================================= validation
class TestValidationInvalid(unittest.TestCase):
    def bad(self, fn, *args):
        with self.assertRaises(ValidationError):
            fn(*args)

    def test_empty_process_list(self):
        self.bad(v.validate_processes, [])

    def test_not_a_list(self):
        self.bad(v.validate_processes, "abc")

    def test_burst_zero(self):
        self.bad(v.validate_processes, [P("A", 0, 0)])

    def test_negative_burst(self):
        self.bad(v.validate_processes, [P("A", 0, -3)])

    def test_negative_arrival(self):
        self.bad(v.validate_processes, [P("A", -1, 3)])

    def test_negative_priority(self):
        self.bad(v.validate_processes, [P("A", 0, 3, -1)])

    def test_duplicate_pid(self):
        self.bad(v.validate_processes, [P("A", 0, 3), P("A", 1, 2)])

    def test_empty_pid(self):
        self.bad(v.validate_processes, [P("  ", 0, 3)])

    def test_text_burst(self):
        self.bad(v.validate_processes, [{"pid": "A", "arrival": 0, "burst": "abc"}])

    def test_float_burst(self):
        self.bad(v.validate_processes, [{"pid": "A", "arrival": 0, "burst": 2.5}])

    def test_boolean_burst(self):
        self.bad(v.validate_processes, [{"pid": "A", "arrival": 0, "burst": True}])

    def test_too_many_processes(self):
        self.bad(v.validate_processes, [P(f"P{i}", 0, 1) for i in range(101)])

    def test_quantum_zero(self):
        self.bad(v.validate_quantum, 0)

    def test_frames_zero(self):
        self.bad(v.validate_frames, 0)

    def test_frames_65(self):
        self.bad(v.validate_frames, 65)

    def test_empty_reference_string(self):
        self.bad(v.validate_reference_string, [])

    def test_negative_page(self):
        self.bad(v.validate_reference_string, [1, -2])

    def test_junk_reference_string(self):
        self.bad(v.validate_reference_string, "1 2 x")

    def test_zero_partition(self):
        self.bad(v.validate_sizes, [100, 0], "partition")

    def test_mismatched_matrix_rows(self):
        self.bad(v.validate_banker, [1, 1], [[1, 1]], [[0, 0], [0, 0]])

    def test_short_matrix_row(self):
        self.bad(v.validate_banker, [1, 1], [[1]], [[0]])

    def test_allocation_exceeds_max(self):
        self.bad(v.validate_banker, [1], [[1]], [[2]])

    def test_negative_available(self):
        self.bad(v.validate_banker, [-1], [[1]], [[0]])

    def test_request_bad_process_index(self):
        self.bad(v.validate_request, 9, [0, 0, 0], 5, 3)

    def test_request_wrong_length(self):
        self.bad(v.validate_request, 0, [1, 1], 5, 3)

    def test_cylinder_out_of_range(self):
        self.bad(v.validate_disk, [250], 53, 200)

    def test_head_out_of_range(self):
        self.bad(v.validate_disk, [10], 200, 200)

    def test_empty_disk_queue(self):
        self.bad(v.validate_disk, [], 0, 200)

    def test_one_cylinder_disk(self):
        self.bad(v.validate_disk, [0], 0, 1)

    def test_missing_dataset_file(self):
        self.bad(v.load_dataset, "/no/such/file.json")

    def test_corrupt_json(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            fh.write("{not json")
        self.addCleanup(os.remove, fh.name)
        self.bad(v.load_dataset, fh.name)

    def test_dataset_missing_section(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump({"processes": [P("A", 0, 1)]}, fh)
        self.addCleanup(os.remove, fh.name)
        self.bad(v.load_dataset, fh.name)


class TestValidationValid(unittest.TestCase):
    def test_numeric_strings_accepted(self):
        out = v.validate_processes([{"pid": "A", "arrival": "2", "burst": "3"}])
        self.assertEqual((out[0]["arrival"], out[0]["burst"]), (2, 3))

    def test_reference_string_text(self):
        self.assertEqual(v.validate_reference_string("1, 2 3"), [1, 2, 3])

    def test_sample_dataset_loads(self):
        d = v.load_dataset(os.path.join(ROOT, "data", "sample_input.json"))
        self.assertEqual(len(d["processes"]), 5)


# ====================================================================== integration
class TestIntegration(unittest.TestCase):
    def test_auto_exit_code_zero(self):
        with tempfile.TemporaryDirectory() as out:
            r = run_osim(["--auto", "--outdir", out])
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(os.path.isfile(os.path.join(out, "traces", "cpu_trace.txt")))
            self.assertTrue(os.path.isfile(os.path.join(out, "charts", "cpu_avg_waiting.png")))

    def test_bad_dataset_exit_code_two(self):
        r = run_osim(["--data", "/no/such.json"])
        self.assertEqual(r.returncode, 2)
        self.assertIn("error", r.stderr)

    def test_eof_on_stdin_is_clean(self):
        r = run_osim([], stdin="")
        self.assertEqual(r.returncode, 0)
        self.assertIn("Input closed", r.stdout)

    def test_exit_option(self):
        r = run_osim([], stdin="0\n")
        self.assertEqual(r.returncode, 0)
        self.assertIn("Goodbye", r.stdout)

    def test_menu_rejects_bad_choice_then_recovers(self):
        r = run_osim([], stdin="abc\n99\n0\n")
        self.assertEqual(r.returncode, 0)
        self.assertGreaterEqual(r.stdout.count("!"), 2)

    def test_bad_manual_entry_then_recovery(self):
        r = run_osim([], stdin="1\n2\n1\nA 0 0 1\nA 0 5 1\n1\n0\n")
        self.assertEqual(r.returncode, 0)
        self.assertIn("burst must be > 0", r.stdout)
        self.assertIn("== CPU scheduling: FCFS ==", r.stdout)

    def test_manual_disk_out_of_range_then_recovery(self):
        r = run_osim([], stdin="5\n2\n100\n10\n500\n20 30\n1\n0\n")
        self.assertIn("outside", r.stdout)
        self.assertIn("Total head movement", r.stdout)

    def test_deadlock_menu_request(self):
        r = run_osim([], stdin="4\n2\n1 1 0 2\n0\n")
        self.assertIn("GRANTED", r.stdout)

    def test_activity_log_is_written(self):
        log = os.path.join(tempfile.gettempdir(), "osim_integration.log")
        if os.path.exists(log):
            os.remove(log)
        run_osim([], stdin="0\n", env_extra={"OSIM_LOG": log})
        with open(log) as fh:
            self.assertIn("interactive session", fh.read())

    def test_bash_sysinfo(self):
        info = bash_bridge.sysinfo()
        self.assertGreaterEqual(info["cpu_cores"], 1)
        self.assertGreater(info["mem_total_mb"], 0)

    def test_bash_missing_script(self):
        with self.assertRaises(bash_bridge.BashError):
            bash_bridge.run_script("nope.sh")

    def test_bash_log_summary_empty_log_fails(self):
        with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
            pass
        self.addCleanup(os.remove, fh.name)
        with self.assertRaises(bash_bridge.BashError):
            bash_bridge.log_summary(fh.name)

    def test_bash_log_summary_counts(self):
        with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
            fh.write("2026-01-01 | INFO | osim | a\n2026-01-01 | ERROR | osim | b\n")
        self.addCleanup(os.remove, fh.name)
        out = bash_bridge.log_summary(fh.name)
        self.assertIn("ERROR_count=1", out)
        self.assertIn("INFO_count=1", out)

    def test_random_workload_is_reproducible(self):
        self.assertEqual(analysis.random_workload(3), analysis.random_workload(3))


if __name__ == "__main__":
    unittest.main()
