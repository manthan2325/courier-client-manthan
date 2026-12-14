from dataclasses import dataclass
from decimal import Decimal
from datetime import date
from datetime import date,datetime


@dataclass
class ShipmentRequest:
    order_id: str
    consignee: str
    phone: str
    pincode: str
    weight_g: int
    cod_amount: Decimal


@dataclass
class Shipment:
    awb: str
    status: str
    eta: date

@dataclass
class TrackingEvent:
    ts: datetime
    location : str
    note : str

@dataclass
class Tracking:
    awb : str
    status: str
    events: list[TrackingEvent]
    last_event: str
    
