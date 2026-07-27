"""Collector unit tests (stdlib-only, no network)."""
from pathlib import Path

from src.collectors.filesystem import FilesystemCollector
from src.collectors.limited import EmailCollector, PrintCollector
from src.event import Event


def test_filesystem_detects_new_and_modified(tmp_path: Path):
    c = FilesystemCollector([str(tmp_path)])
    assert c.poll() == []  # nothing new yet

    f = tmp_path / "payroll_march.txt"
    f.write_text("net pay")
    created = c.poll()
    assert len(created) == 1 and created[0].action == "file_copy"
    assert created[0].file_name == "payroll_march.txt"

    f.write_text("net pay updated with more content")
    modified = c.poll()
    assert len(modified) == 1 and modified[0].action == "file_access"


def test_cloud_folder_marks_cloud_upload(tmp_path: Path):
    cloud = tmp_path / "OneDrive"
    cloud.mkdir()
    c = FilesystemCollector([], [str(cloud)])
    (cloud / "tax_return.pdf").write_text("x")
    events = c.poll()
    assert len(events) == 1
    assert events[0].action == "cloud_upload" and events[0].channel == "cloud"


def test_print_and_email_drop_folders(tmp_path: Path):
    pf, ef = tmp_path / "print", tmp_path / "email"
    pf.mkdir(); ef.mkdir()
    pc, ec = PrintCollector(str(pf)), EmailCollector(str(ef))
    (pf / "invoice.pdf").write_text("x")
    (ef / "statement.pdf").write_text("x")
    assert pc.poll()[0].action == "print"
    assert ec.poll()[0].action == "email_attachment"


def test_disabled_collectors_are_safe(tmp_path: Path):
    # No folders -> filesystem collector inactive but poll() is harmless.
    c = FilesystemCollector([])
    assert c.available is False
    assert c.poll() == []


def test_event_payload_drops_none():
    p = Event(action="clipboard", file_name=None).to_payload()
    assert "file_name" not in p
    assert p["action"] == "clipboard"


# --- burst aggregation -------------------------------------------------------

def test_aggregate_burst_merges_same_action_and_channel():
    """Volume must survive: 60 copied files become one event of file_count=60."""
    from src.agent import aggregate_burst

    events = [
        Event(action="file_copy", channel="usb", file_count=1,
              total_size_bytes=7000, sensitivity_score=0.8 if i % 2 else 0.0,
              recent_sensitive_count=i, file_name=f"payroll_{i}.xlsx")
        for i in range(60)
    ]
    merged = aggregate_burst(events)
    assert len(merged) == 1
    b = merged[0]
    assert b.file_count == 60
    assert b.total_size_bytes == 60 * 7000
    assert b.sensitivity_score == 0.8          # most sensitive file wins
    assert b.recent_sensitive_count == 59      # highest observed
    assert "more" in b.file_name


def test_aggregate_burst_keeps_channels_separate():
    from src.agent import aggregate_burst

    events = [
        Event(action="file_copy", channel="usb", file_name="a.xlsx"),
        Event(action="file_copy", channel="usb", file_name="b.xlsx"),
        Event(action="cloud_upload", channel="cloud", file_name="c.xlsx"),
    ]
    merged = aggregate_burst(events)
    by_channel = {e.channel: e for e in merged}
    assert set(by_channel) == {"usb", "cloud"}
    assert by_channel["usb"].file_count == 2
    assert by_channel["cloud"].file_count == 1


def test_aggregate_burst_passes_through_small_batches():
    from src.agent import aggregate_burst

    assert aggregate_burst([]) == []
    one = [Event(action="print", channel="printer")]
    assert aggregate_burst(one) == one
