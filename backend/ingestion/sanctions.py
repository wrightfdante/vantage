import logging
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from io import BytesIO

import httpx
from sqlalchemy import Column, String, Float, Integer, DateTime, Text, Boolean, JSON, ForeignKey, Index
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from sqlalchemy.sql import func

from backend.database import Base, SessionLocal
from backend.models.countries import Country

logger = logging.getLogger("vantage.sanctions")


# ===================================================================
# Model
# ===================================================================

class SanctionEntry(Base):
    __tablename__ = "sanction_entries"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source = Column(String(30), nullable=False)  # ofac_sdn, eu, un
    source_id = Column(String(255))
    entry_type = Column(String(30))  # individual, entity, vessel, aircraft
    name = Column(String(500), nullable=False)
    aliases = Column(JSON)
    country_code = Column(String(3), ForeignKey("countries.code"), nullable=True)
    program = Column(String(255))  # CYBER2, IRAN, DPRK-NORK, UKRAINE-EO13662
    designation_date = Column(DateTime(timezone=True))
    reason = Column(Text)
    identifiers = Column(JSON)  # {dob: [], passport: [], address: []}
    active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    __table_args__ = (
        Index("ix_sanction_source_id", "source", "source_id", unique=True),
        Index("ix_sanction_country", "country_code"),
        Index("ix_sanction_program", "program"),
    )


# ===================================================================
# Helpers
# ===================================================================

def _get_valid_country_codes(db: Session) -> set:
    """Return the set of ISO3 country codes currently in the database."""
    rows = db.query(Country.code).all()
    return {r[0] for r in rows}


# Common ISO-2 to ISO-3 mapping for sanctions data (which often uses 2-letter codes)
_ISO2_TO_ISO3 = {}


def _build_iso_map(db: Session) -> dict:
    """Build ISO-2 to ISO-3 mapping from DB."""
    global _ISO2_TO_ISO3
    if not _ISO2_TO_ISO3:
        rows = db.query(Country.code_2, Country.code).filter(Country.code_2.isnot(None)).all()
        _ISO2_TO_ISO3 = {r[0]: r[1] for r in rows}
    return _ISO2_TO_ISO3


