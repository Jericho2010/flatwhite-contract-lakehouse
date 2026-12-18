from __future__ import annotations

import re
import sys
from datetime import (
    date,
    datetime,
    time
)
from decimal import Decimal
from enum import Enum
from typing import (
    Any,
    ClassVar,
    Literal,
    Optional,
    Union
)

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    RootModel,
    SerializationInfo,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer
)


metamodel_version = "1.12.0"
version = "1.0.0"


class ConfiguredBaseModel(BaseModel):
    model_config = ConfigDict(
        serialize_by_alias = True,
        validate_by_name = True,
        validate_assignment = True,
        validate_default = True,
        extra = "forbid",
        arbitrary_types_allowed = True,
        use_enum_values = True,
        strict = False,
    )





class LinkMLMeta(RootModel):
    root: dict[str, Any] = {}
    model_config = ConfigDict(frozen=True)

    def __getattr__(self, key:str):
        return getattr(self.root, key)

    def __getitem__(self, key:str):
        return self.root[key]

    def __setitem__(self, key:str, value):
        self.root[key] = value

    def __contains__(self, key:str) -> bool:
        return key in self.root


linkml_meta = LinkMLMeta({'default_prefix': 'kowhai',
     'default_range': 'string',
     'description': 'Umbrella LinkML schema for The Flat White Lakehouse: imports '
                    'the common, POS/IoT and loyalty/weather domains and defines '
                    'the curated Gold marts.',
     'id': 'https://kowhaicoffee.example/linkml/enterprise',
     'imports': ['linkml:types',
                 'kowhai_common',
                 'kowhai_pos_iot',
                 'kowhai_loyalty_weather',
                 'kowhai_governance'],
     'license': 'MIT',
     'name': 'kowhai_enterprise',
     'prefixes': {'kowhai': {'prefix_prefix': 'kowhai',
                             'prefix_reference': 'https://kowhaicoffee.example/linkml/'},
                  'linkml': {'prefix_prefix': 'linkml',
                             'prefix_reference': 'https://w3id.org/linkml/'}},
     'source_file': 'models/linkml/kowhai_enterprise.yaml',
     'title': 'Kōwhai Coffee Co. Enterprise Umbrella Schema'} )

class DrinkCategory(str, Enum):
    """
    Menu category used for POS reporting and weather-elasticity analysis.
    """
    HOT_ESPRESSO = "HOT_ESPRESSO"
    """
    Espresso-based hot drinks (flat white, long black, latte, cappuccino).
    """
    ICED_COFFEE = "ICED_COFFEE"
    """
    Iced and cold-brew coffee drinks.
    """
    TEA_MATCHA = "TEA_MATCHA"
    """
    Teas, chai and matcha drinks.
    """
    BAKERY = "BAKERY"
    """
    Cabinet food and bakery items.
    """


class OrderStatus(str, Enum):
    """
    Final settlement status of a POS order.
    """
    PAID = "PAID"
    """
    Order settled successfully.
    """
    REFUNDED = "REFUNDED"
    """
    Order paid then refunded to the customer.
    """
    VOIDED = "VOIDED"
    """
    Order voided at the till before settlement.
    """


class LoyaltyTier(str, Enum):
    """
    Kōwhai Rewards membership tier.
    """
    BRONZE = "BRONZE"
    """
    Entry tier.
    """
    SILVER = "SILVER"
    """
    Mid tier (regulars).
    """
    GOLD = "GOLD"
    """
    Top tier (daily flat white devotees).
    """


class TriageEntityType(str, Enum):
    """
    Kind of record an operator triaged.
    """
    POS_ORDER = "POS_ORDER"
    """
    A quarantined POS order line.
    """
    FRIDGE_READING = "FRIDGE_READING"
    """
    A quarantined fridge telemetry reading.
    """
    COLD_CHAIN_ALERT = "COLD_CHAIN_ALERT"
    """
    A Gold cold-chain alert (valid data, real business problem).
    """
    LOYALTY_MEMBER = "LOYALTY_MEMBER"
    """
    A loyalty member record.
    """


class TriageSeverity(str, Enum):
    """
    How serious the operator judged the problem to be.
    """
    LOW = "LOW"
    """
    Cosmetic or informational.
    """
    MEDIUM = "MEDIUM"
    """
    Needs attention this shift.
    """
    HIGH = "HIGH"
    """
    Needs attention now.
    """
    CRITICAL = "CRITICAL"
    """
    Stop and escalate.
    """


class TriageDisposition(str, Enum):
    """
    What the operator did about the problem.
    """
    DISCARD_MILK = "DISCARD_MILK"
    """
    Milk binned after a cold-chain breach.
    """
    RECALIBRATE_SENSOR = "RECALIBRATE_SENSOR"
    """
    Fridge probe reseated or recalibrated.
    """
    CORRECT_AND_REPLAY = "CORRECT_AND_REPLAY"
    """
    Source record corrected and replayed through the pipeline.
    """
    VOID_ORDER = "VOID_ORDER"
    """
    Order voided at the till.
    """
    ESCALATE_MANAGER = "ESCALATE_MANAGER"
    """
    Handed to the store manager.
    """
    ACCEPT_AS_IS = "ACCEPT_AS_IS"
    """
    Reviewed and accepted without change.
    """


