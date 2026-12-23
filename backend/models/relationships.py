from sqlalchemy import Column, String, Float, Integer, DateTime, Text, JSON, ForeignKey, Index, Boolean, UniqueConstraint
from sqlalchemy.sql import func

from backend.database import Base


class TradeFlow(Base):
    """Bilateral trade between two countries — who exports what to whom."""
    __tablename__ = "trade_flows"

    id = Column(Integer, primary_key=True, autoincrement=True)
    reporter_code = Column(String(3), ForeignKey("countries.code"), nullable=False)
    partner_code = Column(String(3), ForeignKey("countries.code"), nullable=False)
    year = Column(Integer, nullable=False)

    export_value_usd = Column(Float)      # reporter exports to partner
    import_value_usd = Column(Float)      # reporter imports from partner
    trade_balance = Column(Float)          # export - import
    total_trade = Column(Float)            # export + import

    # Sector breakdown (top categories)
    top_export_sectors = Column(JSON)      # [{"sector": "electronics", "value": 1.2e9, "pct": 34.5}, ...]
    top_import_sectors = Column(JSON)

    # Dependency metrics
    export_dependency = Column(Float)      # % of reporter's total exports going to partner
    import_dependency = Column(Float)      # % of reporter's total imports from partner

    source = Column(String(30), default="worldbank")

    __table_args__ = (
        Index("ix_trade_reporter_partner_year", "reporter_code", "partner_code", "year", unique=True),
    )


class DebtExposure(Base):
    """Who holds whose sovereign debt — cross-border financial exposure."""
    __tablename__ = "debt_exposures"

    id = Column(Integer, primary_key=True, autoincrement=True)
    holder_code = Column(String(3), ForeignKey("countries.code"), nullable=False)
    issuer_code = Column(String(3), ForeignKey("countries.code"), nullable=False)
    year = Column(Integer, nullable=False)
    quarter = Column(Integer)

    holdings_usd = Column(Float)           # total debt held
    holdings_pct_of_total = Column(Float)  # % of issuer's total foreign-held debt
    holder_gdp_pct = Column(Float)         # holdings as % of holder's GDP

    instrument_type = Column(String(50))   # sovereign_bonds, treasuries, bilateral_loans
    source = Column(String(30))

    __table_args__ = (
        Index("ix_debt_holder_issuer_year", "holder_code", "issuer_code", "year", unique=True),
    )


class EnergyDependency(Base):
    """Energy supply relationships — who needs whose oil, gas, uranium."""
    __tablename__ = "energy_dependencies"

    id = Column(Integer, primary_key=True, autoincrement=True)
    importer_code = Column(String(3), ForeignKey("countries.code"), nullable=False)
    exporter_code = Column(String(3), ForeignKey("countries.code"), nullable=False)
    year = Column(Integer, nullable=False)

    commodity = Column(String(50), nullable=False)  # crude_oil, natural_gas, lng, coal, uranium
    volume = Column(Float)                           # in standard units (barrels, cubic meters, tonnes)
    value_usd = Column(Float)
    pct_of_importer_demand = Column(Float)           # % of importer's total demand for this commodity
    pct_of_exporter_output = Column(Float)           # % of exporter's total output

    source = Column(String(30))

    __table_args__ = (
        Index("ix_energy_pair_year_commodity", "importer_code", "exporter_code", "year", "commodity", unique=True),
    )


class SupplyChainLink(Base):
    """Critical supply chain dependencies — semiconductors, rare earths, pharma, food."""
    __tablename__ = "supply_chain_links"

    id = Column(Integer, primary_key=True, autoincrement=True)
    supplier_code = Column(String(3), ForeignKey("countries.code"), nullable=False)
    consumer_code = Column(String(3), ForeignKey("countries.code"), nullable=False)
    year = Column(Integer, nullable=False)

    sector = Column(String(100), nullable=False)   # semiconductors, rare_earths, pharma_api, wheat, lithium
    product = Column(String(255))                   # specific product within sector
    value_usd = Column(Float)
    global_market_share = Column(Float)             # supplier's global share of this product
    consumer_dependency = Column(Float)             # % of consumer's needs met by this supplier
    substitutability = Column(Float)                # 0-1, how easily consumer can switch (0 = no alternatives)
    criticality = Column(Float)                     # 0-1, how essential this input is

    source = Column(String(30))

    __table_args__ = (
        Index("ix_supply_pair_year_sector", "supplier_code", "consumer_code", "year", "sector", unique=True),
    )


