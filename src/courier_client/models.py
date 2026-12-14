from dataclasses import dataclass
from decimal import Decimal
from datetime import date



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