class ColdChainStatus(str, Enum):
    """
    Business status of a milk fridge reading against the cold-chain threshold.
    """
    NORMAL = "NORMAL"
    """
    Milk at or below the cold-chain threshold.
    """
    COLD_CHAIN_ALERT = "COLD_CHAIN_ALERT"
    """
    Milk warmer than the cold-chain threshold (valid data, real problem).
    """



class CafeOrder(ConfiguredBaseModel):
    """
    One POS order line from a Kōwhai café till, curated into silver_coffee.silver_orders.
    """
    linkml_meta: ClassVar[LinkMLMeta] = LinkMLMeta({'annotations': {'contract_id': {'tag': 'contract_id',
                                         'value': 'kowhai-silver-orders'},
                         'contract_name': {'tag': 'contract_name',
                                           'value': 'Kōwhai Silver POS Orders'},
                         'contract_purpose': {'tag': 'contract_purpose',
                                              'value': 'Governed café POS order lines '
                                                       'curated in Silver; every row '
                                                       'passes the LinkML store code, '
                                                       'menu category, price and '
                                                       'status rules.'},
                         'contract_version': {'tag': 'contract_version',
                                              'value': '1.1.0'},
                         'freshness_minutes': {'tag': 'freshness_minutes', 'value': 15},
                         'order': {'tag': 'order', 'value': 2},
                         'table': {'tag': 'table',
                                   'value': 'silver_coffee.silver_orders'}},
         'from_schema': 'https://kowhaicoffee.example/linkml/pos_iot',
         'rules': [{'annotations': {'on_violation': {'tag': 'on_violation',
                                                     'value': 'warn'},
                                    'rule_name': {'tag': 'rule_name',
                                                  'value': 'order_total_matches_lines'}},
                    'description': 'The line total equals quantity times unit price, '
                                   'to the cent. A mismatch is kept and counted (warn) '
                                   'rather than dropped, because a till discount can '
                                   'explain it.',
                    'postconditions': {'slot_conditions': {'order_total_nzd': {'equals_expression': '{quantity} '
                                                                                                    '* '
                                                                                                    '{unit_price_nzd}',
                                                                               'name': 'order_total_nzd'}}}}]})

    order_id: str = Field(default=..., description="""Unique POS order line identifier.""", json_schema_extra = { "linkml_meta": {'domain_of': ['CafeOrder']} })
    store_id: str = Field(default=..., description="""Store code where the order was rung up (KC-<city>-<nn>).""", json_schema_extra = { "linkml_meta": {'domain_of': ['CafeOrder',
                       'FridgeTelemetry',
                       'WeatherObservation',
                       'OperatorTriageRecord',
                       'DailyStoreWeatherSales',
                       'ColdChainAlertReading']} })
    member_id: Optional[str] = Field(default=None, description="""Kōwhai Rewards member identifier when the customer scanned their card.""", json_schema_extra = { "linkml_meta": {'annotations': {'on_violation': {'tag': 'on_violation', 'value': 'warn'},
                         'references': {'tag': 'references',
                                        'value': 'silver_loyalty_members.member_id'}},
         'domain_of': ['CafeOrder', 'LoyaltyMember']} })
    ordered_at: datetime  = Field(default=..., description="""UTC timestamp the order was placed at the till.""", json_schema_extra = { "linkml_meta": {'domain_of': ['CafeOrder']} })
    drink_category: DrinkCategory = Field(default=..., description="""Menu category of the item ordered.""", json_schema_extra = { "linkml_meta": {'domain_of': ['CafeOrder']} })
    item_name: str = Field(default=..., description="""Menu item name, e.g. Flat White or Iced Long Black.""", json_schema_extra = { "linkml_meta": {'domain_of': ['CafeOrder']} })
    quantity: int = Field(default=..., description="""Number of units ordered on this line (1 to 50).""", ge=1, le=50, json_schema_extra = { "linkml_meta": {'domain_of': ['CafeOrder']} })
    unit_price_nzd: float = Field(default=..., description="""Unit price in New Zealand dollars (1.00 to 50.00).""", ge=1.0, le=50.0, json_schema_extra = { "linkml_meta": {'domain_of': ['CafeOrder']} })
    order_total_nzd: float = Field(default=..., description="""Line total in New Zealand dollars (0.00 to 500.00).""", ge=0.0, le=500.0, json_schema_extra = { "linkml_meta": {'domain_of': ['CafeOrder']} })
    order_status: OrderStatus = Field(default=..., description="""Settlement status of the order (PAID, REFUNDED or VOIDED).""", json_schema_extra = { "linkml_meta": {'domain_of': ['CafeOrder']} })

    @field_validator('store_id')
    def pattern_store_id(cls, v):
        pattern=re.compile(r"^KC-(AKL|WLG|CHC|ZQN)-[0-9]{2}$")
        if isinstance(v, list):
            for element in v:
                if isinstance(element, str) and not pattern.search(element):
                    err_msg = f"Invalid store_id format: {element}"
                    raise ValueError(err_msg)
        elif isinstance(v, str) and not pattern.search(v):
            err_msg = f"Invalid store_id format: {v}"
            raise ValueError(err_msg)
        return v


