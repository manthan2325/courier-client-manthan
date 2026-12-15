import argparse
import logging
import sys
from datetime import timezone
from typing import Callable, Optional, Sequence

from .client import FastShipClient
from .errors import CourierError
from .logging_utils import configure_logging


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="courier",
        description="FastShip courier operations CLI",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    track_parser = subparsers.add_parser(
        "track",
        help="Track a shipment by AWB",
    )
    track_parser.add_argument("awb", help="Shipment AWB number")

    cancel_parser = subparsers.add_parser(
        "cancel",
        help="Cancel a shipment by AWB",
    )
    cancel_parser.add_argument("awb", help="Shipment AWB number")

    list_parser = subparsers.add_parser(
        "list",
        help="List shipments",
    )
    list_parser.add_argument(
        "--status",
        default=None,
        help="Filter shipments by status (e.g. IN_TRANSIT)",
    )
    list_parser.add_argument(
        "--page-size",
        type=int,
        default=100,
        help="Number of shipments per page",
    )

    return parser


def _format_tracking(tracking) -> str:
    if tracking.events:
        latest = max(tracking.events, key=lambda event: event.ts)
        ts_utc = (
            latest.ts.astimezone(timezone.utc)
            if latest.ts.tzinfo is not None
            else latest.ts
        )
        ts_str = ts_utc.strftime("%Y-%m-%d %H:%M UTC")
        return f"{tracking.awb} {tracking.status} {tracking.last_event} ({ts_str})"
    return f"{tracking.awb} {tracking.status}"


def main(
    argv: Optional[Sequence[str]] = None,
    client_factory: Callable[[], FastShipClient] = FastShipClient.from_env,
) -> int:
    configure_logging(logging.INFO)
    parser = build_parser()

    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2

    try:
        with client_factory() as client:
            if args.command == "track":
                tracking = client.track(args.awb)
                print(_format_tracking(tracking))
            elif args.command == "cancel":
                client.cancel(args.awb)
                print(f"Cancelled {args.awb.strip()}")
            elif args.command == "list":
                for shipment in client.iter_shipments(
                    status=args.status,
                    page_size=args.page_size,
                ):
                    print(f"{shipment.awb} {shipment.status} {shipment.eta}")
            else:
                parser.print_usage(sys.stderr)
                return 2
    except (CourierError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
