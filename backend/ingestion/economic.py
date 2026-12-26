import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models.indicators import EconomicIndicator, TRACKED_INDICATORS
from backend.models.countries import Country
from config import settings

logger = logging.getLogger("vantage.economic")


_WGI_CODES = frozenset({
    "GOV_WGI_GE.EST", "GOV_WGI_RQ.EST", "GOV_WGI_RL.EST",
    "GOV_WGI_VA.EST", "GOV_WGI_PV.EST", "GOV_WGI_CC.EST",
})


async def ingest_worldbank_indicator(indicator_code: str, indicator_name: str) -> int:
    """Fetch a single indicator for all countries from World Bank API."""
    url = f"{settings.worldbank_base_url}/country/all/indicator/{indicator_code}"
    source = "75" if indicator_code in _WGI_CODES else "2"
    params = {
        "format": "json",
        "per_page": 10000,
        "date": "2015:2026",
        "source": source,
    }

    records = []
    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
        page = 1
        while True:
            params["page"] = page
            try:
                resp = await client.get(url, params=params)
                resp.raise_for_status()
                data = resp.json()
            except httpx.HTTPError as e:
                logger.error(f"World Bank fetch failed for {indicator_code} page {page}: {e}")
                break

            if not isinstance(data, list) or len(data) < 2:
                break

            page_records = data[1] if data[1] else []
            if not page_records:
                break
            records.extend(page_records)

            meta = data[0]
            if page >= meta.get("pages", 1):
                break
            page += 1
    db: Session = SessionLocal()
    count = 0

    valid_codes = {c[0] for c in COUNTRY_SEED}

    try:
        rows = []
        for record in records:
            value = record.get("value")
            if value is None:
                continue

            country_code = record.get("countryiso3code", "")
            if not country_code or len(country_code) != 3 or country_code not in valid_codes:
                continue

            year = record.get("date")
            if not year:
                continue

            try:
                year_int = int(year)
                value_float = float(value)
            except (ValueError, TypeError):
                continue

            rows.append({
                "country_code": country_code,
                "indicator_code": indicator_code,
                "indicator_name": indicator_name,
                "year": year_int,
                "value": value_float,
                "source": "worldbank",
            })

        if rows:
            stmt = insert(EconomicIndicator).values(rows)
            stmt = stmt.on_conflict_do_update(
                index_elements=["country_code", "indicator_code", "year"],
                set_={"value": stmt.excluded.value}
            )
            db.execute(stmt)
            db.commit()
            count = len(rows)

    except Exception as e:
        logger.error(f"World Bank ingestion error for {indicator_code}: {e}")
        db.rollback()
    finally:
        db.close()

    return count


async def run_economic_ingestion():
    """Ingest all tracked economic indicators from World Bank."""
    logger.info("Starting economic data ingestion")
    total = 0
    for code, name in TRACKED_INDICATORS.items():
        count = await ingest_worldbank_indicator(code, name)
        total += count
        logger.info(f"  {name}: {count} records")
    logger.info(f"Economic ingestion complete: {total} total records")


