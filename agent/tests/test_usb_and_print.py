"""Tests for the two channels that were reported but never enforceable:
files copied to removable media, and documents sent to a printer.
"""
from pathlib import Path

from src.collectors.printer import PrintSpoolerCollector
from src.collectors.usb import UsbCollector
from src.enforcement import Enforcer, Notifier
from src.event import Event


# --------------------------------------------------------------------- USB --
def _usb_collector(mount: Path) -> UsbCollector:
    """A collector treating `mount` as a pinned removable volume."""
    return UsbCollector(scan_contents=True, extra_mounts=[str(mount)])


def test_usb_reports_files_copied_onto_the_drive(tmp_path: Path):
    """The regression this fixes: a file copied to a stick produced no event."""
    drive = tmp_path / "USB"
    drive.mkdir()
    (drive / "already_there.txt").write_text("pre-existing")

    collector = _usb_collector(drive)
    assert collector.poll() == []  # pre-existing content is not a fresh copy

    (drive / "payroll_march.xlsx").write_text("net pay")
    events = collector.poll()

    assert len(events) == 1
    event = events[0]
    assert event.action == "file_copy"
    assert event.channel == "usb"          # what `destination: usb` policies match
    assert event.file_name == "payroll_march.xlsx"
    assert event.paths == [str(drive / "payroll_march.xlsx")]  # so BLOCK can quarantine
    assert event.files and event.files[0]["hash"]              # inventoried + hashed


def test_usb_reports_in_place_edits_on_the_drive(tmp_path: Path):
    drive = tmp_path / "USB"
    drive.mkdir()
    target = drive / "tax_return.pdf"
    target.write_text("v1")

    collector = _usb_collector(drive)
    collector.poll()

    target.write_text("v2 with more content")
    events = collector.poll()
    assert [e.action for e in events] == ["file_access"]
    assert events[0].channel == "usb"


def test_usb_insert_is_still_reported(tmp_path: Path):
    drive = tmp_path / "USB"
    collector = _usb_collector(drive)      # not mounted yet
    assert collector.poll() == []

    drive.mkdir()                          # "plugged in"
    (drive / "seed.txt").write_text("x")
    events = collector.poll()

    assert [e.action for e in events] == ["usb_insert"]
    assert events[0].channel == "usb"
    # Content present at insertion time arrived with the drive; it is primed,
    # not reported as copied by this user.
    assert collector.poll() == []


def test_usb_collector_survives_a_drive_yanked_mid_scan(tmp_path: Path):
    drive = tmp_path / "USB"
    drive.mkdir()
    collector = _usb_collector(drive)
    (drive / "a.txt").write_text("x")
    collector.poll()

    import shutil
    shutil.rmtree(drive)                   # pulled out without ejecting
    assert collector.poll() == []          # no crash, no phantom events


def test_usb_collector_is_available_without_psutil(monkeypatch, tmp_path: Path):
    """The old collector disabled itself entirely if psutil was missing."""
    monkeypatch.setattr("src.collectors.usb._HAS_PSUTIL", False)
    collector = UsbCollector(scan_contents=True, extra_mounts=[str(tmp_path)])
    assert collector.available is True


# ------------------------------------------------------------------- print --
class FakeSpooler:
    """Stands in for winspool / CUPS."""

    name = "fake"
    available = True

    def __init__(self, jobs=None):
        self.jobs = list(jobs or [])
        self.paused: list = []
        self.resumed: list = []
        self.cancelled: list = []

    def list_jobs(self):
        return list(self.jobs)

    def pause(self, printer, job_id):
        self.paused.append((printer, job_id))
        return True

    def resume(self, printer, job_id):
        self.resumed.append((printer, job_id))
        return True

    def cancel(self, printer, job_id):
        self.cancelled.append((printer, job_id))
        self.jobs = [j for j in self.jobs if j["job_id"] != job_id]
        return True


def _job(job_id=1, document="payroll_march.pdf", printer="HP LaserJet"):
    return {"printer": printer, "job_id": job_id, "document": document,
            "user": "alice", "pages": 3, "size": 40960}