_SANCTIONS_NAME_TO_ISO3: dict[str, str] = {
    "AFGHANISTAN": "AFG", "ALBANIA": "ALB", "ALGERIA": "DZA", "ANGOLA": "AGO",
    "ARGENTINA": "ARG", "ARMENIA": "ARM", "AUSTRALIA": "AUS", "AUSTRIA": "AUT",
    "AZERBAIJAN": "AZE", "BAHRAIN": "BHR", "BANGLADESH": "BGD", "BELARUS": "BLR",
    "BELGIUM": "BEL", "BENIN": "BEN", "BOLIVIA": "BOL", "BOSNIA AND HERZEGOVINA": "BIH",
    "BRAZIL": "BRA", "BRUNEI": "BRN", "BULGARIA": "BGR", "BURKINA FASO": "BFA",
    "BURMA": "MMR", "MYANMAR": "MMR", "BURUNDI": "BDI", "CAMBODIA": "KHM",
    "CAMEROON": "CMR", "CANADA": "CAN", "CENTRAL AFRICAN REPUBLIC": "CAF",
    "CHAD": "TCD", "CHILE": "CHL", "CHINA": "CHN", "COLOMBIA": "COL",
    "COMOROS": "COM", "CONGO, DEMOCRATIC REPUBLIC OF THE": "COD",
    "DEMOCRATIC REPUBLIC OF THE CONGO": "COD", "CONGO, REPUBLIC OF THE": "COG",
    "COSTA RICA": "CRI", "CROATIA": "HRV", "CUBA": "CUB", "CYPRUS": "CYP",
    "CZECH REPUBLIC": "CZE", "CZECHIA": "CZE", "DENMARK": "DNK", "DJIBOUTI": "DJI",
    "DOMINICAN REPUBLIC": "DOM", "ECUADOR": "ECU", "EGYPT": "EGY",
    "EL SALVADOR": "SLV", "ERITREA": "ERI", "ESTONIA": "EST", "ETHIOPIA": "ETH",
    "FIJI": "FJI", "FINLAND": "FIN", "FRANCE": "FRA", "GABON": "GAB",
    "GAMBIA": "GMB", "GEORGIA": "GEO", "GERMANY": "DEU", "GHANA": "GHA",
    "GREECE": "GRC", "GUATEMALA": "GTM", "GUINEA": "GIN", "GUINEA-BISSAU": "GNB",
    "HAITI": "HTI", "HONDURAS": "HND", "HONG KONG": "HKG", "HUNGARY": "HUN",
    "INDIA": "IND", "INDONESIA": "IDN", "IRAN": "IRN",
    "IRAN, ISLAMIC REPUBLIC OF": "IRN", "IRAQ": "IRQ", "IRELAND": "IRL",
    "ISRAEL": "ISR", "ITALY": "ITA", "IVORY COAST": "CIV", "JAMAICA": "JAM",
    "JAPAN": "JPN", "JORDAN": "JOR", "KAZAKHSTAN": "KAZ", "KENYA": "KEN",
    "KOREA, DEMOCRATIC PEOPLE'S REPUBLIC OF": "PRK", "NORTH KOREA": "PRK",
    "KOREA, REPUBLIC OF": "KOR", "SOUTH KOREA": "KOR", "KOSOVO": "XKX",
    "KUWAIT": "KWT", "KYRGYZSTAN": "KGZ", "LAOS": "LAO", "LATVIA": "LVA",
    "LEBANON": "LBN", "LIBERIA": "LBR", "LIBYA": "LBY", "LITHUANIA": "LTU",
    "LUXEMBOURG": "LUX", "MACAU": "MAC", "MACAO": "MAC", "MADAGASCAR": "MDG",
    "MALAWI": "MWI", "MALAYSIA": "MYS", "MALDIVES": "MDV", "MALI": "MLI",
    "MALTA": "MLT", "MAURITANIA": "MRT", "MAURITIUS": "MUS", "MEXICO": "MEX",
    "MOLDOVA": "MDA", "MONGOLIA": "MNG", "MONTENEGRO": "MNE", "MOROCCO": "MAR",
    "MOZAMBIQUE": "MOZ", "NAMIBIA": "NAM", "NEPAL": "NPL", "NETHERLANDS": "NLD",
    "NEW ZEALAND": "NZL", "NICARAGUA": "NIC", "NIGER": "NER", "NIGERIA": "NGA",
    "NORTH MACEDONIA": "MKD", "MACEDONIA": "MKD", "NORWAY": "NOR", "OMAN": "OMN",
    "PAKISTAN": "PAK", "PALESTINE": "PSE", "PANAMA": "PAN", "PARAGUAY": "PRY",
    "PERU": "PER", "PHILIPPINES": "PHL", "POLAND": "POL", "PORTUGAL": "PRT",
    "QATAR": "QAT", "ROMANIA": "ROU", "RUSSIA": "RUS", "RUSSIAN FEDERATION": "RUS",
    "RWANDA": "RWA", "SAUDI ARABIA": "SAU", "SENEGAL": "SEN", "SERBIA": "SRB",
    "SIERRA LEONE": "SLE", "SINGAPORE": "SGP", "SLOVAKIA": "SVK", "SLOVENIA": "SVN",
    "SOMALIA": "SOM", "SOUTH AFRICA": "ZAF", "SOUTH SUDAN": "SSD", "SPAIN": "ESP",
    "SRI LANKA": "LKA", "SUDAN": "SDN", "SURINAME": "SUR", "SWEDEN": "SWE",
    "SWITZERLAND": "CHE", "SYRIA": "SYR", "SYRIAN ARAB REPUBLIC": "SYR",
    "TAIWAN": "TWN", "TAJIKISTAN": "TJK", "TANZANIA": "TZA", "THAILAND": "THA",
    "TOGO": "TGO", "TRINIDAD AND TOBAGO": "TTO", "TUNISIA": "TUN", "TURKEY": "TUR",
    "TURKMENISTAN": "TKM", "UGANDA": "UGA", "UKRAINE": "UKR",
    "UNITED ARAB EMIRATES": "ARE", "UNITED KINGDOM": "GBR",
    "UNITED STATES": "USA", "URUGUAY": "URY", "UZBEKISTAN": "UZB",
    "VENEZUELA": "VEN", "VIET NAM": "VNM", "VIETNAM": "VNM", "YEMEN": "YEM",
    "ZAMBIA": "ZMB", "ZIMBABWE": "ZWE",
    "COTE D'IVOIRE": "CIV", "TIMOR-LESTE": "TLS",
}