class FridgeTelemetry(ConfiguredBaseModel):
    """
    Milk fridge IoT sensor reading, curated into silver_coffee.silver_fridge_telemetry. The contract bound on milk_temp_c is the physical sensor range, and readings above 5.0C are valid data that raise a business cold-chain alert in Gold, not contract violations.
    """
    linkml_meta: ClassVar[LinkMLMeta] = LinkMLMeta({'annotations': {'contract_id': {'tag': 'contract_id',
                                         'value': 'kowhai-silver-fridge-telemetry'},
                         'contract_name': {'tag': 'contract_name',
                                           'value': 'Kōwhai Silver Milk Fridge '
                                                    'Telemetry'},
                         'contract_purpose': {'tag': 'contract_purpose',
                                              'value': 'Governed milk fridge IoT '
                                                       'telemetry curated in Silver '
                                                       'within physical sensor bounds. '
                                                       'Readings above '
                                                       '5.0C are '
                                                       'valid data and surface as Gold '
                                                       'cold-chain alerts, not '
                                                       'contract violations.'},
                         'contract_version': {'tag': 'contract_version',
                                              'value': '1.1.0'},
                         'freshness_minutes': {'tag': 'freshness_minutes', 'value': 5},
                         'order': {'tag': 'order', 'value': 3},
                         'table': {'tag': 'table',
                                   'value': 'silver_coffee.silver_fridge_telemetry'}},
         'from_schema': 'https://kowhaicoffee.example/linkml/pos_iot'})

    reading_id: str = Field(default=..., description="""Unique telemetry packet identifier emitted by the fridge sensor.""", json_schema_extra = { "linkml_meta": {'domain_of': ['FridgeTelemetry', 'ColdChainAlertReading']} })
    store_id: str = Field(default=..., description="""Store code hosting the fridge (KC-<city>-<nn>).""", json_schema_extra = { "linkml_meta": {'domain_of': ['CafeOrder',
                       'FridgeTelemetry',
                       'WeatherObservation',
                       'OperatorTriageRecord',
                       'DailyStoreWeatherSales',
                       'ColdChainAlertReading']} })
    fridge_id: str = Field(default=..., description="""Fridge identifier within the store (FRIDGE-<nn>).""", json_schema_extra = { "linkml_meta": {'domain_of': ['FridgeTelemetry', 'ColdChainAlertReading']} })
    recorded_at: datetime  = Field(default=..., description="""UTC timestamp recorded by the sensor.""", json_schema_extra = { "linkml_meta": {'domain_of': ['FridgeTelemetry', 'ColdChainAlertReading']} })
    milk_temp_c: float = Field(default=..., description="""Milk probe temperature in degrees Celsius (physical sensor range -15C to +40C). Above 5.0C is a cold-chain alert, not a contract violation.""", ge=-15.0, le=40.0, json_schema_extra = { "linkml_meta": {'domain_of': ['FridgeTelemetry', 'ColdChainAlertReading']} })
    door_open_seconds: int = Field(default=..., description="""Seconds the fridge door was open during the reading window (0 to 3600).""", ge=0, le=3600, json_schema_extra = { "linkml_meta": {'domain_of': ['FridgeTelemetry', 'ColdChainAlertReading']} })
    battery_pct: float = Field(default=..., description="""Sensor battery level percentage (0 to 100).""", ge=0.0, le=100.0, json_schema_extra = { "linkml_meta": {'domain_of': ['FridgeTelemetry', 'ColdChainAlertReading']} })

    @field_validator('store_id')
    def pattern_store_id(cls, v):
        pattern=re.compile(r"^KC-(AKL|WLG|CHC|ZQN)-[0-9]{2}$")
        if isinstance(v, list):
            for element in v:
                if isinstance(element, str) and not pattern.search(element):
                    err_msg = f"Invalid store_id format: {element}"
                    raise ValueError(err_msg)
        elif isinstance(v, str) and not pattern.search(v):
            err_msg = f"Invalid store_id format: {v}"
            raise ValueError(err_msg)
        return v

    @field_validator('fridge_id')
    def pattern_fridge_id(cls, v):
        pattern=re.compile(r"^FRIDGE-[0-9]{2}$")
        if isinstance(v, list):
            for element in v:
                if isinstance(element, str) and not pattern.search(element):
                    err_msg = f"Invalid fridge_id format: {element}"
                    raise ValueError(err_msg)
        elif isinstance(v, str) and not pattern.search(v):
            err_msg = f"Invalid fridge_id format: {v}"
            raise ValueError(err_msg)
        return v