class MilitaryAlliance(Base):
    """Defense pacts and military cooperation agreements."""
    __tablename__ = "military_alliances"

    id = Column(Integer, primary_key=True, autoincrement=True)
    country_a = Column(String(3), ForeignKey("countries.code"), nullable=False)
    country_b = Column(String(3), ForeignKey("countries.code"), nullable=False)

    alliance_name = Column(String(255))             # NATO, Five Eyes, AUKUS, SCO, etc.
    alliance_type = Column(String(50))              # mutual_defense, cooperation, intelligence, nuclear_umbrella
    strength = Column(Float)                        # 0-1, how binding/active
    includes_article5 = Column(Boolean, default=False)  # mutual defense obligation
    year_established = Column(Integer)
    active = Column(Boolean, default=True)

    __table_args__ = (
        UniqueConstraint("country_a", "country_b", "alliance_name", name="uq_alliance_pair_name"),
        Index("ix_alliance_pair", "country_a", "country_b"),
    )


class DiplomaticAlignment(Base):
    """UN General Assembly voting alignment — measures diplomatic closeness."""
    __tablename__ = "diplomatic_alignments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    country_a = Column(String(3), ForeignKey("countries.code"), nullable=False)
    country_b = Column(String(3), ForeignKey("countries.code"), nullable=False)
    year = Column(Integer, nullable=False)

    voting_alignment = Column(Float)   # 0-1, % of votes where both voted the same way
    votes_together = Column(Integer)
    votes_opposed = Column(Integer)
    votes_total = Column(Integer)

    __table_args__ = (
        Index("ix_diplomatic_pair_year", "country_a", "country_b", "year", unique=True),
    )


class MarketIndex(Base):
    """Daily stock market index data for correlation and forecasting."""
    __tablename__ = "market_indices"

    id = Column(Integer, primary_key=True, autoincrement=True)
    country_code = Column(String(3), ForeignKey("countries.code"), nullable=False)
    index_name = Column(String(50), nullable=False)  # KOSPI, NIKKEI, SP500, FTSE100, DAX, SSE, etc.
    date = Column(DateTime(timezone=True), nullable=False)

    open_price = Column(Float)
    close_price = Column(Float)
    high = Column(Float)
    low = Column(Float)
    volume = Column(Float)
    daily_return_pct = Column(Float)      # (close - prev_close) / prev_close * 100

    __table_args__ = (
        Index("ix_market_country_index_date", "country_code", "index_name", "date", unique=True),
    )


MARKET_INDICES = {
    "USA": ("^GSPC", "S&P 500"),
    "GBR": ("^FTSE", "FTSE 100"),
    "DEU": ("^GDAXI", "DAX"),
    "FRA": ("^FCHI", "CAC 40"),
    "JPN": ("^N225", "Nikkei 225"),
    "KOR": ("^KS11", "KOSPI"),
    "CHN": ("000001.SS", "SSE Composite"),
    "IND": ("^BSESN", "BSE Sensex"),
    "BRA": ("^BVSP", "Bovespa"),
    "AUS": ("^AXJO", "ASX 200"),
    "CAN": ("^GSPTSE", "TSX"),
    "RUS": ("IMOEX.ME", "MOEX"),
    "SAU": ("^TASI", "Tadawul"),
    "TWN": ("^TWII", "TAIEX"),
    "TUR": ("XU100.IS", "BIST 100"),
    "MEX": ("^MXX", "IPC Mexico"),
    "IDN": ("^JKSE", "Jakarta Composite"),
    "ZAF": ("^J200.JO", "JSE Top 40"),
    "ISR": ("^TA125.TA", "TA-125"),
    "POL": ("^WIG20", "WIG 20"),
    "NGA": ("NGSEINDEX.NG", "NGX ASI"),
    "ARG": ("^MERV", "MERVAL"),
    "ESP": ("^IBEX", "IBEX 35"),
    "ITA": ("FTSEMIB.MI", "FTSE MIB"),
    "NLD": ("^AEX", "AEX"),
    "CHE": ("^SSMI", "SMI"),
    "HKG": ("^HSI", "Hang Seng"),
    "SGP": ("^STI", "STI"),
}