def _resolve_country(raw_code: str, db: Session, valid_codes: set) -> str | None:
    """Resolve a country code (ISO2, ISO3, or name) to a valid ISO3 in the DB, or None."""
    if not raw_code:
        return None
    cleaned = raw_code.strip()
    upper = cleaned.upper()

    # Try direct ISO3 match
    if len(upper) == 3 and upper in valid_codes:
        return upper

    # Try ISO2 -> ISO3
    if len(upper) == 2:
        iso_map = _build_iso_map(db)
        iso3 = iso_map.get(upper)
        if iso3 and iso3 in valid_codes:
            return iso3

    # Try full country name
    resolved = _SANCTIONS_NAME_TO_ISO3.get(upper)
    if resolved and resolved in valid_codes:
        return resolved

    return None


def _batch_upsert(db: Session, rows: list[dict], batch_size: int = 500) -> int:
    """Upsert sanction entries in batches."""
    count = 0
    for i in range(0, len(rows), batch_size):
        batch = rows[i : i + batch_size]
        stmt = insert(SanctionEntry).values(batch)
        stmt = stmt.on_conflict_do_update(
            index_elements=["source", "source_id"],
            set_={
                "entry_type": stmt.excluded.entry_type,
                "name": stmt.excluded.name,
                "aliases": stmt.excluded.aliases,
                "country_code": stmt.excluded.country_code,
                "program": stmt.excluded.program,
                "designation_date": stmt.excluded.designation_date,
                "reason": stmt.excluded.reason,
                "identifiers": stmt.excluded.identifiers,
                "active": stmt.excluded.active,
            },
        )
        db.execute(stmt)
        count += len(batch)
    db.commit()
    return count


# ===================================================================
# OFAC SDN List
# ===================================================================

async def ingest_ofac_sdn() -> int:
    """
    Ingest OFAC Specially Designated Nationals (SDN) list from XML
    and the consolidated non-SDN list from CSV.
    """
    total = 0

    # -- SDN XML --
    sdn_count = await _ingest_ofac_sdn_xml()
    total += sdn_count

    # -- Consolidated non-SDN CSV --
    cons_count = await _ingest_ofac_consolidated_csv()
    total += cons_count

    logger.info(f"OFAC total: {total} entries processed (SDN XML: {sdn_count}, consolidated CSV: {cons_count})")
    return total