class WeatherObservation(ConfiguredBaseModel):
    """
    Hourly weather observation for a store's city, curated into silver_coffee.silver_weather_hourly.
    """
    linkml_meta: ClassVar[LinkMLMeta] = LinkMLMeta({'annotations': {'contract_id': {'tag': 'contract_id',
                                         'value': 'kowhai-silver-weather-hourly'},
                         'contract_name': {'tag': 'contract_name',
                                           'value': 'Kōwhai Silver Hourly Weather'},
                         'contract_purpose': {'tag': 'contract_purpose',
                                              'value': 'Governed hourly Open-Meteo '
                                                       'weather per café city, curated '
                                                       'in Silver within physical '
                                                       'bounds. Rows that break a rule '
                                                       'go to '
                                                       'quarantine_weather_hourly with '
                                                       'the rule names.'},
                         'contract_version': {'tag': 'contract_version',
                                              'value': '1.0.0'},
                         'freshness_minutes': {'tag': 'freshness_minutes', 'value': 60},
                         'order': {'tag': 'order', 'value': 1},
                         'table': {'tag': 'table',
                                   'value': 'silver_coffee.silver_weather_hourly'}},
         'from_schema': 'https://kowhaicoffee.example/linkml/loyalty_weather'})

    observation_id: str = Field(default=..., description="""Unique hourly weather observation identifier.""", json_schema_extra = { "linkml_meta": {'domain_of': ['WeatherObservation']} })
    store_id: str = Field(default=..., description="""Store code the observation applies to (KC-<city>-<nn>).""", json_schema_extra = { "linkml_meta": {'domain_of': ['CafeOrder',
                       'FridgeTelemetry',
                       'WeatherObservation',
                       'OperatorTriageRecord',
                       'DailyStoreWeatherSales',
                       'ColdChainAlertReading']} })
    city: str = Field(default=..., description="""City name of the store (Auckland, Wellington, Christchurch, Queenstown).""", json_schema_extra = { "linkml_meta": {'domain_of': ['WeatherObservation', 'DailyStoreWeatherSales']} })
    observed_at: datetime  = Field(default=..., description="""UTC timestamp at the start of the observed hour.""", json_schema_extra = { "linkml_meta": {'domain_of': ['WeatherObservation']} })
    temperature_c: float = Field(default=..., description="""Air temperature in degrees Celsius (-20C to +50C).""", ge=-20.0, le=50.0, json_schema_extra = { "linkml_meta": {'domain_of': ['WeatherObservation']} })
    precipitation_mm: float = Field(default=..., description="""Hourly precipitation in millimetres (0 to 300).""", ge=0.0, le=300.0, json_schema_extra = { "linkml_meta": {'domain_of': ['WeatherObservation']} })
    weather_code: int = Field(default=..., description="""WMO weather interpretation code (0 to 99).""", ge=0, le=99, json_schema_extra = { "linkml_meta": {'domain_of': ['WeatherObservation']} })
    source_system: str = Field(default=..., description="""Upstream weather feed that produced the observation.""", json_schema_extra = { "linkml_meta": {'domain_of': ['WeatherObservation']} })

    @field_validator('store_id')
    def pattern_store_id(cls, v):
        pattern=re.compile(r"^KC-(AKL|WLG|CHC|ZQN)-[0-9]{2}$")
        if isinstance(v, list):
            for element in v:
                if isinstance(element, str) and not pattern.search(element):
                    err_msg = f"Invalid store_id format: {element}"
                    raise ValueError(err_msg)
        elif isinstance(v, str) and not pattern.search(v):
            err_msg = f"Invalid store_id format: {v}"
            raise ValueError(err_msg)
        return v