COUNTRY_SEED = [
    ("USA", "US", "United States", "Americas", "Northern America", 38.0, -97.0),
    ("GBR", "GB", "United Kingdom", "Europe", "Northern Europe", 54.0, -2.0),
    ("RUS", "RU", "Russia", "Europe", "Eastern Europe", 60.0, 100.0),
    ("CHN", "CN", "China", "Asia", "Eastern Asia", 35.0, 105.0),
    ("UKR", "UA", "Ukraine", "Europe", "Eastern Europe", 49.0, 32.0),
    ("IRN", "IR", "Iran", "Asia", "Western Asia", 32.0, 53.0),
    ("ISR", "IL", "Israel", "Asia", "Western Asia", 31.5, 34.8),
    ("TUR", "TR", "Turkey", "Asia", "Western Asia", 39.0, 35.0),
    ("DEU", "DE", "Germany", "Europe", "Western Europe", 51.0, 9.0),
    ("FRA", "FR", "France", "Europe", "Western Europe", 46.0, 2.0),
    ("JPN", "JP", "Japan", "Asia", "Eastern Asia", 36.0, 138.0),
    ("KOR", "KR", "South Korea", "Asia", "Eastern Asia", 37.0, 127.5),
    ("PRK", "KP", "North Korea", "Asia", "Eastern Asia", 40.0, 127.0),
    ("IND", "IN", "India", "Asia", "Southern Asia", 20.0, 77.0),
    ("PAK", "PK", "Pakistan", "Asia", "Southern Asia", 30.0, 70.0),
    ("SAU", "SA", "Saudi Arabia", "Asia", "Western Asia", 25.0, 45.0),
    ("SYR", "SY", "Syria", "Asia", "Western Asia", 35.0, 38.0),
    ("IRQ", "IQ", "Iraq", "Asia", "Western Asia", 33.0, 44.0),
    ("AFG", "AF", "Afghanistan", "Asia", "Southern Asia", 33.0, 65.0),
    ("EGY", "EG", "Egypt", "Africa", "Northern Africa", 27.0, 30.0),
    ("BRA", "BR", "Brazil", "Americas", "South America", -14.0, -51.0),
    ("MEX", "MX", "Mexico", "Americas", "Central America", 23.0, -102.0),
    ("CAN", "CA", "Canada", "Americas", "Northern America", 56.0, -106.0),
    ("AUS", "AU", "Australia", "Oceania", "Australia and New Zealand", -27.0, 133.0),
    ("NZL", "NZ", "New Zealand", "Oceania", "Australia and New Zealand", -41.0, 174.0),
    ("POL", "PL", "Poland", "Europe", "Eastern Europe", 52.0, 20.0),
    ("ESP", "ES", "Spain", "Europe", "Southern Europe", 40.0, -4.0),
    ("ITA", "IT", "Italy", "Europe", "Southern Europe", 42.8, 12.8),
    ("SWE", "SE", "Sweden", "Europe", "Northern Europe", 62.0, 15.0),
    ("NOR", "NO", "Norway", "Europe", "Northern Europe", 62.0, 10.0),
    ("NLD", "NL", "Netherlands", "Europe", "Western Europe", 52.1, 5.3),
    ("BEL", "BE", "Belgium", "Europe", "Western Europe", 50.8, 4.0),
    ("CHE", "CH", "Switzerland", "Europe", "Western Europe", 46.8, 8.2),
    ("GRC", "GR", "Greece", "Europe", "Southern Europe", 39.0, 22.0),
    ("ROU", "RO", "Romania", "Europe", "Eastern Europe", 46.0, 25.0),
    ("ZAF", "ZA", "South Africa", "Africa", "Southern Africa", -29.0, 24.0),
    ("NGA", "NG", "Nigeria", "Africa", "Western Africa", 10.0, 8.0),
    ("ETH", "ET", "Ethiopia", "Africa", "Eastern Africa", 8.0, 38.0),
    ("KEN", "KE", "Kenya", "Africa", "Eastern Africa", -1.0, 38.0),
    ("SDN", "SD", "Sudan", "Africa", "Northern Africa", 12.9, 30.2),
    ("LBY", "LY", "Libya", "Africa", "Northern Africa", 25.0, 17.0),
    ("MAR", "MA", "Morocco", "Africa", "Northern Africa", 32.0, -5.0),
    ("DZA", "DZ", "Algeria", "Africa", "Northern Africa", 28.0, 3.0),
    ("VNM", "VN", "Vietnam", "Asia", "South-Eastern Asia", 14.0, 108.0),
    ("THA", "TH", "Thailand", "Asia", "South-Eastern Asia", 15.0, 100.0),
    ("MMR", "MM", "Myanmar", "Asia", "South-Eastern Asia", 22.0, 98.0),
    ("MYS", "MY", "Malaysia", "Asia", "South-Eastern Asia", 4.0, 102.0),
    ("IDN", "ID", "Indonesia", "Asia", "South-Eastern Asia", -5.0, 120.0),
    ("PHL", "PH", "Philippines", "Asia", "South-Eastern Asia", 13.0, 122.0),
    ("TWN", "TW", "Taiwan", "Asia", "Eastern Asia", 23.5, 121.0),
    ("COL", "CO", "Colombia", "Americas", "South America", 4.0, -72.0),
    ("VEN", "VE", "Venezuela", "Americas", "South America", 8.0, -66.0),
    ("ARG", "AR", "Argentina", "Americas", "South America", -34.0, -64.0),
    ("CUB", "CU", "Cuba", "Americas", "Caribbean", 21.5, -80.0),
    ("PSE", "PS", "Palestine", "Asia", "Western Asia", 32.0, 35.3),
    ("LBN", "LB", "Lebanon", "Asia", "Western Asia", 33.9, 35.5),
    ("YEM", "YE", "Yemen", "Asia", "Western Asia", 15.5, 48.5),
    ("SOM", "SO", "Somalia", "Africa", "Eastern Africa", 5.2, 46.2),
    ("COD", "CD", "DR Congo", "Africa", "Middle Africa", -4.0, 21.8),
    ("MOZ", "MZ", "Mozambique", "Africa", "Eastern Africa", -18.7, 35.5),
    ("BGR", "BG", "Bulgaria", "Europe", "Eastern Europe", 43.0, 25.5),
    ("HUN", "HU", "Hungary", "Europe", "Eastern Europe", 47.2, 19.5),
    ("FIN", "FI", "Finland", "Europe", "Northern Europe", 64.0, 26.0),
    ("DNK", "DK", "Denmark", "Europe", "Northern Europe", 56.0, 10.0),
    ("PRT", "PT", "Portugal", "Europe", "Southern Europe", 39.4, -8.2),
    ("IRL", "IE", "Ireland", "Europe", "Northern Europe", 53.1, -8.0),
    ("AUT", "AT", "Austria", "Europe", "Western Europe", 47.3, 13.3),
    ("EST", "EE", "Estonia", "Europe", "Northern Europe", 58.6, 25.0),
    ("LVA", "LV", "Latvia", "Europe", "Northern Europe", 56.9, 24.1),
    ("LTU", "LT", "Lithuania", "Europe", "Northern Europe", 55.2, 23.9),
    ("GEO", "GE", "Georgia", "Asia", "Western Asia", 42.3, 43.4),
    ("MDA", "MD", "Moldova", "Europe", "Eastern Europe", 47.4, 28.4),
    ("BLR", "BY", "Belarus", "Europe", "Eastern Europe", 53.7, 27.95),
    ("KAZ", "KZ", "Kazakhstan", "Asia", "Central Asia", 48.0, 68.0),
    ("UZB", "UZ", "Uzbekistan", "Asia", "Central Asia", 41.4, 64.6),
    ("ARE", "AE", "United Arab Emirates", "Asia", "Western Asia", 23.4, 53.8),
    ("CHL", "CL", "Chile", "Americas", "South America", -35.7, -71.5),
    ("HKG", "HK", "Hong Kong", "Asia", "Eastern Asia", 22.3, 114.2),
    ("SGP", "SG", "Singapore", "Asia", "South-Eastern Asia", 1.4, 103.8),
    ("QAT", "QA", "Qatar", "Asia", "Western Asia", 25.3, 51.2),
    ("KWT", "KW", "Kuwait", "Asia", "Western Asia", 29.3, 47.5),
    ("JOR", "JO", "Jordan", "Asia", "Western Asia", 30.6, 36.2),
    ("TUN", "TN", "Tunisia", "Africa", "Northern Africa", 34.0, 9.0),
    ("UGA", "UG", "Uganda", "Africa", "Eastern Africa", 1.4, 32.3),
    ("TZA", "TZ", "Tanzania", "Africa", "Eastern Africa", -6.4, 34.9),
    ("PER", "PE", "Peru", "Americas", "South America", -10.0, -76.0),
    ("CRI", "CR", "Costa Rica", "Americas", "Central America", 10.0, -84.0),
    # Expanded coverage — remaining UN member states + key territories
    ("MNG", "MN", "Mongolia", "Asia", "Eastern Asia", 46.9, 103.8),
    ("NPL", "NP", "Nepal", "Asia", "Southern Asia", 28.4, 84.1),
    ("LKA", "LK", "Sri Lanka", "Asia", "Southern Asia", 7.9, 80.8),
    ("BGD", "BD", "Bangladesh", "Asia", "Southern Asia", 23.7, 90.4),
    ("KHM", "KH", "Cambodia", "Asia", "South-Eastern Asia", 12.6, 104.9),
    ("LAO", "LA", "Laos", "Asia", "South-Eastern Asia", 18.2, 103.9),
    ("KGZ", "KG", "Kyrgyzstan", "Asia", "Central Asia", 41.2, 74.8),
    ("TJK", "TJ", "Tajikistan", "Asia", "Central Asia", 38.9, 71.3),
    ("TKM", "TM", "Turkmenistan", "Asia", "Central Asia", 39.0, 59.6),
    ("AZE", "AZ", "Azerbaijan", "Asia", "Western Asia", 40.1, 47.6),
    ("ARM", "AM", "Armenia", "Asia", "Western Asia", 40.1, 45.0),
    ("OMN", "OM", "Oman", "Asia", "Western Asia", 21.5, 55.9),
    ("BHR", "BH", "Bahrain", "Asia", "Western Asia", 26.0, 50.6),
    ("CYP", "CY", "Cyprus", "Europe", "Southern Europe", 35.1, 33.4),
    ("ISL", "IS", "Iceland", "Europe", "Northern Europe", 65.0, -18.0),
    ("LUX", "LU", "Luxembourg", "Europe", "Western Europe", 49.8, 6.1),
    ("MLT", "MT", "Malta", "Europe", "Southern Europe", 35.9, 14.4),
    ("MNE", "ME", "Montenegro", "Europe", "Southern Europe", 42.7, 19.4),
    ("SRB", "RS", "Serbia", "Europe", "Southern Europe", 44.0, 21.0),
    ("BIH", "BA", "Bosnia and Herzegovina", "Europe", "Southern Europe", 43.9, 17.7),
    ("ALB", "AL", "Albania", "Europe", "Southern Europe", 41.2, 20.2),
    ("MKD", "MK", "North Macedonia", "Europe", "Southern Europe", 41.5, 21.7),
    ("SVK", "SK", "Slovakia", "Europe", "Eastern Europe", 48.7, 19.7),
    ("SVN", "SI", "Slovenia", "Europe", "Southern Europe", 46.1, 14.8),
    ("HRV", "HR", "Croatia", "Europe", "Southern Europe", 45.1, 15.2),
    ("CZE", "CZ", "Czech Republic", "Europe", "Eastern Europe", 49.8, 15.5),
    ("XKX", "XK", "Kosovo", "Europe", "Southern Europe", 42.6, 21.0),
    ("AGO", "AO", "Angola", "Africa", "Middle Africa", -12.4, 18.5),
    ("GHA", "GH", "Ghana", "Africa", "Western Africa", 7.9, -1.0),
    ("SEN", "SN", "Senegal", "Africa", "Western Africa", 14.5, -14.5),
    ("CIV", "CI", "Ivory Coast", "Africa", "Western Africa", 7.5, -5.5),
    ("CMR", "CM", "Cameroon", "Africa", "Middle Africa", 7.4, 12.4),
    ("ZWE", "ZW", "Zimbabwe", "Africa", "Eastern Africa", -20.0, 30.0),
    ("ZMB", "ZM", "Zambia", "Africa", "Eastern Africa", -13.1, 27.8),
    ("MWI", "MW", "Malawi", "Africa", "Eastern Africa", -13.3, 34.3),
    ("MDG", "MG", "Madagascar", "Africa", "Eastern Africa", -18.8, 46.9),
    ("NAM", "NA", "Namibia", "Africa", "Southern Africa", -22.6, 17.1),
    ("BWA", "BW", "Botswana", "Africa", "Southern Africa", -22.3, 24.7),
    ("SWZ", "SZ", "Eswatini", "Africa", "Southern Africa", -26.5, 31.5),
    ("LSO", "LS", "Lesotho", "Africa", "Southern Africa", -29.6, 28.2),
    ("GAB", "GA", "Gabon", "Africa", "Middle Africa", -0.8, 11.6),
    ("COG", "CG", "Republic of Congo", "Africa", "Middle Africa", -4.3, 15.3),
    ("CAF", "CF", "Central African Republic", "Africa", "Middle Africa", 6.6, 20.9),
    ("TCD", "TD", "Chad", "Africa", "Middle Africa", 15.5, 18.7),
    ("SSD", "SS", "South Sudan", "Africa", "Eastern Africa", 6.9, 31.3),
    ("ERI", "ER", "Eritrea", "Africa", "Eastern Africa", 15.2, 39.8),
    ("DJI", "DJ", "Djibouti", "Africa", "Eastern Africa", 11.6, 43.1),
    ("MRT", "MR", "Mauritania", "Africa", "Western Africa", 21.0, -10.9),
    ("BFA", "BF", "Burkina Faso", "Africa", "Western Africa", 12.4, -1.6),
    ("NER", "NE", "Niger", "Africa", "Western Africa", 17.6, 8.1),
    ("MLI", "ML", "Mali", "Africa", "Western Africa", 17.6, -4.0),
    ("GNB", "GW", "Guinea-Bissau", "Africa", "Western Africa", 12.0, -15.2),
    ("GIN", "GN", "Guinea", "Africa", "Western Africa", 9.9, -9.7),
    ("SLE", "SL", "Sierra Leone", "Africa", "Western Africa", 8.5, -11.8),
    ("LBR", "LR", "Liberia", "Africa", "Western Africa", 6.4, -9.4),
    ("TGO", "TG", "Togo", "Africa", "Western Africa", 8.6, 1.2),
    ("BEN", "BJ", "Benin", "Africa", "Western Africa", 9.3, 2.3),
    ("RWA", "RW", "Rwanda", "Africa", "Eastern Africa", -1.9, 29.9),
    ("BDI", "BI", "Burundi", "Africa", "Eastern Africa", -3.4, 29.9),
    ("MUS", "MU", "Mauritius", "Africa", "Eastern Africa", -20.3, 57.6),
    ("CPV", "CV", "Cape Verde", "Africa", "Western Africa", 16.0, -24.0),
    ("SYC", "SC", "Seychelles", "Africa", "Eastern Africa", -4.7, 55.5),
    ("ECU", "EC", "Ecuador", "Americas", "South America", -1.8, -78.2),
    ("BOL", "BO", "Bolivia", "Americas", "South America", -16.3, -63.6),
    ("PRY", "PY", "Paraguay", "Americas", "South America", -23.4, -58.4),
    ("URY", "UY", "Uruguay", "Americas", "South America", -32.5, -55.8),
    ("GUY", "GY", "Guyana", "Americas", "South America", 5.0, -59.0),
    ("SUR", "SR", "Suriname", "Americas", "South America", 3.9, -56.0),
    ("PAN", "PA", "Panama", "Americas", "Central America", 8.5, -80.8),
    ("HND", "HN", "Honduras", "Americas", "Central America", 15.2, -86.2),
    ("GTM", "GT", "Guatemala", "Americas", "Central America", 15.8, -90.2),
    ("SLV", "SV", "El Salvador", "Americas", "Central America", 13.8, -88.9),
    ("NIC", "NI", "Nicaragua", "Americas", "Central America", 12.9, -85.2),
    ("DOM", "DO", "Dominican Republic", "Americas", "Caribbean", 18.7, -70.2),
    ("HTI", "HT", "Haiti", "Americas", "Caribbean", 19.0, -72.4),
    ("JAM", "JM", "Jamaica", "Americas", "Caribbean", 18.1, -77.3),
    ("TTO", "TT", "Trinidad and Tobago", "Americas", "Caribbean", 10.5, -61.3),
    ("FJI", "FJ", "Fiji", "Oceania", "Melanesia", -17.7, 178.1),
    ("PNG", "PG", "Papua New Guinea", "Oceania", "Melanesia", -6.3, 143.9),
    ("BRN", "BN", "Brunei", "Asia", "South-Eastern Asia", 4.9, 114.9),
    ("BTN", "BT", "Bhutan", "Asia", "Southern Asia", 27.5, 90.4),
    ("MDV", "MV", "Maldives", "Asia", "Southern Asia", 3.2, 73.2),
    ("AND", "AD", "Andorra", "Europe", "Southern Europe", 42.5, 1.5),
    ("ATG", "AG", "Antigua and Barbuda", "Americas", "Caribbean", 17.1, -61.8),
    ("BHS", "BS", "Bahamas", "Americas", "Caribbean", 25.0, -77.4),
    ("BLZ", "BZ", "Belize", "Americas", "Central America", 17.2, -88.5),
    ("BRB", "BB", "Barbados", "Americas", "Caribbean", 13.2, -59.5),
    ("COM", "KM", "Comoros", "Africa", "Eastern Africa", -11.9, 43.9),
    ("DMA", "DM", "Dominica", "Americas", "Caribbean", 15.4, -61.4),
    ("FSM", "FM", "Micronesia", "Oceania", "Micronesia", 6.9, 158.2),
    ("GMB", "GM", "Gambia", "Africa", "Western Africa", 13.4, -16.6),
    ("GNQ", "GQ", "Equatorial Guinea", "Africa", "Middle Africa", 1.6, 10.3),
    ("GRD", "GD", "Grenada", "Americas", "Caribbean", 12.1, -61.7),
    ("KIR", "KI", "Kiribati", "Oceania", "Micronesia", 1.9, -157.5),
    ("KNA", "KN", "Saint Kitts and Nevis", "Americas", "Caribbean", 17.3, -62.7),
    ("LCA", "LC", "Saint Lucia", "Americas", "Caribbean", 13.9, -61.0),
    ("LIE", "LI", "Liechtenstein", "Europe", "Western Europe", 47.2, 9.6),
    ("MCO", "MC", "Monaco", "Europe", "Western Europe", 43.7, 7.4),
    ("MHL", "MH", "Marshall Islands", "Oceania", "Micronesia", 7.1, 171.2),
    ("NRU", "NR", "Nauru", "Oceania", "Micronesia", -0.5, 166.9),
    ("PLW", "PW", "Palau", "Oceania", "Micronesia", 7.5, 134.6),
    ("SLB", "SB", "Solomon Islands", "Oceania", "Melanesia", -9.6, 160.2),
    ("SMR", "SM", "San Marino", "Europe", "Southern Europe", 43.9, 12.5),
    ("STP", "ST", "Sao Tome and Principe", "Africa", "Middle Africa", 0.2, 6.6),
    ("TLS", "TL", "Timor-Leste", "Asia", "South-Eastern Asia", -8.9, 125.7),
    ("TON", "TO", "Tonga", "Oceania", "Polynesia", -21.2, -175.2),
    ("TUV", "TV", "Tuvalu", "Oceania", "Polynesia", -7.1, 177.6),
    ("VAT", "VA", "Vatican City", "Europe", "Southern Europe", 41.9, 12.5),
    ("VCT", "VC", "Saint Vincent and the Grenadines", "Americas", "Caribbean", 13.3, -61.2),
    ("VUT", "VU", "Vanuatu", "Oceania", "Melanesia", -15.4, 166.9),
    ("WSM", "WS", "Samoa", "Oceania", "Polynesia", -13.8, -172.1),
    ("GLB", "GL", "Global", "Global", "Global", 0.0, 0.0),
]


def seed_countries():
    """Insert country reference data."""
    db: Session = SessionLocal()
    try:
        for code, code_2, name, region, sub_region, lat, lon in COUNTRY_SEED:
            stmt = insert(Country).values(
                code=code, code_2=code_2, name=name,
                region=region, sub_region=sub_region,
                latitude=lat, longitude=lon,
            )
            stmt = stmt.on_conflict_do_update(
                index_elements=["code"],
                set_=dict(name=name, region=region, sub_region=sub_region,
                          latitude=lat, longitude=lon),
            )
            db.execute(stmt)
        db.commit()
        logger.info(f"Seeded {len(COUNTRY_SEED)} countries")
    except Exception as e:
        logger.error(f"Country seed error: {e}")
        db.rollback()
    finally:
        db.close()