async def _ingest_ofac_sdn_xml() -> int:
    """Parse the OFAC SDN XML list."""
    url = "https://www.treasury.gov/ofac/downloads/sdn.xml"

    async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
        try:
            resp = await client.get(url)
            resp.raise_for_status()
            xml_data = resp.content
        except httpx.HTTPError as e:
            logger.error(f"OFAC SDN XML fetch failed: {e}")
            return 0

    db: Session = SessionLocal()
    valid_codes = _get_valid_country_codes(db)
    rows = []

    try:
        # Incremental parse for large XML
        context = ET.iterparse(BytesIO(xml_data), events=("end",))
        # Determine namespace
        ns = ""
        for _, elem in context:
            tag = elem.tag
            if "}" in tag:
                ns = tag[: tag.index("}") + 1]
            break

        # Re-parse with namespace knowledge
        root = ET.fromstring(xml_data)

        for entry in root.iter(f"{ns}sdnEntry"):
            uid = _text(entry, f"{ns}uid")
            if not uid:
                continue

            sdn_type_elem = entry.find(f"{ns}sdnType")
            sdn_type = sdn_type_elem.text.strip().lower() if sdn_type_elem is not None and sdn_type_elem.text else "individual"
            entry_type = {
                "individual": "individual",
                "entity": "entity",
                "vessel": "vessel",
                "aircraft": "aircraft",
            }.get(sdn_type, "entity")

            # Name
            first = _text(entry, f"{ns}firstName") or ""
            last = _text(entry, f"{ns}lastName") or ""
            name = f"{first} {last}".strip() if first else last
            if not name:
                continue

            # Program
            program_list = entry.find(f"{ns}programList")
            programs = []
            if program_list is not None:
                for prog in program_list.iter(f"{ns}program"):
                    if prog.text:
                        programs.append(prog.text.strip())
            program = "; ".join(programs) if programs else None

            # Aliases
            aka_list = entry.find(f"{ns}akaList")
            aliases = []
            if aka_list is not None:
                for aka in aka_list.iter(f"{ns}aka"):
                    aka_first = _text(aka, f"{ns}firstName") or ""
                    aka_last = _text(aka, f"{ns}lastName") or ""
                    alias = f"{aka_first} {aka_last}".strip() if aka_first else aka_last
                    if alias and alias != name:
                        aliases.append(alias)

            # Address / country
            country_code = None
            addresses = []
            address_list = entry.find(f"{ns}addressList")
            if address_list is not None:
                for addr in address_list.iter(f"{ns}address"):
                    country_elem = addr.find(f"{ns}country")
                    if country_elem is not None and country_elem.text:
                        raw_name = country_elem.text.strip()
                        resolved = _resolve_country(raw_name, db, valid_codes)
                        if resolved:
                            country_code = resolved
                    city = _text(addr, f"{ns}city") or ""
                    if city:
                        addresses.append(city)

            # Identifiers (DOB, passports, etc.)
            identifiers = {"dob": [], "passport": [], "address": addresses}
            id_list = entry.find(f"{ns}idList")
            if id_list is not None:
                for id_elem in id_list.iter(f"{ns}id"):
                    id_type = _text(id_elem, f"{ns}idType") or ""
                    id_number = _text(id_elem, f"{ns}idNumber") or ""
                    id_country = _text(id_elem, f"{ns}idCountry") or ""

                    if not country_code and id_country:
                        country_code = _resolve_country(id_country, db, valid_codes)

                    if "passport" in id_type.lower():
                        identifiers["passport"].append(id_number)
                    elif "d.o.b" in id_type.lower() or "date of birth" in id_type.lower():
                        identifiers["dob"].append(id_number)

            # Nationality
            nationality_list = entry.find(f"{ns}nationalityList")
            if nationality_list is not None and not country_code:
                for nat in nationality_list.iter(f"{ns}nationality"):
                    nat_country = _text(nat, f"{ns}country")
                    if nat_country:
                        resolved = _resolve_country(nat_country, db, valid_codes)
                        if resolved:
                            country_code = resolved
                            break

            rows.append({
                "source": "ofac_sdn",
                "source_id": uid,
                "entry_type": entry_type,
                "name": name[:500],
                "aliases": aliases if aliases else None,
                "country_code": country_code,
                "program": (program or "")[:255] if program else None,
                "designation_date": None,
                "reason": None,
                "identifiers": identifiers,
                "active": True,
            })

        count = 0
        if rows:
            count = _batch_upsert(db, rows)

    except Exception as e:
        logger.error(f"OFAC SDN XML parsing error: {e}")
        db.rollback()
        return 0
    finally:
        db.close()

    logger.info(f"OFAC SDN XML: {count} entries processed")
    return count