class LoyaltyMember(ConfiguredBaseModel):
    """
    Kōwhai Rewards loyalty member, reconciled from CDC into silver_coffee.silver_loyalty_members (SCD1) and silver_loyalty_members_history (SCD2).
    """
    linkml_meta: ClassVar[LinkMLMeta] = LinkMLMeta({'annotations': {'contract_id': {'tag': 'contract_id',
                                         'value': 'kowhai-silver-loyalty-members'},
                         'contract_name': {'tag': 'contract_name',
                                           'value': 'Kōwhai Silver Loyalty Members '
                                                    '(SCD1, PII masked)'},
                         'contract_purpose': {'tag': 'contract_purpose',
                                              'value': 'Current-state Kōwhai Rewards '
                                                       'members reconciled from CDC '
                                                       'with AUTO CDC (SCD1); '
                                                       'customer_email is PII and '
                                                       'masked by a Unity Catalog '
                                                       'column mask.'},
                         'contract_version': {'tag': 'contract_version',
                                              'value': '1.1.0'},
                         'freshness_minutes': {'tag': 'freshness_minutes', 'value': 30},
                         'masked_siblings': {'tag': 'masked_siblings',
                                             'value': 'silver_loyalty_members_history'},
                         'order': {'tag': 'order', 'value': 4},
                         'table': {'tag': 'table',
                                   'value': 'silver_coffee.silver_loyalty_members'}},
         'from_schema': 'https://kowhaicoffee.example/linkml/loyalty_weather'})

    member_id: str = Field(default=..., description="""Kōwhai Rewards member identifier (MEM-<nnnn>).""", json_schema_extra = { "linkml_meta": {'domain_of': ['CafeOrder', 'LoyaltyMember']} })
    home_store_id: str = Field(default=..., description="""Member's home store code (KC-<city>-<nn>).""", json_schema_extra = { "linkml_meta": {'domain_of': ['LoyaltyMember']} })
    full_name: str = Field(default=..., description="""Member's full name.""", json_schema_extra = { "linkml_meta": {'domain_of': ['LoyaltyMember']} })
    customer_email: str = Field(default=..., description="""Member contact email address (PII, masked in Unity Catalog).""", json_schema_extra = { "linkml_meta": {'annotations': {'classification': {'tag': 'classification',
                                            'value': 'confidential'},
                         'pii': {'tag': 'pii', 'value': 'true'},
                         'pii_category': {'tag': 'pii_category', 'value': 'email'}},
         'domain_of': ['LoyaltyMember']} })
    tier: LoyaltyTier = Field(default=..., description="""Kōwhai Rewards tier (BRONZE, SILVER or GOLD).""", json_schema_extra = { "linkml_meta": {'domain_of': ['LoyaltyMember']} })
    points_balance: int = Field(default=..., description="""Current redeemable points balance (0 to 100000).""", ge=0, le=100000, json_schema_extra = { "linkml_meta": {'domain_of': ['LoyaltyMember']} })
    sequence_ts: datetime  = Field(default=..., description="""CDC sequence timestamp used to order member changes.""", json_schema_extra = { "linkml_meta": {'domain_of': ['LoyaltyMember']} })

    @field_validator('member_id')
    def pattern_member_id(cls, v):
        pattern=re.compile(r"^MEM-[0-9]{4}$")
        if isinstance(v, list):
            for element in v:
                if isinstance(element, str) and not pattern.search(element):
                    err_msg = f"Invalid member_id format: {element}"
                    raise ValueError(err_msg)
        elif isinstance(v, str) and not pattern.search(v):
            err_msg = f"Invalid member_id format: {v}"
            raise ValueError(err_msg)
        return v

    @field_validator('home_store_id')
    def pattern_home_store_id(cls, v):
        pattern=re.compile(r"^KC-(AKL|WLG|CHC|ZQN)-[0-9]{2}$")
        if isinstance(v, list):
            for element in v:
                if isinstance(element, str) and not pattern.search(element):
                    err_msg = f"Invalid home_store_id format: {element}"
                    raise ValueError(err_msg)
        elif isinstance(v, str) and not pattern.search(v):
            err_msg = f"Invalid home_store_id format: {v}"
            raise ValueError(err_msg)
        return v

    @field_validator('customer_email')
    def pattern_customer_email(cls, v):
        pattern=re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
        if isinstance(v, list):
            for element in v:
                if isinstance(element, str) and not pattern.search(element):
                    err_msg = f"Invalid customer_email format: {element}"
                    raise ValueError(err_msg)
        elif isinstance(v, str) and not pattern.search(v):
            err_msg = f"Invalid customer_email format: {v}"
            raise ValueError(err_msg)
        return v


class ContractAuditResult(ConfiguredBaseModel):
    """
    One ODCS contract verification result per contract per run, appended by kowhai-verify-contracts. Per-check detail lives in the summary JSON.
    """
    linkml_meta: ClassVar[LinkMLMeta] = LinkMLMeta({'annotations': {'kind': {'tag': 'kind', 'value': 'governance'},
                         'order': {'tag': 'order', 'value': 100},
                         'table': {'tag': 'table',
                                   'value': 'governance_coffee.contract_audit_results'}},
         'from_schema': 'https://kowhaicoffee.example/linkml/governance'})

    run_id: str = Field(default=..., description="""Verification run identifier (UUID), shared by every contract in a run.""", json_schema_extra = { "linkml_meta": {'domain_of': ['ContractAuditResult']} })
    executed_at: datetime  = Field(default=..., description="""UTC time the verification run started.""", json_schema_extra = { "linkml_meta": {'domain_of': ['ContractAuditResult']} })
    catalog_name: str = Field(default=..., description="""Unity Catalog catalog that was verified.""", json_schema_extra = { "linkml_meta": {'domain_of': ['ContractAuditResult']} })
    contract_id: str = Field(default=..., description="""ODCS contract id.""", json_schema_extra = { "linkml_meta": {'domain_of': ['ContractAuditResult']} })
    contract_file: str = Field(default=..., description="""ODCS contract file name.""", json_schema_extra = { "linkml_meta": {'domain_of': ['ContractAuditResult']} })
    passed: bool = Field(default=..., description="""True when no error-severity check failed.""", json_schema_extra = { "linkml_meta": {'domain_of': ['ContractAuditResult']} })
    checks_total: int = Field(default=..., description="""Number of checks run for this contract.""", json_schema_extra = { "linkml_meta": {'annotations': {'physical_type': {'tag': 'physical_type', 'value': 'INT'}},
         'domain_of': ['ContractAuditResult']} })
    checks_failed: int = Field(default=..., description="""Number of error-severity checks that failed.""", json_schema_extra = { "linkml_meta": {'annotations': {'physical_type': {'tag': 'physical_type', 'value': 'INT'}},
         'domain_of': ['ContractAuditResult']} })
    summary: Optional[str] = Field(default=None, description="""JSON detail of failed, warning and passed checks.""", json_schema_extra = { "linkml_meta": {'domain_of': ['ContractAuditResult']} })