def _spooler_collector(monkeypatch, spooler, **kwargs) -> PrintSpoolerCollector:
    monkeypatch.setattr("src.printing.get_spooler", lambda: spooler)
    return PrintSpoolerCollector(**kwargs)


def test_print_job_produces_a_printer_channel_event(monkeypatch):
    spooler = FakeSpooler()
    collector = _spooler_collector(monkeypatch, spooler, hold_jobs=False)
    assert collector.available is True

    spooler.jobs = [_job()]
    events = collector.poll()

    assert len(events) == 1
    event = events[0]
    assert event.action == "print"
    assert event.channel == "printer"      # what `destination: printer` matches
    assert event.file_name == "payroll_march.pdf"
    assert event.total_size_bytes == 40960
    assert event.files == [{"name": "payroll_march.pdf", "hash": None, "size": 40960}]

    assert collector.poll() == []          # the same job is not re-reported


def test_queue_backlog_at_startup_is_not_reported(monkeypatch):
    spooler = FakeSpooler(jobs=[_job()])
    collector = _spooler_collector(monkeypatch, spooler, hold_jobs=False)
    assert collector.poll() == []


def test_holding_pauses_the_job_and_records_the_handle(monkeypatch):
    spooler = FakeSpooler()
    collector = _spooler_collector(monkeypatch, spooler, hold_jobs=True)
    spooler.jobs = [_job(job_id=7)]

    event = collector.poll()[0]
    assert spooler.paused == [("HP LaserJet", 7)]
    assert event.meta["jobs"] == [{"printer": "HP LaserJet", "job_id": 7, "held": True}]


def test_held_job_is_released_if_no_decision_ever_arrives(monkeypatch):
    """Fail-open: an unreachable server must not leave the user unable to print."""
    spooler = FakeSpooler()
    collector = _spooler_collector(monkeypatch, spooler, hold_jobs=True,
                                   max_hold_seconds=0.0)
    spooler.jobs = [_job(job_id=9)]
    collector.poll()                       # held
    collector.poll()                       # hold expired
    assert spooler.resumed == [("HP LaserJet", 9)]


def test_release_all_clears_holds_on_shutdown(monkeypatch):
    spooler = FakeSpooler()
    collector = _spooler_collector(monkeypatch, spooler, hold_jobs=True)
    spooler.jobs = [_job(job_id=11)]
    collector.poll()
    assert collector.release_all() == 1
    assert spooler.resumed == [("HP LaserJet", 11)]


# ---------------------------------------------------- print job enforcement --
def _print_event(job_id=5, held=True):
    return Event(
        action="print", channel="printer", file_name="payroll.pdf",
        meta={"jobs": [{"printer": "HP LaserJet", "job_id": job_id, "held": held}]},
    )


def test_block_cancels_the_spooled_job(monkeypatch):
    spooler = FakeSpooler(jobs=[_job(job_id=5)])
    monkeypatch.setattr("src.printing.get_spooler", lambda: spooler)
    enforcer = Enforcer(enforcement_enabled=True, notifier=Notifier(enabled=False))

    result = enforcer.apply(
        [_print_event()],
        [{"index": 0, "action": "print", "response": "block", "reason": "Sensitive payroll"}],
    )

    assert spooler.cancelled == [("HP LaserJet", 5)]
    assert result.print_jobs_cancelled == 1


def test_allow_releases_the_held_job(monkeypatch):
    """An allow/log verdict still has to un-pause the document."""
    spooler = FakeSpooler(jobs=[_job(job_id=5)])
    monkeypatch.setattr("src.printing.get_spooler", lambda: spooler)
    enforcer = Enforcer(enforcement_enabled=True, notifier=Notifier(enabled=False))

    result = enforcer.apply(
        [_print_event()], [{"index": 0, "action": "print", "response": "allow"}]
    )

    assert spooler.resumed == [("HP LaserJet", 5)]
    assert spooler.cancelled == []
    assert result.print_jobs_released == 1