async def _ingest_ofac_consolidated_csv() -> int:
    """Parse the OFAC consolidated non-SDN CSV."""
    url = "https://www.treasury.gov/ofac/downloads/consolidated/cons_prim.csv"

    async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
        try:
            resp = await client.get(url)
            resp.raise_for_status()
            csv_text = resp.text
        except httpx.HTTPError as e:
            logger.error(f"OFAC consolidated CSV fetch failed: {e}")
            return 0

    db: Session = SessionLocal()
    valid_codes = _get_valid_country_codes(db)
    rows = []

    try:
        lines = csv_text.strip().split("\n")
        for i, line in enumerate(lines):
            # CSV may or may not have a header; OFAC cons_prim.csv typically doesn't
            # Fields: SDN_Name, SDN_Type, Program, Title, Call_Sign, Vessel_Type,
            #         Tonnage, GRT, Vessel_Flag, Vessel_Owner, Remarks
            parts = _parse_csv_line(line)
            if len(parts) < 3:
                continue

            name = (parts[0] or "").strip().strip('"')
            if not name or name.upper() == "SDN_NAME":
                continue  # skip header if present

            sdn_type = (parts[1] or "").strip().strip('"').lower()
            entry_type = "individual" if sdn_type == "individual" else "entity"
            program = (parts[2] or "").strip().strip('"')

            source_id = f"cons_{i}"

            rows.append({
                "source": "ofac_sdn",
                "source_id": source_id,
                "entry_type": entry_type,
                "name": name[:500],
                "aliases": None,
                "country_code": None,
                "program": program[:255] if program else None,
                "designation_date": None,
                "reason": None,
                "identifiers": None,
                "active": True,
            })

        count = 0
        if rows:
            count = _batch_upsert(db, rows)

    except Exception as e:
        logger.error(f"OFAC consolidated CSV parsing error: {e}")
        db.rollback()
        return 0
    finally:
        db.close()

    logger.info(f"OFAC consolidated CSV: {count} entries processed")
    return count


# ===================================================================
# EU Sanctions
# ===================================================================