class OperatorTriageRecord(ConfiguredBaseModel):
    """
    What a café operator did about a quarantined record or a cold-chain alert, written from the Barista Cockpit with the signed-in user recorded as triaged_by.
    """
    linkml_meta: ClassVar[LinkMLMeta] = LinkMLMeta({'annotations': {'kind': {'tag': 'kind', 'value': 'governance'},
                         'order': {'tag': 'order', 'value': 101},
                         'table': {'tag': 'table',
                                   'value': 'governance_coffee.operator_triage_log'}},
         'from_schema': 'https://kowhaicoffee.example/linkml/governance'})

    triage_id: str = Field(default=..., description="""Triage entry identifier (tr-<hex>).""", json_schema_extra = { "linkml_meta": {'domain_of': ['OperatorTriageRecord']} })
    triaged_at: datetime  = Field(default=..., description="""UTC time the entry was recorded.""", json_schema_extra = { "linkml_meta": {'domain_of': ['OperatorTriageRecord']} })
    exception_id: str = Field(default=..., description="""Identifier of the problem being triaged.""", json_schema_extra = { "linkml_meta": {'domain_of': ['OperatorTriageRecord']} })
    entity_type: TriageEntityType = Field(default=..., description="""Kind of record triaged.""", json_schema_extra = { "linkml_meta": {'domain_of': ['OperatorTriageRecord']} })
    entity_id: str = Field(default=..., description="""Identifier of the record triaged.""", json_schema_extra = { "linkml_meta": {'domain_of': ['OperatorTriageRecord']} })
    store_id: Optional[str] = Field(default=None, description="""Store the record came from, as received. Not limited to valid store codes, because quarantined records can carry a bad one.""", json_schema_extra = { "linkml_meta": {'domain_of': ['CafeOrder',
                       'FridgeTelemetry',
                       'WeatherObservation',
                       'OperatorTriageRecord',
                       'DailyStoreWeatherSales',
                       'ColdChainAlertReading']} })
    severity: TriageSeverity = Field(default=..., description="""How serious the operator judged the problem.""", json_schema_extra = { "linkml_meta": {'domain_of': ['OperatorTriageRecord']} })
    disposition: TriageDisposition = Field(default=..., description="""What the operator did.""", json_schema_extra = { "linkml_meta": {'domain_of': ['OperatorTriageRecord']} })
    operator_note: Optional[str] = Field(default=None, description="""Free-text note from the operator (up to 500 characters).""", json_schema_extra = { "linkml_meta": {'domain_of': ['OperatorTriageRecord']} })
    triaged_by: str = Field(default=..., description="""Signed-in Databricks user who recorded the entry.""", json_schema_extra = { "linkml_meta": {'domain_of': ['OperatorTriageRecord']} })

    @field_validator('exception_id')
    def pattern_exception_id(cls, v):
        pattern=re.compile(r"^[A-Za-z0-9_\-]{2,64}$")
        if isinstance(v, list):
            for element in v:
                if isinstance(element, str) and not pattern.search(element):
                    err_msg = f"Invalid exception_id format: {element}"
                    raise ValueError(err_msg)
        elif isinstance(v, str) and not pattern.search(v):
            err_msg = f"Invalid exception_id format: {v}"
            raise ValueError(err_msg)
        return v

    @field_validator('entity_id')
    def pattern_entity_id(cls, v):
        pattern=re.compile(r"^[A-Za-z0-9_\-]{2,64}$")
        if isinstance(v, list):
            for element in v:
                if isinstance(element, str) and not pattern.search(element):
                    err_msg = f"Invalid entity_id format: {element}"
                    raise ValueError(err_msg)
        elif isinstance(v, str) and not pattern.search(v):
            err_msg = f"Invalid entity_id format: {v}"
            raise ValueError(err_msg)
        return v

    @field_validator('store_id')
    def pattern_store_id(cls, v):
        pattern=re.compile(r"^[A-Za-z0-9_\-]{2,32}$")
        if isinstance(v, list):
            for element in v:
                if isinstance(element, str) and not pattern.search(element):
                    err_msg = f"Invalid store_id format: {element}"
                    raise ValueError(err_msg)
        elif isinstance(v, str) and not pattern.search(v):
            err_msg = f"Invalid store_id format: {v}"
            raise ValueError(err_msg)
        return v


