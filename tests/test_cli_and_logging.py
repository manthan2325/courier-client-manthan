import logging
from datetime import date, datetime, timezone
from unittest.mock import Mock

from courier_client.cli import main
from courier_client.client import FastShipClient
from courier_client.errors import CancellationNotAllowed, ShipmentNotFound
from courier_client.logging_utils import SensitiveDataFilter, redact_sensitive
from courier_client.models import Shipment, Tracking, TrackingEvent


def test_cli_track_success(capsys):
    mock_client = Mock()
    mock_client.__enter__ = Mock(return_value=mock_client)
    mock_client.__exit__ = Mock(return_value=False)
    mock_client.track.return_value = Tracking(
        awb="FS123456789",
        status="IN_TRANSIT",
        events=[
            TrackingEvent(
                ts=datetime(2026, 11, 22, 18, 10, tzinfo=timezone.utc),
                location="Bengaluru Hub",
                note="Arrived",
            )
        ],
        last_event="Arrived at Bengaluru Hub",
    )

    exit_code = main(["track", "FS123456789"], client_factory=lambda: mock_client)

    captured = capsys.readouterr()
    assert exit_code == 0
    assert (
        captured.out.strip()
        == "FS123456789 IN_TRANSIT Arrived at Bengaluru Hub (2026-11-22 18:10 UTC)"
    )


def test_cli_track_not_found_returns_1(capsys):
    mock_client = Mock()
    mock_client.__enter__ = Mock(return_value=mock_client)
    mock_client.__exit__ = Mock(return_value=False)
    mock_client.track.side_effect = ShipmentNotFound("FS000000000")

    exit_code = main(["track", "FS000000000"], client_factory=lambda: mock_client)

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "Error: AWB FS000000000 not found" in captured.err


def test_cli_cancel_success_and_error(capsys):
    mock_client = Mock()
    mock_client.__enter__ = Mock(return_value=mock_client)
    mock_client.__exit__ = Mock(return_value=False)
    mock_client.cancel.return_value = True

    exit_code = main(["cancel", "FS123456789"], client_factory=lambda: mock_client)
    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out.strip() == "Cancelled FS123456789"

    mock_client.cancel.side_effect = CancellationNotAllowed("Shipment already picked up")
    exit_code = main(["cancel", "FS123456789"], client_factory=lambda: mock_client)
    captured = capsys.readouterr()
    assert exit_code == 1
    assert "Error: Shipment already picked up" in captured.err


def test_cli_list_with_status(capsys):
    mock_client = Mock()
    mock_client.__enter__ = Mock(return_value=mock_client)
    mock_client.__exit__ = Mock(return_value=False)
    mock_client.iter_shipments.return_value = iter([
        Shipment(awb="FS100001", status="IN_TRANSIT", eta=date(2026, 12, 20)),
        Shipment(awb="FS100002", status="IN_TRANSIT", eta=date(2026, 12, 21)),
    ])

    exit_code = main(
        ["list", "--status", "IN_TRANSIT"],
        client_factory=lambda: mock_client,
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    lines = captured.out.strip().splitlines()
    assert lines == [
        "FS100001 IN_TRANSIT 2026-12-20",
        "FS100002 IN_TRANSIT 2026-12-21",
    ]
    mock_client.iter_shipments.assert_called_once_with(
        status="IN_TRANSIT",
        page_size=100,
    )


def test_cli_bad_usage_returns_2(capsys):
    assert main([]) == 2
    assert main(["track"]) == 2
    assert main(["unknown-cmd"]) == 2
    capsys.readouterr()


def test_request_logs_method_path_status_duration_and_request_id(caplog):
    client = FastShipClient(
        base_url="https://api.example.com",
        token="super-secret-token-123",
    )
    mock_response = Mock()
    mock_response.status_code = 200
    mock_response.headers = {}
    client.session.request = Mock(return_value=mock_response)

    with caplog.at_level(logging.INFO, logger="courier_client.client"):
        client.get("/v1/shipments/FS123456789/tracking")

    assert len(caplog.records) == 1
    msg = caplog.records[0].getMessage()
    assert "request_id=" in msg
    assert "method=GET" in msg
    assert "path=/v1/shipments/FS123456789/tracking" in msg
    assert "status=200" in msg
    assert "duration_ms=" in msg
    assert "super-secret-token-123" not in msg


def test_sensitive_data_redaction():
    raw = "Authorization: Bearer my-secret-jwt-token phone=+919876543210 alt=9876543210"
    redacted = redact_sensitive(raw)

    assert "my-secret-jwt-token" not in redacted
    assert "Bearer ********" in redacted
    assert "919876543210" not in redacted
    assert "9876543210" not in redacted
    assert "******3210" in redacted

    record = logging.LogRecord(
        name="courier_client.client",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="token Bearer abcdef12345 phone %s",
        args=("9876543210",),
        exc_info=None,
    )
    assert SensitiveDataFilter().filter(record) is True
    final_msg = record.getMessage()
    assert "abcdef12345" not in final_msg
    assert "9876543210" not in final_msg
    assert "Bearer ********" in final_msg
    assert "******3210" in final_msg