async def ingest_eu_sanctions() -> int:
    """
    Ingest EU Consolidated Financial Sanctions list from XML.
    """
    url = (
        "https://webgate.ec.europa.eu/fsd/fsf/public/files/"
        "xmlFullSanctionsList_1_1/content?token=dG9rZW4tMjAxNw"
    )

    async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
        try:
            resp = await client.get(url)
            resp.raise_for_status()
            xml_data = resp.content
        except httpx.HTTPError as e:
            logger.error(f"EU sanctions fetch failed: {e}")
            return 0

    db: Session = SessionLocal()
    valid_codes = _get_valid_country_codes(db)
    rows = []

    try:
        root = ET.fromstring(xml_data)

        # EU sanctions XML uses a namespace; detect it
        ns = ""
        if "}" in root.tag:
            ns = root.tag[: root.tag.index("}") + 1]

        for entity in root.iter(f"{ns}sanctionEntity"):
            logical_id = entity.attrib.get("logicalId", "")
            if not logical_id:
                # Try designationDetails for an ID
                logical_id = entity.attrib.get("euReferenceNumber", str(id(entity)))

            # Determine type
            subject_type_elem = entity.find(f"{ns}subjectType")
            if subject_type_elem is not None:
                raw_type = (subject_type_elem.attrib.get("code") or subject_type_elem.text or "").lower()
            else:
                raw_type = "entity"
            entry_type = "individual" if "person" in raw_type or "individual" in raw_type else "entity"

            # Names
            name = ""
            aliases = []
            for name_alias in entity.iter(f"{ns}nameAlias"):
                whole_name = name_alias.attrib.get("wholeName", "")
                if not whole_name:
                    fn = name_alias.attrib.get("firstName", "")
                    ln = name_alias.attrib.get("lastName", "")
                    whole_name = f"{fn} {ln}".strip()

                if not name and whole_name:
                    name = whole_name
                elif whole_name and whole_name != name:
                    aliases.append(whole_name)

            if not name:
                continue

            # Country from citizenship or address
            country_code = None
            for citizenship in entity.iter(f"{ns}citizenship"):
                cc = citizenship.attrib.get("countryIso2Code", "")
                resolved = _resolve_country(cc, db, valid_codes)
                if resolved:
                    country_code = resolved
                    break

            if not country_code:
                for addr in entity.iter(f"{ns}address"):
                    cc = addr.attrib.get("countryIso2Code", "")
                    resolved = _resolve_country(cc, db, valid_codes)
                    if resolved:
                        country_code = resolved
                        break

            # Program / regulation
            programme = ""
            for reg in entity.iter(f"{ns}regulation"):
                prog = reg.attrib.get("programme", "")
                if prog:
                    programme = prog
                    break

            # Designation date
            designation_date = None
            for reg in entity.iter(f"{ns}regulation"):
                entry_date = reg.attrib.get("entryIntoForceDate", "")
                if entry_date:
                    try:
                        designation_date = datetime.strptime(entry_date[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
                    except ValueError:
                        pass
                    break

            # Identifiers
            identifiers = {"dob": [], "passport": [], "address": []}
            for identification in entity.iter(f"{ns}identification"):
                id_number = identification.attrib.get("number", "")
                id_type = identification.attrib.get("diplomaticPassport", "")
                if not id_type:
                    id_type = identification.attrib.get("identificationTypeCode", "")
                if id_number:
                    if "passport" in id_type.lower():
                        identifiers["passport"].append(id_number)
                    else:
                        identifiers["passport"].append(id_number)  # generic ID

            for birthdate in entity.iter(f"{ns}birthdate"):
                bd = birthdate.attrib.get("birthdate", "")
                if bd:
                    identifiers["dob"].append(bd)

            # Remark / reason
            reason = None
            remark_elem = entity.find(f"{ns}remark")
            if remark_elem is not None and remark_elem.text:
                reason = remark_elem.text.strip()

            rows.append({
                "source": "eu",
                "source_id": str(logical_id)[:255],
                "entry_type": entry_type,
                "name": name[:500],
                "aliases": aliases if aliases else None,
                "country_code": country_code,
                "program": programme[:255] if programme else None,
                "designation_date": designation_date,
                "reason": reason,
                "identifiers": identifiers if any(identifiers.values()) else None,
                "active": True,
            })

        count = 0
        if rows:
            count = _batch_upsert(db, rows)

    except ET.ParseError as e:
        logger.error(f"EU sanctions XML parse error: {e}")
        db.rollback()
        return 0
    except Exception as e:
        logger.error(f"EU sanctions ingestion error: {e}")
        db.rollback()
        return 0
    finally:
        db.close()

    logger.info(f"EU sanctions: {count} entries processed")
    return count


# ===================================================================
# UN Sanctions
# ===================================================================

async def ingest_un_sanctions() -> int:
    """
    Ingest UN Security Council Consolidated Sanctions List from XML.
    """
    url = "https://scsanctions.un.org/resources/xml/en/consolidated.xml"

    async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
        try:
            resp = await client.get(url)
            resp.raise_for_status()
            xml_data = resp.content
        except httpx.HTTPError as e:
            logger.error(f"UN sanctions fetch failed: {e}")
            return 0

    db: Session = SessionLocal()
    valid_codes = _get_valid_country_codes(db)
    rows = []

    try:
        root = ET.fromstring(xml_data)

        # UN consolidated list XML structure:
        # <CONSOLIDATED_LIST> -> <INDIVIDUALS> -> <INDIVIDUAL> and <ENTITIES> -> <ENTITY>
        for section_tag, entry_type in [("INDIVIDUALS", "individual"), ("ENTITIES", "entity")]:
            section = root.find(section_tag)
            if section is None:
                continue

            item_tag = "INDIVIDUAL" if entry_type == "individual" else "ENTITY"
            for item in section.iter(item_tag):
                dataid = _text(item, "DATAID")
                if not dataid:
                    continue

                # Name
                if entry_type == "individual":
                    first = _text(item, "FIRST_NAME") or ""
                    second = _text(item, "SECOND_NAME") or ""
                    third = _text(item, "THIRD_NAME") or ""
                    name_parts = [p for p in [first, second, third] if p]
                    name = " ".join(name_parts)
                else:
                    name = _text(item, "FIRST_NAME") or _text(item, "NAME_ORIGINAL_SCRIPT") or ""

                if not name:
                    continue

                # Aliases
                aliases = []
                for alias_elem in item.iter("INDIVIDUAL_ALIAS" if entry_type == "individual" else "ENTITY_ALIAS"):
                    alias_name = _text(alias_elem, "ALIAS_NAME")
                    if alias_name and alias_name != name:
                        aliases.append(alias_name)

                # Country (nationality for individuals, address for entities)
                country_code = None
                for nationality in item.iter("NATIONALITY"):
                    val = _text(nationality, "VALUE")
                    if val:
                        resolved = _resolve_country(val, db, valid_codes)
                        if resolved:
                            country_code = resolved
                            break

                if not country_code:
                    for addr in item.iter("INDIVIDUAL_ADDRESS" if entry_type == "individual" else "ENTITY_ADDRESS"):
                        cc = _text(addr, "COUNTRY")
                        if cc:
                            resolved = _resolve_country(cc, db, valid_codes)
                            if resolved:
                                country_code = resolved
                                break

                # UN List Type (program equivalent)
                un_list = _text(item, "UN_LIST_TYPE") or ""
                reference = _text(item, "REFERENCE_NUMBER") or ""
                program = f"{un_list} {reference}".strip()

                # Listed on date
                designation_date = None
                listed_on = _text(item, "LISTED_ON")
                if listed_on:
                    try:
                        designation_date = datetime.strptime(listed_on[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
                    except ValueError:
                        pass

                # Identifiers
                identifiers = {"dob": [], "passport": [], "address": []}
                for dob in item.iter("INDIVIDUAL_DATE_OF_BIRTH"):
                    bd = _text(dob, "DATE") or _text(dob, "YEAR")
                    if bd:
                        identifiers["dob"].append(bd)

                for doc in item.iter("INDIVIDUAL_DOCUMENT"):
                    doc_type = (_text(doc, "TYPE_OF_DOCUMENT") or "").lower()
                    doc_num = _text(doc, "NUMBER") or ""
                    if doc_num:
                        if "passport" in doc_type:
                            identifiers["passport"].append(doc_num)
                        else:
                            identifiers["passport"].append(doc_num)

                for addr in item.iter("INDIVIDUAL_ADDRESS" if entry_type == "individual" else "ENTITY_ADDRESS"):
                    street = _text(addr, "STREET") or ""
                    city = _text(addr, "CITY") or ""
                    if street or city:
                        identifiers["address"].append(f"{street}, {city}".strip(", "))

                # Comments / reason
                reason = _text(item, "COMMENTS1")

                rows.append({
                    "source": "un",
                    "source_id": dataid[:255],
                    "entry_type": entry_type,
                    "name": name[:500],
                    "aliases": aliases if aliases else None,
                    "country_code": country_code,
                    "program": program[:255] if program else None,
                    "designation_date": designation_date,
                    "reason": reason,
                    "identifiers": identifiers if any(identifiers.values()) else None,
                    "active": True,
                })

        count = 0
        if rows:
            count = _batch_upsert(db, rows)

    except ET.ParseError as e:
        logger.error(f"UN sanctions XML parse error: {e}")
        db.rollback()
        return 0
    except Exception as e:
        logger.error(f"UN sanctions ingestion error: {e}")
        db.rollback()
        return 0
    finally:
        db.close()

    logger.info(f"UN sanctions: {count} entries processed")
    return count


# ===================================================================
# Orchestrator
# ===================================================================

async def run_sanctions_ingestion():
    """Orchestrate ingestion from all sanctions sources."""
    logger.info("Starting sanctions data ingestion")

    ofac_count = await ingest_ofac_sdn()
    logger.info(f"OFAC: {ofac_count} entries")

    eu_count = await ingest_eu_sanctions()
    logger.info(f"EU: {eu_count} entries")

    un_count = await ingest_un_sanctions()
    logger.info(f"UN: {un_count} entries")

    total = ofac_count + eu_count + un_count
    logger.info(f"Sanctions ingestion complete: {total} total entries across all sources")


# ===================================================================
# XML / CSV utilities
# ===================================================================

def _text(parent, tag: str) -> str | None:
    """Safely extract text from an XML sub-element."""
    elem = parent.find(tag)
    if elem is not None and elem.text:
        return elem.text.strip()
    return None


def _parse_csv_line(line: str) -> list[str]:
    """
    Simple CSV line parser that handles quoted fields with commas.
    Not a full RFC 4180 parser, but sufficient for OFAC's format.
    """
    fields = []
    current = []
    in_quotes = False

    for ch in line:
        if ch == '"':
            in_quotes = not in_quotes
        elif ch == "," and not in_quotes:
            fields.append("".join(current))
            current = []
        else:
            current.append(ch)

    fields.append("".join(current))
    return fields