class DailyStoreWeatherSales(ConfiguredBaseModel):
    """
    Gold daily store sales joined with that day's weather, curated into gold_coffee.gold_daily_store_weather_sales.
    """
    linkml_meta: ClassVar[LinkMLMeta] = LinkMLMeta({'annotations': {'contract_id': {'tag': 'contract_id',
                                         'value': 'kowhai-gold-daily-store-weather-sales'},
                         'contract_name': {'tag': 'contract_name',
                                           'value': 'Kōwhai Gold Daily Store Weather '
                                                    'Sales'},
                         'contract_purpose': {'tag': 'contract_purpose',
                                              'value': 'Curated Gold daily store sales '
                                                       "joined with that day's "
                                                       'weather; consumed by Metric '
                                                       'Views, Genie and the café ops '
                                                       'app.'},
                         'contract_version': {'tag': 'contract_version',
                                              'value': '1.1.0'},
                         'freshness_minutes': {'tag': 'freshness_minutes', 'value': 60},
                         'object_type': {'tag': 'object_type',
                                         'value': 'materialized_view'},
                         'order': {'tag': 'order', 'value': 5},
                         'primary_key': {'tag': 'primary_key',
                                         'value': 'sales_date,store_id'},
                         'table': {'tag': 'table',
                                   'value': 'gold_coffee.gold_daily_store_weather_sales'}},
         'from_schema': 'https://kowhaicoffee.example/linkml/enterprise'})

    sales_date: date = Field(default=..., description="""Calendar sales date (UTC).""", json_schema_extra = { "linkml_meta": {'domain_of': ['DailyStoreWeatherSales']} })
    store_id: str = Field(default=..., description="""Store code (KC-<city>-<nn>).""", json_schema_extra = { "linkml_meta": {'domain_of': ['CafeOrder',
                       'FridgeTelemetry',
                       'WeatherObservation',
                       'OperatorTriageRecord',
                       'DailyStoreWeatherSales',
                       'ColdChainAlertReading']} })
    city: str = Field(default=..., description="""City name of the store.""", json_schema_extra = { "linkml_meta": {'domain_of': ['WeatherObservation', 'DailyStoreWeatherSales']} })
    avg_temp_c: Optional[float] = Field(default=None, description="""Average hourly air temperature in degrees Celsius for the day.""", json_schema_extra = { "linkml_meta": {'domain_of': ['DailyStoreWeatherSales']} })
    total_precip_mm: Optional[float] = Field(default=None, description="""Total precipitation in millimetres for the day.""", json_schema_extra = { "linkml_meta": {'domain_of': ['DailyStoreWeatherSales']} })
    paid_order_count: int = Field(default=..., description="""Number of PAID order lines.""", ge=0, json_schema_extra = { "linkml_meta": {'domain_of': ['DailyStoreWeatherSales']} })
    voided_or_refunded_count: int = Field(default=..., description="""Number of VOIDED or REFUNDED order lines.""", ge=0, json_schema_extra = { "linkml_meta": {'domain_of': ['DailyStoreWeatherSales']} })
    net_revenue_nzd: float = Field(default=..., description="""Net revenue in NZD from PAID order lines.""", ge=0.0, json_schema_extra = { "linkml_meta": {'domain_of': ['DailyStoreWeatherSales']} })
    iced_drink_share_pct: Optional[float] = Field(default=None, description="""Percentage of PAID units that were ICED_COFFEE (0 to 100).""", ge=0.0, le=100.0, json_schema_extra = { "linkml_meta": {'domain_of': ['DailyStoreWeatherSales']} })

    @field_validator('store_id')
    def pattern_store_id(cls, v):
        pattern=re.compile(r"^KC-(AKL|WLG|CHC|ZQN)-[0-9]{2}$")
        if isinstance(v, list):
            for element in v:
                if isinstance(element, str) and not pattern.search(element):
                    err_msg = f"Invalid store_id format: {element}"
                    raise ValueError(err_msg)
        elif isinstance(v, str) and not pattern.search(v):
            err_msg = f"Invalid store_id format: {v}"
            raise ValueError(err_msg)
        return v