def test_monitor_only_mode_never_cancels(monkeypatch):
    spooler = FakeSpooler(jobs=[_job(job_id=5)])
    monkeypatch.setattr("src.printing.get_spooler", lambda: spooler)
    enforcer = Enforcer(enforcement_enabled=False, notifier=Notifier(enabled=False))

    enforcer.apply([_print_event()], [{"index": 0, "action": "print", "response": "block"}])

    assert spooler.cancelled == []
    assert spooler.resumed == [("HP LaserJet", 5)]  # released, not left hanging


def test_burst_of_print_jobs_cancels_every_job(monkeypatch):
    """Aggregation must not drop the spooler handles of the merged jobs."""
    from src.agent import aggregate_burst

    spooler = FakeSpooler()
    monkeypatch.setattr("src.printing.get_spooler", lambda: spooler)
    merged = aggregate_burst([_print_event(job_id=1), _print_event(job_id=2)])
    assert len(merged) == 1

    enforcer = Enforcer(enforcement_enabled=True, notifier=Notifier(enabled=False))
    result = enforcer.apply(
        merged, [{"index": 0, "action": "print", "response": "block"}]
    )
    assert sorted(j for _p, j in spooler.cancelled) == [1, 2]
    assert result.print_jobs_cancelled == 2


def test_usb_burst_keeps_every_path_and_file(tmp_path: Path):
    """A burst of USB copies must still quarantine and inventory every file."""
    from src.agent import aggregate_burst

    events = [
        Event(action="file_copy", channel="usb", file_name=f"p{i}.xlsx",
              paths=[f"/mnt/usb/p{i}.xlsx"],
              files=[{"name": f"p{i}.xlsx", "hash": f"h{i}", "size": 10}])
        for i in range(3)
    ]
    merged = aggregate_burst(events)
    assert len(merged) == 1
    assert len(merged[0].paths) == 3
    assert len(merged[0].files) == 3


# ------------------------------------------- external USB disks on Windows --
# Windows reports a self-powered external USB hard disk as DRIVE_FIXED, exactly
# like the internal system disk, because its media is sealed in. Trusting the
# drive type alone left the largest exfiltration device in a typical office
# unmonitored, so a "fixed" disk is asked which bus it is really on.

_REMOVABLE, _FIXED, _REMOTE, _CDROM = 2, 3, 4, 5
_USB, _SD, _SATA, _NVME = 0x07, 0x0C, 0x0B, 0x11


def _mask(*letters):
    return sum(1 << (ord(c) - ord("A")) for c in letters)


def _classify(drives: dict, buses: dict):
    """drives: {'C': drive_type}, buses: {'C': bus_type}"""
    return UsbCollector._classify_drives(
        _mask(*drives),
        lambda root: drives[root[0]],
        lambda letter: buses.get(letter),
    )


def test_external_usb_hard_disk_is_treated_as_removable():
    """The reported bug: copying to an external drive produced no event."""
    found = _classify({"C": _FIXED, "E": _FIXED}, {"C": _NVME, "E": _USB})
    assert found == {"E:\\"}


def test_usb_stick_still_detected_without_a_bus_query():
    """A flash stick reports DRIVE_REMOVABLE; no second question needed."""
    found = _classify({"C": _FIXED, "F": _REMOVABLE}, {"C": _SATA})
    assert found == {"F:\\"}


def test_internal_disks_are_left_alone():
    found = _classify({"C": _FIXED, "D": _FIXED}, {"C": _NVME, "D": _SATA})
    assert found == set()


def test_sd_card_in_a_builtin_reader_counts():
    found = _classify({"G": _FIXED}, {"G": _SD})
    assert found == {"G:\\"}


def test_network_and_optical_drives_are_ignored():
    found = _classify({"Z": _REMOTE, "D": _CDROM}, {})
    assert found == set()


def test_an_unanswerable_bus_query_does_not_promote_a_fixed_disk():
    """A drive that refuses the query stays unmonitored rather than being
    guessed at; pin it with usb_extra_mounts if it really is portable."""
    found = _classify({"C": _FIXED}, {})       # bus_type_of returns None
    assert found == set()


def test_bus_query_is_a_no_op_off_windows():
    assert UsbCollector._removable_windows() == set()
    assert UsbCollector._storage_bus_type("E") is None