class ColdChainAlertReading(ConfiguredBaseModel):
    """
    Gold fridge reading classified against the 5.0C cold-chain threshold, curated into gold_coffee.gold_fridge_cold_chain_alerts. Warm milk is valid data and a business alert, not a contract violation.
    """
    linkml_meta: ClassVar[LinkMLMeta] = LinkMLMeta({'annotations': {'contract_id': {'tag': 'contract_id',
                                         'value': 'kowhai-gold-fridge-cold-chain-alerts'},
                         'contract_name': {'tag': 'contract_name',
                                           'value': 'Kōwhai Gold Fridge Cold-Chain '
                                                    'Alerts'},
                         'contract_purpose': {'tag': 'contract_purpose',
                                              'value': 'Every valid Silver fridge '
                                                       'reading classified as NORMAL '
                                                       'or COLD_CHAIN_ALERT (milk '
                                                       'warmer than '
                                                       '5.0C). '
                                                       'Feeds the fridge health Metric '
                                                       'View, Genie and the café ops '
                                                       'app.'},
                         'contract_version': {'tag': 'contract_version',
                                              'value': '1.0.0'},
                         'freshness_minutes': {'tag': 'freshness_minutes', 'value': 60},
                         'object_type': {'tag': 'object_type',
                                         'value': 'materialized_view'},
                         'order': {'tag': 'order', 'value': 6},
                         'table': {'tag': 'table',
                                   'value': 'gold_coffee.gold_fridge_cold_chain_alerts'}},
         'from_schema': 'https://kowhaicoffee.example/linkml/enterprise'})

    reading_id: str = Field(default=..., description="""Unique telemetry packet identifier emitted by the fridge sensor.""", json_schema_extra = { "linkml_meta": {'domain_of': ['FridgeTelemetry', 'ColdChainAlertReading']} })
    store_id: str = Field(default=..., description="""Store code hosting the fridge (KC-<city>-<nn>).""", json_schema_extra = { "linkml_meta": {'domain_of': ['CafeOrder',
                       'FridgeTelemetry',
                       'WeatherObservation',
                       'OperatorTriageRecord',
                       'DailyStoreWeatherSales',
                       'ColdChainAlertReading']} })
    fridge_id: str = Field(default=..., description="""Fridge identifier within the store (FRIDGE-<nn>).""", json_schema_extra = { "linkml_meta": {'domain_of': ['FridgeTelemetry', 'ColdChainAlertReading']} })
    recorded_at: datetime  = Field(default=..., description="""UTC timestamp recorded by the sensor.""", json_schema_extra = { "linkml_meta": {'domain_of': ['FridgeTelemetry', 'ColdChainAlertReading']} })
    reading_date: date = Field(default=..., description="""Calendar date of the reading (UTC).""", json_schema_extra = { "linkml_meta": {'domain_of': ['ColdChainAlertReading']} })
    milk_temp_c: float = Field(default=..., description="""Milk probe temperature in degrees Celsius.""", ge=-15.0, le=40.0, json_schema_extra = { "linkml_meta": {'domain_of': ['FridgeTelemetry', 'ColdChainAlertReading']} })
    door_open_seconds: int = Field(default=..., description="""Seconds the fridge door was open during the reading window.""", ge=0, le=3600, json_schema_extra = { "linkml_meta": {'domain_of': ['FridgeTelemetry', 'ColdChainAlertReading']} })
    battery_pct: float = Field(default=..., description="""Sensor battery level percentage.""", ge=0.0, le=100.0, json_schema_extra = { "linkml_meta": {'domain_of': ['FridgeTelemetry', 'ColdChainAlertReading']} })
    cold_chain_status: ColdChainStatus = Field(default=..., description="""COLD_CHAIN_ALERT when milk_temp_c is above 5.0C, otherwise NORMAL.""", json_schema_extra = { "linkml_meta": {'domain_of': ['ColdChainAlertReading']} })
    cold_chain_alert_flag: int = Field(default=..., description="""1 for COLD_CHAIN_ALERT, 0 for NORMAL (for summing in the Metric View).""", ge=0, le=1, json_schema_extra = { "linkml_meta": {'annotations': {'physical_type': {'tag': 'physical_type', 'value': 'INT'}},
         'domain_of': ['ColdChainAlertReading']} })

    @field_validator('store_id')
    def pattern_store_id(cls, v):
        pattern=re.compile(r"^KC-(AKL|WLG|CHC|ZQN)-[0-9]{2}$")
        if isinstance(v, list):
            for element in v:
                if isinstance(element, str) and not pattern.search(element):
                    err_msg = f"Invalid store_id format: {element}"
                    raise ValueError(err_msg)
        elif isinstance(v, str) and not pattern.search(v):
            err_msg = f"Invalid store_id format: {v}"
            raise ValueError(err_msg)
        return v

    @field_validator('fridge_id')
    def pattern_fridge_id(cls, v):
        pattern=re.compile(r"^FRIDGE-[0-9]{2}$")
        if isinstance(v, list):
            for element in v:
                if isinstance(element, str) and not pattern.search(element):
                    err_msg = f"Invalid fridge_id format: {element}"
                    raise ValueError(err_msg)
        elif isinstance(v, str) and not pattern.search(v):
            err_msg = f"Invalid fridge_id format: {v}"
            raise ValueError(err_msg)
        return v


# Model rebuild
# see https://pydantic-docs.helpmanual.io/usage/models/#rebuilding-a-model
CafeOrder.model_rebuild()
FridgeTelemetry.model_rebuild()
WeatherObservation.model_rebuild()
LoyaltyMember.model_rebuild()
ContractAuditResult.model_rebuild()
OperatorTriageRecord.model_rebuild()
DailyStoreWeatherSales.model_rebuild()
ColdChainAlertReading.model_rebuild()
