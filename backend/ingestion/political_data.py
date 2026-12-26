import logging
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from backend.database import SessionLocal

logger = logging.getLogger("vantage.political")


def seed_political_data():
    from backend.database import init_db
    init_db()
    db = SessionLocal()
    try:
        _seed_leaders(db)
        _seed_business_leaders(db)
        _seed_military_leaders(db)
        _seed_intelligence_leaders(db)
        _seed_central_bankers(db)
        _seed_elections(db)
        _seed_political_events(db)
        db.commit()
        logger.info("Political data seeded (all categories)")
    except Exception as e:
        db.rollback()
        logger.error(f"Political seeding error: {e}")
    finally:
        db.close()


def _dt(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc)


def _upsert_leader(db: Session, *, country_code, name, title, party, office_date,
                   approval, ideology, category='head_of_state', is_current=True):
    from backend.models.political import PoliticalLeader
    existing = db.query(PoliticalLeader).filter(PoliticalLeader.name == name).first()
    if existing:
        existing.approval_rating = approval
        existing.ideology = ideology
        existing.title = title
        existing.party = party
        existing.category = category
        existing.is_current = is_current
        return
    leader = PoliticalLeader(
        country_code=country_code,
        name=name,
        title=title,
        party=party,
        in_office_since=_dt(office_date),
        approval_rating=approval,
        ideology=ideology,
        is_current=is_current,
        category=category,
    )
    db.add(leader)


def _seed_leaders(db: Session):
    leaders_data = [
        ("USA", "Donald Trump", "President", "Republican", "2025-01-20", 43.0, "National Populist"),
        ("CHN", "Xi Jinping", "President", "CPC", "2013-03-14", None, "Marxist-Leninist"),
        ("RUS", "Vladimir Putin", "President", "United Russia", "2012-05-07", 83.0, "Authoritarian Nationalist"),
        ("GBR", "Andy Burnham", "Prime Minister", "Labour", "2026-05-01", 42.0, "Social Democrat"),
        ("FRA", "Emmanuel Macron", "President", "Renaissance", "2017-05-14", 22.0, "Liberal Centrist"),
        ("DEU", "Friedrich Merz", "Chancellor", "CDU", "2025-05-06", 40.0, "Christian Democrat"),
        ("IND", "Narendra Modi", "Prime Minister", "BJP", "2014-05-26", 62.0, "Hindu Nationalist"),
        ("JPN", "Shigeru Ishiba", "Prime Minister", "LDP", "2024-10-01", 28.0, "Conservative Liberal"),
        ("BRA", "Lula da Silva", "President", "PT", "2023-01-01", 35.0, "Democratic Socialist"),
        ("KOR", "Lee Jae-myung", "President", "Democratic Party", "2025-07-01", 52.0, "Progressive Democrat"),
        ("TUR", "Recep Tayyip Erdogan", "President", "AKP", "2014-08-28", 40.0, "Islamist Conservative"),
        ("SAU", "Mohammed bin Salman", "Crown Prince / PM", "None", "2022-09-27", None, "Absolute Monarchist"),
        ("IRN", "Ali Khamenei", "Supreme Leader", "Independent", "1989-06-04", None, "Islamic Authoritarian"),
        ("IRN", "Masoud Pezeshkian", "President", "Reformist", "2024-07-28", None, "Islamic Reformist"),
        ("ISR", "Benjamin Netanyahu", "Prime Minister", "Likud", "2022-12-29", 35.0, "Revisionist Zionist"),
        ("UKR", "Volodymyr Zelenskyy", "President", "Servant of the People", "2019-05-20", 58.0, "Populist Liberal"),
        ("EGY", "Abdel Fattah el-Sisi", "President", "Independent", "2014-06-08", None, "Military Authoritarian"),
        ("ZAF", "Cyril Ramaphosa", "President", "ANC", "2018-02-15", 38.0, "African Nationalist"),
        ("MEX", "Claudia Sheinbaum", "President", "Morena", "2024-10-01", 58.0, "Progressive Nationalist"),
        ("ARG", "Javier Milei", "President", "La Libertad Avanza", "2023-12-10", 42.0, "Libertarian Populist"),
        ("IDN", "Prabowo Subianto", "President", "Gerindra", "2024-10-20", 65.0, "Nationalist Conservative"),
        ("PAK", "Shehbaz Sharif", "Prime Minister", "PML-N", "2024-03-03", 25.0, "Conservative Democrat"),
        ("AUS", "Anthony Albanese", "Prime Minister", "Labor", "2022-05-23", 35.0, "Social Democrat"),
        ("CAN", "Mark Carney", "Prime Minister", "Liberal", "2025-03-14", 38.0, "Progressive Liberal"),
        ("ITA", "Giorgia Meloni", "Prime Minister", "FdI", "2022-10-22", 41.0, "National Conservative"),
        ("ESP", "Pedro Sanchez", "Prime Minister", "PSOE", "2018-06-02", 30.0, "Social Democrat"),
        ("POL", "Donald Tusk", "Prime Minister", "PO", "2023-12-13", 38.0, "Liberal Conservative"),
        ("NGA", "Bola Tinubu", "President", "APC", "2023-05-29", 18.0, "Pragmatic Centrist"),
        ("PHL", "Ferdinand Marcos Jr.", "President", "PFP", "2022-06-30", 44.0, "Dynastic Populist"),
        ("TWN", "Lai Ching-te", "President", "DPP", "2024-05-20", 40.0, "Progressive Nationalist"),
        ("PRK", "Kim Jong-un", "Supreme Leader", "WPK", "2011-12-17", None, "Juche Totalitarian"),
        ("SYR", "Ahmad al-Sharaa", "De Facto Leader (HTS)", "HTS", "2024-12-08", None, "Islamist Revolutionary"),
        ("VEN", "Nicolas Maduro", "President", "PSUV", "2013-04-19", 15.0, "Bolivarian Socialist"),
        ("COL", "Gustavo Petro", "President", "Colombia Humana", "2022-08-07", 28.0, "Progressive Socialist"),
        ("THA", "Paetongtarn Shinawatra", "Prime Minister", "Pheu Thai", "2024-08-18", 48.0, "Populist Democrat"),
        ("VNM", "To Lam", "President / Gen. Secretary", "CPV", "2024-05-22", None, "Marxist-Leninist"),
        ("ETH", "Abiy Ahmed", "Prime Minister", "PP", "2018-04-02", 32.0, "Pan-Ethiopianist"),
        ("MMR", "Min Aung Hlaing", "SAC Chairman (Junta)", "Military", "2021-02-01", None, "Military Junta"),
        ("SDN", "Abdel Fattah al-Burhan", "SAF Commander", "Military", "2021-10-25", None, "Military Junta"),
        ("IRQ", "Mohammed Shia al-Sudani", "Prime Minister", "State of Law", "2022-10-27", None, "Shia Islamist"),
        ("AFG", "Hibatullah Akhundzada", "Taliban Supreme Leader", "Taliban", "2021-08-15", None, "Deobandi Theocrat"),
        ("NLD", "Dick Schoof", "Prime Minister", "Independent", "2024-07-02", 30.0, "Technocratic Centrist"),
        ("SWE", "Ulf Kristersson", "Prime Minister", "Moderate Party", "2022-10-18", 35.0, "Liberal Conservative"),
        ("NOR", "Jonas Gahr Store", "Prime Minister", "Labour", "2021-10-14", 28.0, "Social Democrat"),
        ("GRC", "Kyriakos Mitsotakis", "Prime Minister", "New Democracy", "2023-06-26", 42.0, "Liberal Conservative"),
        ("CHL", "Gabriel Boric", "President", "Social Convergence", "2022-03-11", 33.0, "Democratic Socialist"),
        ("ARE", "Mohammed bin Zayed", "President", "None", "2022-05-14", None, "Pragmatic Monarchist"),
        ("QAT", "Tamim bin Hamad Al Thani", "Emir", "None", "2013-06-25", None, "Moderate Monarchist"),
        ("COD", "Felix Tshisekedi", "President", "UDPS", "2019-01-24", 25.0, "Pragmatic Centrist"),
        ("RWA", "Paul Kagame", "President", "RPF", "2000-04-22", None, "Authoritarian Developmentalist"),
        ("SOM", "Hassan Sheikh Mohamud", "President", "Union for Peace and Development", "2022-05-15", None, "Islamist Moderate"),
        ("MLI", "Assimi Goita", "Transitional President (Junta)", "Military", "2021-06-07", None, "Military Junta"),
        ("BFA", "Ibrahim Traore", "Transitional President (Junta)", "Military", "2022-10-02", None, "Military Junta"),
        ("NER", "Abdourahamane Tchiani", "Head of State (Junta)", "Military", "2023-07-26", None, "Military Junta"),
        ("SGP", "Lawrence Wong", "Prime Minister", "PAP", "2024-05-15", 65.0, "Pragmatic Technocrat"),
        ("MYS", "Anwar Ibrahim", "Prime Minister", "PKR", "2022-11-24", 55.0, "Islamic Democrat"),
        ("PER", "Dina Boluarte", "President", "Independent", "2022-12-07", 8.0, "Centrist Pragmatist"),
        ("ECU", "Daniel Noboa", "President", "ADN", "2023-11-23", 60.0, "Centre-Right Populist"),
        ("CRI", "Rodrigo Chaves", "President", "PPSD", "2022-05-08", 35.0, "Centre-Right Liberal"),
        ("URY", "Yamandu Orsi", "President", "Frente Amplio", "2025-03-01", 55.0, "Progressive Socialist"),
        ("BOL", "Luis Arce", "President", "MAS", "2020-11-08", 22.0, "Socialist"),
        ("KEN", "William Ruto", "President", "UDA", "2022-09-13", 25.0, "Populist Conservative"),
        ("GHA", "John Mahama", "President", "NDC", "2025-01-07", 55.0, "Social Democrat"),
        ("TZA", "Samia Suluhu Hassan", "President", "CCM", "2021-03-19", 60.0, "Pragmatic Moderate"),
        ("AGO", "Joao Lourenco", "President", "MPLA", "2017-09-26", 30.0, "Authoritarian Reformist"),
        ("UGA", "Yoweri Museveni", "President", "NRM", "1986-01-29", 20.0, "Authoritarian Nationalist"),
        ("MOZ", "Daniel Chapo", "President", "FRELIMO", "2025-01-15", 35.0, "Party Loyalist"),
        ("SEN", "Bassirou Diomaye Faye", "President", "PASTEF", "2024-04-02", 65.0, "Pan-Africanist"),
        ("LBY", "Abdul Hamid Dbeibeh", "PM (GNU)", "Independent", "2021-03-15", None, "Pragmatic Businessman"),
        ("LBN", "Nawaf Salam", "Prime Minister", "Independent", "2025-01-13", None, "Moderate Reformist"),
        ("CUB", "Miguel Diaz-Canel", "President", "PCC", "2018-04-19", None, "Communist"),
        ("NIC", "Daniel Ortega", "President", "FSLN", "1985-01-10", None, "Authoritarian Socialist"),
        ("DOM", "Luis Abinader", "President", "PRM", "2020-08-16", 55.0, "Centre-Right Liberal"),
        ("GTM", "Bernardo Arevalo", "President", "Semilla", "2024-01-14", 42.0, "Progressive Democrat"),
        ("HND", "Xiomara Castro", "President", "LIBRE", "2022-01-27", 30.0, "Democratic Socialist"),
        ("JOR", "Abdullah II", "King", "None", "1999-02-07", None, "Moderate Monarchist"),
        ("BHR", "Hamad bin Isa Al Khalifa", "King", "None", "1999-03-06", None, "Constitutional Monarchist"),
        ("OMN", "Haitham bin Tariq", "Sultan", "None", "2020-01-11", None, "Moderate Monarchist"),
        ("KWT", "Mishal Al-Ahmad Al-Jaber Al-Sabah", "Emir", "None", "2023-12-16", None, "Moderate Monarchist"),
        ("MNG", "Ukhnaagiin Khurelsukh", "President", "MPP", "2021-06-25", 40.0, "Nationalist Conservative"),
        ("KAZ", "Kassym-Jomart Tokayev", "President", "Amanat", "2019-03-20", 65.0, "Authoritarian Reformist"),
        ("UZB", "Shavkat Mirziyoyev", "President", "UzLiDeP", "2016-12-14", 70.0, "Authoritarian Reformist"),
        ("AZE", "Ilham Aliyev", "President", "YAP", "2003-10-31", None, "Authoritarian Dynastic"),
        ("GEO", "Salome Zourabichvili", "President", "Independent", "2018-12-16", 30.0, "Pro-European Liberal"),
        ("SRB", "Aleksandar Vucic", "President", "SNS", "2017-05-31", 45.0, "National Populist"),
        ("HUN", "Viktor Orban", "Prime Minister", "Fidesz", "2010-05-29", 48.0, "Illiberal Conservative"),
        ("ROU", "Marcel Ciolacu", "Prime Minister", "PSD", "2023-06-15", 30.0, "Social Democrat"),
        ("BGR", "Rosen Zhelyazkov", "Prime Minister", "GERB", "2025-03-01", 25.0, "Conservative Liberal"),
        ("CZE", "Petr Fiala", "Prime Minister", "ODS", "2021-11-28", 22.0, "Liberal Conservative"),
        ("SVK", "Robert Fico", "Prime Minister", "SMER", "2023-10-25", 35.0, "National Populist"),
        ("HRV", "Andrej Plenkovic", "Prime Minister", "HDZ", "2016-10-19", 38.0, "Christian Democrat"),
        ("ALB", "Edi Rama", "Prime Minister", "PS", "2013-09-15", 32.0, "Social Democrat"),
        ("MKD", "Hristijan Mickoski", "Prime Minister", "VMRO-DPMNE", "2024-06-23", 42.0, "National Conservative"),
        ("MNE", "Milojko Spajic", "Prime Minister", "PES", "2023-10-31", 35.0, "Reform Liberal"),
        ("BIH", "Borjana Kristo", "Chair of CoM", "HDZ BiH", "2023-01-25", None, "Croatian Nationalist"),
        ("LKA", "Anura Kumara Dissanayake", "President", "JVP/NPP", "2024-09-21", 55.0, "Democratic Socialist"),
        ("BGD", "Muhammad Yunus", "Chief Adviser", "Independent", "2024-08-08", 40.0, "Social Entrepreneur"),
        ("NPL", "KP Sharma Oli", "Prime Minister", "CPN-UML", "2024-07-15", 30.0, "Nationalist Conservative"),
        ("FJI", "Sitiveni Rabuka", "Prime Minister", "People's Alliance", "2022-12-24", 35.0, "Nationalist Moderate"),
        ("JAM", "Andrew Holness", "Prime Minister", "JLP", "2016-03-03", 42.0, "Conservative"),
        ("TTO", "Stuart Young", "Prime Minister", "PNM", "2025-04-01", None, "Conservative"),
        ("ISL", "Bjarni Benediktsson", "Prime Minister", "Independence Party", "2024-04-09", 32.0, "Conservative Liberal"),
        ("CYP", "Nikos Christodoulides", "President", "Independent", "2023-02-28", 45.0, "Centrist"),
        ("LVA", "Evika Silina", "Prime Minister", "New Unity", "2023-09-15", 30.0, "Liberal Conservative"),
        ("LTU", "Gintautas Paluckas", "Prime Minister", "Social Democrats", "2024-12-11", 40.0, "Social Democrat"),
        ("EST", "Kristen Michal", "Prime Minister", "Reform Party", "2024-07-23", 35.0, "Liberal"),
        ("SVN", "Robert Golob", "Prime Minister", "GS", "2022-06-01", 25.0, "Green Liberal"),
        ("LUX", "Luc Frieden", "Prime Minister", "CSV", "2023-11-17", 40.0, "Christian Democrat"),
        # -- Extended coverage --
        ("AUT", "Karl Nehammer", "Chancellor", "OVP", "2021-12-06", 25.0, "Conservative"),
        ("BEL", "Alexander De Croo", "Prime Minister", "Open VLD", "2020-10-01", 22.0, "Liberal"),
        ("DNK", "Mette Frederiksen", "Prime Minister", "Social Democrats", "2019-06-27", 35.0, "Social Democrat"),
        ("FIN", "Petteri Orpo", "Prime Minister", "NCP", "2023-06-20", 28.0, "Conservative Liberal"),
        ("IRL", "Simon Harris", "Taoiseach", "Fine Gael", "2024-04-09", 35.0, "Liberal Conservative"),
        ("PRT", "Luis Montenegro", "Prime Minister", "PSD", "2024-04-02", 38.0, "Centre-Right"),
        ("NZL", "Christopher Luxon", "Prime Minister", "National", "2023-11-27", 32.0, "Centre-Right"),
        ("MLT", "Robert Abela", "Prime Minister", "Labour", "2020-01-13", 55.0, "Social Democrat"),
        ("BLR", "Alexander Lukashenko", "President", "Independent", "1994-07-20", None, "Authoritarian"),
        ("MDA", "Maia Sandu", "President", "PAS", "2020-12-24", 42.0, "Pro-European Liberal"),
        ("ARM", "Nikol Pashinyan", "Prime Minister", "Civil Contract", "2018-05-08", 30.0, "Liberal Reformist"),
        ("KGZ", "Sadyr Japarov", "President", "Independent", "2021-01-28", 55.0, "National Populist"),
        ("TJK", "Emomali Rahmon", "President", "PDPT", "1994-11-16", None, "Authoritarian"),
        ("TKM", "Serdar Berdimuhamedow", "President", "Democratic Party", "2022-03-19", None, "Authoritarian Dynastic"),
        ("DZA", "Abdelmadjid Tebboune", "President", "Independent", "2019-12-19", 25.0, "Military-backed Technocrat"),
        ("MAR", "Aziz Akhannouch", "Prime Minister", "RNI", "2021-10-07", 20.0, "Conservative Liberal"),
        ("TUN", "Kais Saied", "President", "Independent", "2019-10-23", 30.0, "Authoritarian Populist"),
        ("SSD", "Salva Kiir", "President", "SPLM", "2011-07-09", None, "Authoritarian Nationalist"),
        ("YEM", "Rashad al-Alimi", "Presidential Leadership Council", "Independent", "2022-04-07", None, "Coalition Government"),
        ("PSE", "Mahmoud Abbas", "President", "Fatah", "2005-01-15", 10.0, "Secular Nationalist"),
        ("CAF", "Faustin-Archange Touadera", "President", "MCU", "2016-03-30", None, "Pragmatic Centrist"),
        ("TCD", "Mahamat Idriss Deby", "President", "MPS", "2024-05-06", None, "Military Dynastic"),
        ("CMR", "Paul Biya", "President", "CPDM", "1982-11-06", None, "Authoritarian"),
        ("COG", "Denis Sassou Nguesso", "President", "PCT", "1997-10-25", None, "Authoritarian"),
        ("GAB", "Brice Oligui Nguema", "Transitional President", "Military", "2023-08-30", None, "Military Junta"),
        ("GIN", "Mamadi Doumbouya", "Transitional President", "Military", "2021-09-05", None, "Military Junta"),
        ("BEN", "Patrice Talon", "President", "Independent", "2016-04-06", 40.0, "Liberal Businessman"),
        ("TGO", "Faure Gnassingbe", "President", "UNIR", "2005-05-04", None, "Dynastic Authoritarian"),
        ("CIV", "Alassane Ouattara", "President", "RHDP", "2010-12-04", 35.0, "Liberal Technocrat"),
        ("SLE", "Julius Maada Bio", "President", "SLPP", "2018-04-04", 28.0, "Social Democrat"),
        ("LBR", "Joseph Boakai", "President", "Unity Party", "2024-01-22", 45.0, "Social Democrat"),
        ("GNB", "Umaro Sissoco Embalo", "President", "MADEM", "2020-02-27", None, "Pragmatic Nationalist"),
        ("MRT", "Mohamed Ould Ghazouani", "President", "El Insaf", "2019-08-01", 40.0, "Military-backed Moderate"),
        ("DJI", "Ismail Omar Guelleh", "President", "RPP", "1999-05-08", None, "Authoritarian"),
        ("ERI", "Isaias Afwerki", "President", "PFDJ", "1993-05-24", None, "Authoritarian"),
        ("KHM", "Hun Manet", "Prime Minister", "CPP", "2023-08-22", None, "Dynastic Authoritarian"),
        ("LAO", "Sonexay Siphandone", "Prime Minister", "LPRP", "2022-12-30", None, "Communist"),
        ("BWA", "Duma Boko", "President", "UDC", "2024-11-01", 50.0, "Liberal Democrat"),
        ("NAM", "Netumbo Nandi-Ndaitwah", "President", "SWAPO", "2025-03-21", 50.0, "Social Democrat"),
        ("ZWE", "Emmerson Mnangagwa", "President", "ZANU-PF", "2017-11-24", 20.0, "Authoritarian Nationalist"),
        ("ZMB", "Hakainde Hichilema", "President", "UPND", "2021-08-24", 35.0, "Liberal Democrat"),
        ("MWI", "Lazarus Chakwera", "President", "MCP", "2020-06-28", 20.0, "Christian Democrat"),
        ("MDG", "Andry Rajoelina", "President", "TGV", "2019-01-19", 30.0, "Populist Nationalist"),
        ("MUS", "Navin Ramgoolam", "Prime Minister", "Labour", "2024-11-12", 50.0, "Social Democrat"),
        ("SWZ", "Mswati III", "King", "None", "1986-04-25", None, "Absolute Monarchist"),
        ("LSO", "Sam Matekane", "Prime Minister", "RFP", "2022-10-28", 35.0, "Business Pragmatist"),
        ("HTI", "Transitional Presidential Council", "Collective Presidency", "Multi-party", "2024-04-25", None, "Transitional"),
        ("SLV", "Nayib Bukele", "President", "Nuevas Ideas", "2019-06-01", 85.0, "Authoritarian Populist"),
        ("PAN", "Jose Raul Mulino", "President", "RM", "2024-07-01", 45.0, "Conservative"),
        ("PRY", "Santiago Pena", "President", "ANR", "2023-08-15", 40.0, "Conservative Liberal"),
        ("GUY", "Irfaan Ali", "President", "PPP/C", "2020-08-02", 50.0, "Centre-Left"),
        ("SUR", "Chan Santokhi", "President", "VHP", "2020-07-16", 25.0, "Liberal Democrat"),
        ("PNG", "James Marape", "Prime Minister", "Pangu Pati", "2019-05-30", 35.0, "Nationalist"),
        ("XKX", "Albin Kurti", "Prime Minister", "Vetevendosje", "2021-03-22", 45.0, "Progressive Nationalist"),
        ("BDI", "Evariste Ndayishimiye", "President", "CNDD-FDD", "2020-06-18", None, "Authoritarian Nationalist"),
        ("BTN", "Tshering Tobgay", "Prime Minister", "PDP", "2024-01-28", 55.0, "Pragmatic Centrist"),
        ("MDV", "Mohamed Muizzu", "President", "PNC", "2023-11-17", 45.0, "Pro-China Conservative"),
        ("CPV", "Ulisses Correia e Silva", "Prime Minister", "MpD", "2016-04-22", 40.0, "Liberal Democrat"),
        ("FJI", "Sitiveni Rabuka", "Prime Minister", "People's Alliance", "2022-12-24", 35.0, "Nationalist Moderate"),
        ("TLS", "Xanana Gusmao", "Prime Minister", "CNRT", "2023-07-01", 60.0, "Independence Hero"),
        ("VAT", "Pope Francis", "Pope", "Catholic Church", "2013-03-13", None, "Progressive Catholic"),
        ("GMB", "Adama Barrow", "President", "NPP", "2017-01-19", 35.0, "Liberal Democrat"),
        ("GNQ", "Teodoro Obiang", "President", "PDGE", "1979-08-03", None, "Authoritarian Dynastic"),
    ]

    for data in leaders_data:
        country_code, name, title, party, office_date, approval, ideology = data
        _upsert_leader(db, country_code=country_code, name=name, title=title,
                       party=party, office_date=office_date, approval=approval,
                       ideology=ideology, category='head_of_state')

    from backend.models.political import PoliticalLeader
    starmer = db.query(PoliticalLeader).filter(PoliticalLeader.name == "Keir Starmer").first()
    if starmer:
        starmer.is_current = False
        starmer.left_office = _dt("2026-04-15")
        starmer.category = 'head_of_state'

    han = db.query(PoliticalLeader).filter(PoliticalLeader.name == "Han Duck-soo").first()
    if han:
        han.is_current = False
        han.left_office = _dt("2025-06-30")
        han.category = 'head_of_state'

    biden = db.query(PoliticalLeader).filter(PoliticalLeader.name == "Joe Biden").first()
    if biden:
        biden.is_current = False
        biden.left_office = _dt("2025-01-20")
        biden.category = 'head_of_state'

    cabinet_leaders = [
        ("USA", "Marco Rubio", "Secretary of State", "Republican", "2025-01-20", None, "Hawkish Conservative"),
        ("USA", "JD Vance", "Vice President", "Republican", "2025-01-20", None, "National Populist"),
    ]
    for data in cabinet_leaders:
        country_code, name, title, party, office_date, approval, ideology = data
        _upsert_leader(db, country_code=country_code, name=name, title=title,
                       party=party, office_date=office_date, approval=approval,
                       ideology=ideology, category='cabinet')

    _upsert_leader(db, country_code="UKR", name="Denys Shmyhal",
                   title="Prime Minister", party="Servant of the People",
                   office_date="2020-03-04", approval=None,
                   ideology="Technocratic Centrist", category='head_of_government')

    from backend.models.political import PoliticalLeader
    koretskyi = db.query(PoliticalLeader).filter(PoliticalLeader.name.ilike('%koretsk%')).all()
    for k in koretskyi:
        db.delete(k)

    logger.info("Seeded %d heads of state + %d cabinet", len(leaders_data), len(cabinet_leaders))


def _seed_business_leaders(db: Session):
    business_leaders = [
        ("USA", "Elon Musk", "CEO, Tesla / SpaceX / X", "Tesla Inc", "2008-10-01", None, "Libertarian Technocrat", "business"),
        ("USA", "Jensen Huang", "CEO, NVIDIA", "NVIDIA Corp", "1993-01-01", None, "Tech Visionary", "tech_leader"),
        ("USA", "Tim Cook", "CEO, Apple", "Apple Inc", "2011-08-24", None, "Corporate Liberal", "tech_leader"),
        ("USA", "Satya Nadella", "CEO, Microsoft", "Microsoft Corp", "2014-02-04", None, "Progressive Centrist", "tech_leader"),
        ("USA", "Sam Altman", "CEO, OpenAI", "OpenAI", "2019-03-01", None, "Techno-Optimist", "tech_leader"),
        ("USA", "Mark Zuckerberg", "CEO, Meta", "Meta Platforms", "2004-02-04", None, "Pragmatic Centrist", "tech_leader"),
        ("USA", "Jeff Bezos", "Executive Chairman, Amazon", "Amazon Inc", "1994-07-05", None, "Libertarian Centrist", "business"),
        ("USA", "Larry Fink", "CEO, BlackRock", "BlackRock Inc", "1988-01-01", None, "Stakeholder Capitalist", "business"),
        ("USA", "Jamie Dimon", "CEO, JPMorgan Chase", "JPMorgan Chase", "2005-12-31", None, "Moderate Centrist", "business"),
        ("USA", "Warren Buffett", "CEO, Berkshire Hathaway", "Berkshire Hathaway", "1970-01-01", None, "Pragmatic Centrist", "business"),
        ("FRA", "Bernard Arnault", "Chairman, LVMH", "LVMH", "1989-01-01", None, "Conservative Entrepreneur", "business"),
        ("IND", "Mukesh Ambani", "Chairman, Reliance Industries", "Reliance Industries", "2002-07-06", None, "National Capitalist", "business"),
        ("IND", "Gautam Adani", "Chairman, Adani Group", "Adani Group", "1988-01-01", None, "Infrastructure Nationalist", "business"),
        ("CHN", "Jack Ma", "Founder, Alibaba", "Alibaba Group", "1999-04-04", None, "Pragmatic Entrepreneur", "business"),
        ("CHN", "Pony Ma", "CEO, Tencent", "Tencent Holdings", "1998-11-11", None, "State-aligned Tech Leader", "tech_leader"),
        ("JPN", "Masayoshi Son", "CEO, SoftBank", "SoftBank Group", "1981-09-03", None, "Aggressive Investor", "business"),
        ("MEX", "Carlos Slim", "Chairman, Telmex / America Movil", "Grupo Carso", "1990-01-01", None, "National Capitalist", "business"),
        ("NGA", "Aliko Dangote", "CEO, Dangote Group", "Dangote Group", "1981-01-01", None, "Pan-African Capitalist", "business"),
        ("KOR", "Jay Y. Lee", "Chairman, Samsung", "Samsung Group", "2020-10-01", None, "Corporate Centrist", "business"),
        ("DEU", "Oliver Blume", "CEO, Volkswagen Group", "Volkswagen AG", "2022-09-01", None, "Industrial Pragmatist", "business"),
        ("GBR", "Demis Hassabis", "CEO, Google DeepMind", "Google DeepMind", "2014-01-27", None, "AI Safety Advocate", "tech_leader"),
        ("USA", "Sundar Pichai", "CEO, Alphabet / Google", "Alphabet Inc", "2015-10-02", None, "Corporate Progressive", "tech_leader"),
        ("USA", "Andy Jassy", "CEO, Amazon", "Amazon Inc", "2021-07-05", None, "Corporate Pragmatist", "tech_leader"),
        ("USA", "Lisa Su", "CEO, AMD", "AMD", "2014-10-08", None, "Engineering Pragmatist", "tech_leader"),
        ("ZAF", "Johann Rupert", "Chairman, Richemont", "Richemont", "1988-01-01", None, "Conservative Capitalist", "business"),
        ("SAU", "Yasir Al-Rumayyan", "Governor, PIF", "Public Investment Fund", "2015-09-01", None, "State Capitalist", "business"),
        ("GBR", "Rishi Sunak", "Investor / Former PM", "Independent", "2024-07-05", None, "Fiscal Conservative", "influential"),
        ("USA", "Bill Gates", "Co-Chair, Gates Foundation", "Gates Foundation", "2000-01-01", None, "Philanthropic Centrist", "influential"),
        ("USA", "George Soros", "Chairman, Soros Fund Management", "Open Society", "1970-01-01", None, "Liberal Internationalist", "influential"),
        ("USA", "Peter Thiel", "Co-Founder, Palantir", "Founders Fund", "2004-01-01", None, "Libertarian Nationalist", "influential"),
        ("CHN", "Ren Zhengfei", "CEO, Huawei", "Huawei", "1987-09-15", None, "State-Aligned Nationalist", "tech_leader"),
        ("KOR", "Kim Ki-nam", "Vice Chairman, Samsung Electronics", "Samsung", "2017-11-01", None, "Corporate Technocrat", "tech_leader"),
        ("TWN", "Morris Chang", "Founder, TSMC", "TSMC", "1987-02-21", None, "Industrial Visionary", "tech_leader"),
        ("TWN", "C.C. Wei", "CEO, TSMC", "TSMC", "2024-06-04", None, "Semiconductor Pragmatist", "tech_leader"),
        ("RUS", "Igor Sechin", "CEO, Rosneft", "Rosneft", "2012-05-01", None, "State Oligarch", "business"),
        ("AUS", "Gina Rinehart", "Executive Chairman, Hancock Prospecting", "Hancock Prospecting", "1992-01-01", None, "Mining Conservative", "business"),
    ]

    for data in business_leaders:
        country_code, name, title, party, office_date, approval, ideology, category = data
        _upsert_leader(db, country_code=country_code, name=name, title=title,
                       party=party, office_date=office_date, approval=approval,
                       ideology=ideology, category=category)
    logger.info("Seeded %d business/tech leaders", len(business_leaders))


def _seed_military_leaders(db: Session):
    military_leaders = [
        ("USA", "Pete Hegseth", "Secretary of Defense", "Republican", "2025-01-25", None, "MAGA Conservative"),
        ("USA", "Gen. Randy George", "Chief of Staff, US Army", "US Army", "2023-08-04", None, "Conventional Strategist"),
        ("USA", "Adm. Lisa Franchetti", "Chief of Naval Operations", "US Navy", "2023-11-02", None, "Maritime Strategist"),
        ("RUS", "Valery Gerasimov", "Chief of General Staff", "Russian Armed Forces", "2012-11-09", None, "Hybrid Warfare Doctrine"),
        ("CHN", "Liu Zhenli", "Chief of Joint Staff", "PLA", "2022-10-01", None, "PLA Modernization"),
        ("GBR", "Adm. Sir Tony Radakin", "Chief of Defence Staff", "British Armed Forces", "2021-11-30", None, "NATO Integrationist"),
        ("IND", "Gen. Upendra Dwivedi", "Chief of Army Staff", "Indian Army", "2024-06-30", None, "Strategic Realist"),
        ("ISR", "Lt Gen Herzi Halevi", "IDF Chief of Staff", "Israel Defense Forces", "2023-01-16", None, "Operational Hardliner"),
        ("UKR", "Gen. Oleksandr Syrskyi", "Commander-in-Chief", "Ukrainian Armed Forces", "2024-02-08", None, "Defensive Strategist"),
        ("FRA", "Gen. Thierry Burkhard", "Chief of Defence Staff", "French Armed Forces", "2021-07-22", None, "Expeditionary Doctrine"),
        ("DEU", "Gen. Carsten Breuer", "Inspector General", "Bundeswehr", "2023-03-17", None, "NATO Rearmament"),
        ("JPN", "Gen. Yoshihide Yoshida", "Chief of Staff, JSDF", "JSDF", "2023-03-30", None, "Indo-Pacific Strategy"),
        ("TUR", "Gen. Metin Gurak", "Chief of General Staff", "Turkish Armed Forces", "2023-08-04", None, "Neo-Ottoman Military"),
        ("PAK", "Gen. Asim Munir", "Chief of Army Staff", "Pakistan Army", "2022-11-29", None, "Establishment Conservative"),
        ("EGY", "Lt Gen Osama Askar", "Chief of Staff", "Egyptian Armed Forces", "2022-04-01", None, "Military Statist"),
        ("KOR", "Gen. Kim Seung-kyum", "Chairman, JCS", "ROK Armed Forces", "2023-10-01", None, "Peninsula Defense"),
        ("AUS", "Gen. Angus Campbell", "Chief of Defence Force", "ADF", "2018-07-06", None, "Indo-Pacific Realist"),
        ("SAU", "Gen. Fayyadh bin Hamed Al-Ruwaili", "Chief of General Staff", "Saudi Armed Forces", "2018-02-26", None, "Saudi Defense Modernizer"),
        ("IRN", "Maj Gen Mohammad Bagheri", "Chief of General Staff", "Iranian Armed Forces", "2016-06-28", None, "Revolutionary Guard Doctrine"),
        ("POL", "Gen. Wieslaw Kukula", "Chief of General Staff", "Polish Armed Forces", "2023-01-15", None, "NATO Eastern Flank"),
        ("ITA", "Adm. Giuseppe Cavo Dragone", "Chief of Defence Staff", "Italian Armed Forces", "2021-11-05", None, "Mediterranean Strategy"),
        ("CAN", "Gen. Jennie Carignan", "Chief of Defence Staff", "Canadian Armed Forces", "2024-07-18", None, "Multilateral Defense"),
        ("BRA", "Gen. Tomaz Paiva", "Army Commander", "Brazilian Army", "2023-01-02", None, "Conventional Modernizer"),
    ]

    for data in military_leaders:
        country_code, name, title, party, office_date, approval, ideology = data
        _upsert_leader(db, country_code=country_code, name=name, title=title,
                       party=party, office_date=office_date, approval=approval,
                       ideology=ideology, category='military')

    from backend.models.political import PoliticalLeader
    cq_brown = db.query(PoliticalLeader).filter(PoliticalLeader.name == "CQ Brown Jr.").first()
    if cq_brown:
        cq_brown.is_current = False
        cq_brown.left_office = _dt("2025-01-20")

    logger.info("Seeded %d military leaders", len(military_leaders))


def _seed_intelligence_leaders(db: Session):
    intel_leaders = [
        ("USA", "John Ratcliffe", "CIA Director", "CIA", "2025-01-20", None, "Conservative Hawk"),
        ("USA", "Tulsi Gabbard", "Director of National Intelligence", "ODNI", "2025-01-20", None, "Non-Interventionist"),
        ("GBR", "Ken McCallum", "Director General, MI5", "MI5", "2020-10-02", None, "Domestic Security Hawk"),
        ("GBR", "Richard Moore", "Chief, MI6 (SIS)", "SIS", "2020-10-01", None, "Western Interventionist"),
        ("RUS", "Sergei Naryshkin", "Director, SVR", "SVR", "2016-10-05", None, "Statist Intelligence"),
        ("RUS", "Alexander Bortnikov", "Director, FSB", "FSB", "2008-05-12", None, "Security Hardliner"),
        ("ISR", "David Barnea", "Director, Mossad", "Mossad", "2021-06-01", None, "Operational Pragmatist"),
        ("CHN", "Chen Yixin", "Minister of State Security", "MSS", "2023-10-01", None, "Party Security"),
        ("AUS", "Mike Burgess", "Director-General, ASIO", "ASIO", "2019-09-18", None, "Five Eyes Integration"),
        ("FRA", "Nicolas Lerner", "Director, DGSE", "DGSE", "2024-01-01", None, "French Sovereignty"),
        ("DEU", "Bruno Kahl", "President, BND", "BND", "2016-07-01", None, "European Intelligence"),
        ("IND", "Ravi Sinha", "Chief, RAW", "R&AW", "2024-07-01", None, "Strategic Intelligence"),
        ("PAK", "Lt Gen Asim Malik", "Director General, ISI", "ISI", "2024-10-01", None, "Military Intelligence"),
        ("JPN", "Takeo Akiba", "Secretary General, NSS", "National Security Secretariat", "2022-07-01", None, "Alliance-focused"),
        ("TUR", "Ibrahim Kalin", "Director, MIT", "MIT", "2023-06-03", None, "Neo-Ottoman Intelligence"),
        ("SAU", "Khalid bin Ali Al Humaidan", "President, GIP", "General Intelligence Presidency", "2015-01-01", None, "Strategic Modernizer"),
        ("KOR", "Cho Tae-yong", "Director, NIS", "National Intelligence Service", "2023-07-11", None, "Alliance Intelligence"),
    ]

    for data in intel_leaders:
        country_code, name, title, party, office_date, approval, ideology = data
        _upsert_leader(db, country_code=country_code, name=name, title=title,
                       party=party, office_date=office_date, approval=approval,
                       ideology=ideology, category='intelligence')

    from backend.models.political import PoliticalLeader
    for former_name, left_date in [
        ("William Burns", "2025-01-20"),
        ("Avril Haines", "2025-01-20"),
    ]:
        former = db.query(PoliticalLeader).filter(PoliticalLeader.name == former_name).first()
        if former:
            former.is_current = False
            former.left_office = _dt(left_date)

    logger.info("Seeded %d intelligence chiefs", len(intel_leaders))


def _seed_central_bankers(db: Session):
    bankers = [
        ("USA", "Jerome Powell", "Chair, Federal Reserve", "Federal Reserve", "2018-02-05", None, "Monetary Hawk"),
        ("FRA", "Christine Lagarde", "President, ECB", "European Central Bank", "2019-11-01", None, "Progressive Monetarist"),
        ("GBR", "Andrew Bailey", "Governor, Bank of England", "Bank of England", "2020-03-16", None, "Cautious Monetarist"),
        ("JPN", "Kazuo Ueda", "Governor, Bank of Japan", "Bank of Japan", "2023-04-09", None, "Gradual Normalizer"),
        ("CHN", "Pan Gongsheng", "Governor, PBOC", "PBOC", "2023-07-25", None, "Managed Economy"),
        ("IND", "Shaktikanta Das", "Governor, RBI", "Reserve Bank of India", "2018-12-12", None, "Growth-focused"),
        ("BRA", "Roberto Campos Neto", "President, BCB", "Central Bank of Brazil", "2019-02-28", None, "Orthodox Monetarist"),
        ("AUS", "Michele Bullock", "Governor, RBA", "Reserve Bank of Australia", "2023-09-18", None, "Inflation Hawk"),
        ("CAN", "Tiff Macklem", "Governor, Bank of Canada", "Bank of Canada", "2020-06-03", None, "Measured Dove"),
        ("TUR", "Fatih Karahan", "Governor, TCMB", "Central Bank of Turkey", "2024-02-02", None, "Orthodox Pivot"),
        ("KOR", "Rhee Chang-yong", "Governor, BOK", "Bank of Korea", "2022-04-21", None, "Stability Focused"),
        ("ZAF", "Lesetja Kganyago", "Governor, SARB", "South African Reserve Bank", "2014-11-09", None, "Inflation Targeting"),
        ("IDN", "Perry Warjiyo", "Governor, Bank Indonesia", "Bank Indonesia", "2018-05-24", None, "Stability Hawk"),
        ("MEX", "Victoria Rodriguez Ceja", "Governor, Banxico", "Banco de Mexico", "2022-01-01", None, "Moderate Dove"),
        ("NGA", "Olayemi Cardoso", "Governor, CBN", "Central Bank of Nigeria", "2023-09-22", None, "Orthodox Reformist"),
        ("SAU", "Ayman Al-Sayari", "Governor, SAMA", "Saudi Arabian Monetary Authority", "2023-01-01", None, "Vision 2030 Finance"),
        ("CHE", "Martin Schlegel", "Chairman, SNB", "Swiss National Bank", "2024-10-01", None, "Negative Rate Pioneer"),
        ("SGP", "Chia Der Jiun", "Managing Director, MAS", "Monetary Authority of Singapore", "2022-01-01", None, "Macro-Prudential"),
        ("SWE", "Erik Thedeen", "Governor, Riksbank", "Sveriges Riksbank", "2023-01-01", None, "Cautious Hawk"),
        ("POL", "Adam Glapinski", "President, NBP", "National Bank of Poland", "2016-06-21", None, "Political Dove"),
        ("ISR", "Amir Yaron", "Governor, Bank of Israel", "Bank of Israel", "2018-12-24", None, "Prudent Hawk"),
    ]

    for data in bankers:
        country_code, name, title, party, office_date, approval, ideology = data
        _upsert_leader(db, country_code=country_code, name=name, title=title,
                       party=party, office_date=office_date, approval=approval,
                       ideology=ideology, category='central_bank')
    logger.info("Seeded %d central bankers", len(bankers))


def _seed_elections(db: Session):
    from backend.models.political import Election

    elections_data = [
        ("USA", "Presidential", "2024-11-05", "completed", "Donald Trump", "Republican", 66.0,
         "Trump won 312-226 Electoral College victory over Harris.", False, 1.0),
        ("GBR", "General Election", "2024-07-04", "completed", "Keir Starmer", "Labour", 59.9,
         "Labour landslide: 411 seats. Conservatives reduced to 121.", False, 0.95),
        ("GBR", "General Election", "2026-04-15", "completed", "Andy Burnham", "Labour", 62.0,
         "Burnham succeeds Starmer as PM after leadership challenge and snap election.", True, 0.95),
        ("IND", "General Election", "2024-06-04", "completed", "Narendra Modi", "BJP", 65.8,
         "NDA coalition won 293 seats; BJP fell below 272 majority threshold alone.", False, 0.95),
        ("MEX", "Presidential", "2024-06-02", "completed", "Claudia Sheinbaum", "Morena", 61.0,
         "First female president, won with ~60% of vote.", False, 0.9),
        ("IDN", "Presidential", "2024-02-14", "completed", "Prabowo Subianto", "Gerindra", 73.0,
         "Won in first round with ~58% of vote.", False, 0.85),
        ("TWN", "Presidential", "2024-01-13", "completed", "Lai Ching-te", "DPP", 71.9,
         "DPP won third consecutive presidency with 40.1% in three-way race.", False, 0.9),
        ("RUS", "Presidential", "2024-03-17", "completed", "Vladimir Putin", "United Russia", 77.5,
         "Putin re-elected with 87.3% in widely criticised election.", False, 0.7),
        ("ZAF", "General Election", "2024-05-29", "completed", "Cyril Ramaphosa", "ANC", 58.6,
         "ANC lost majority (40.2%), formed GNU coalition with DA.", False, 0.85),
        ("DEU", "Federal Election", "2025-02-23", "completed", "Friedrich Merz", "CDU/CSU", 72.0,
         "CDU/CSU won 28.5%, formed coalition. AfD rose to second place.", True, 0.9),
        ("CAN", "Federal Election", "2025-04-28", "completed", "Mark Carney", "Liberal", 67.0,
         "Carney won majority government in snap election after Trudeau resignation.", True, 0.85),
        ("KOR", "Presidential Election", "2025-06-03", "completed", "Lee Jae-myung", "Democratic Party", 72.0,
         "Lee won snap election following Yoon impeachment with 58% of vote.", True, 0.9),
        ("USA", "Midterm Elections", "2026-11-03", "completed", None, None, 55.0,
         "All 435 House seats + 33 Senate seats.", False, 0.95),
        ("AUS", "Federal Election", "2025-05-17", "completed", "Anthony Albanese", "Labor", 64.0,
         "Labor retained government with reduced majority.", False, 0.8),
        ("BRA", "General Election", "2026-10-04", "completed", None, None, None,
         "Presidential + congressional elections.", False, 0.9),
        ("FRA", "Presidential", "2027-04-10", "upcoming", None, None, None,
         "Macron term-limited; wide-open field expected.", False, 0.9),
    ]

    for data in elections_data:
        (country_code, election_type, election_date, status, winner_name,
         winner_party, turnout_pct, result_summary, is_snap, significance) = data
        existing = db.query(Election).filter(
            Election.country_code == country_code,
            Election.election_type == election_type,
            Election.election_date == _dt(election_date),
        ).first()
        if existing:
            continue
        election = Election(
            country_code=country_code,
            election_type=election_type,
            election_date=_dt(election_date),
            status=status,
            winner_name=winner_name,
            winner_party=winner_party,
            turnout_pct=turnout_pct,
            result_summary=result_summary,
            is_snap=is_snap,
            significance=significance,
        )
        db.add(election)
    logger.info("Seeded %d elections", len(elections_data))


def _seed_political_events(db: Session):
    from backend.models.political import PoliticalEvent

    events_data = [
        ("SYR", "regime_change", "Fall of Assad Regime",
         "HTS-led rebel forces captured Damascus, ending the Assad dynasty's 53-year rule.",
         "2024-12-08", 1.0, "Complete state collapse; regional power vacuum; Iranian/Russian influence rollback.",
         ["Ahmad al-Sharaa"]),
        ("KOR", "impeachment", "South Korean President Yoon Impeached",
         "President Yoon Suk-yeol impeached after brief martial law declaration. Lee Jae-myung won snap election.",
         "2024-12-14", 0.95, "Constitutional crisis; market volatility; alliance management disruption.",
         ["Lee Jae-myung"]),
        ("GBR", "leadership_change", "Andy Burnham Becomes Prime Minister",
         "Andy Burnham won Labour leadership challenge against Keir Starmer, called snap election, won with strong majority.",
         "2026-05-01", 0.85, "New UK leadership; focus on regional investment; potential Brexit relationship reset.",
         ["Andy Burnham"]),
        ("FRA", "government_collapse", "French Government Toppled by No-Confidence",
         "PM Barnier's government fell after no-confidence motion over budget.",
         "2024-12-04", 0.8, "Political paralysis; budget uncertainty; weakened Macron presidency.",
         ["Emmanuel Macron"]),
        ("UKR", "military_escalation", "Ukraine Uses ATACMS on Russian Territory",
         "Biden authorized ATACMS use. Russia lowered nuclear threshold and fired IRBM at Dnipro.",
         "2024-11-17", 0.95, "Nuclear escalation risk; NATO-Russia tensions; arms control collapse.",
         ["Volodymyr Zelenskyy", "Vladimir Putin"]),
        ("ISR", "military_operation", "Israel-Hamas War Continues",
         "Continued operations in Gaza. ICC warrants for Netanyahu. Humanitarian crisis.",
         "2024-11-21", 0.9, "Regional destabilization; Hezbollah front; Houthi attacks.",
         ["Benjamin Netanyahu", "Lt Gen Herzi Halevi"]),
        ("DEU", "government_collapse", "German Coalition Collapses",
         "Scholz fired Finance Minister, ending SPD-Green-FDP coalition. Snap election called.",
         "2024-11-06", 0.8, "European leadership vacuum; Ukraine aid uncertainty.",
         ["Friedrich Merz"]),
        ("USA", "trade_war", "US-China Tariff Escalation",
         "100% tariffs on Chinese EVs, 50% solar, 25% steel. China retaliated with rare earth controls.",
         "2024-05-14", 0.85, "Supply chain disruption; inflation; tech decoupling.",
         ["Joe Biden", "Xi Jinping"]),
        ("PRK", "military_provocation", "North Korea Sends Troops to Russia",
         "10,000 DPRK troops deployed to Russia for Kursk operations.",
         "2024-10-20", 0.9, "New axis formation; sanctions evasion; peninsula security.",
         ["Kim Jong-un", "Vladimir Putin"]),
        ("USA", "tech_regulation", "AI Regulation Push",
         "Major AI regulation across US, EU, UK. Jensen Huang and Sam Altman testified before Congress.",
         "2025-06-01", 0.7, "Tech sector uncertainty; innovation vs regulation.",
         ["Jensen Huang", "Sam Altman"]),
        ("USA", "economic_policy", "Fed Rate Decision Impacts Markets",
         "Jerome Powell signals extended higher rates. Tech sells off. Musk warns of contraction.",
         "2026-09-15", 0.75, "Market correction risk; global capital flow disruption.",
         ["Jerome Powell", "Elon Musk", "Warren Buffett"]),
        ("CHN", "economic_crisis", "China Property Sector Crisis Deepens",
         "Major property defaults continue. Jack Ma and Pony Ma face scrutiny. PBOC intervenes.",
         "2026-03-01", 0.8, "Global deflationary pressure; supply chain shifts.",
         ["Xi Jinping", "Jack Ma", "Pan Gongsheng"]),
        ("IND", "economic_reform", "India Overtakes Japan as 4th Largest Economy",
         "India GDP surpasses Japan. Ambani and Adani infrastructure investments accelerate.",
         "2026-07-01", 0.65, "Global economic rebalancing; FDI inflows.",
         ["Narendra Modi", "Mukesh Ambani", "Gautam Adani"]),
        ("SDN", "humanitarian_crisis", "Sudan Civil War Deepens",
         "RSF and SAF fighting intensified. 12,000+ killed, 10M+ displaced.",
         "2024-06-15", 0.9, "Africa's largest displacement crisis; famine risk.",
         ["Abdel Fattah al-Burhan"]),
        ("USA", "cyber_attack", "Major US Infrastructure Cyber Attacks",
         "Chinese-linked Volt Typhoon and Russian APT29 campaigns target US infrastructure.",
         "2026-08-01", 0.85, "Critical infrastructure risk; US-China cyber tensions.",
         ["William Burns", "CQ Brown Jr."]),
    ]

    for data in events_data:
        (country_code, event_type, title, description,
         event_date, severity, impact_assessment, related_leaders) = data
        existing = db.query(PoliticalEvent).filter(PoliticalEvent.title == title).first()
        if existing:
            continue
        event = PoliticalEvent(
            country_code=country_code,
            event_type=event_type,
            title=title,
            description=description,
            event_date=_dt(event_date),
            severity=severity,
            impact_assessment=impact_assessment,
            related_leaders=related_leaders,
        )
        db.add(event)
    logger.info("Seeded %d political events", len(events_data))


def update_political_data_from_news():
    from backend.database import init_db
    init_db()
    db = SessionLocal()
    try:
        from backend.models.political import PoliticalLeader, PoliticalEvent
        from backend.models.news import NewsArticle
        from backend.models.countries import Country

        d7 = datetime.now(timezone.utc) - timedelta(days=7)
        leaders = db.query(PoliticalLeader).filter(PoliticalLeader.is_current == True).all()
        leader_names = {l.name.lower(): l for l in leaders}
        last_name_map = {}
        for l in leaders:
            parts = l.name.split()
            if len(parts) >= 2:
                last_name_map[parts[-1].lower()] = l

        articles = db.query(NewsArticle).filter(
            NewsArticle.published_at >= d7,
            NewsArticle.processed == True,
        ).all()

        leader_articles = defaultdict(list)
        leader_sentiments = defaultdict(list)

        for art in articles:
            title_lower = (art.title or '').lower()
            content_lower = (art.content or '')[:500].lower()
            text = title_lower + ' ' + content_lower

            for name_lower, leader in leader_names.items():
                if name_lower in text:
                    leader_articles[leader.id].append(art)
                    if art.sentiment_score is not None:
                        leader_sentiments[leader.id].append(art.sentiment_score)

            for last_name, leader in last_name_map.items():
                if leader.id not in leader_articles and last_name in title_lower:
                    leader_articles[leader.id].append(art)
                    if art.sentiment_score is not None:
                        leader_sentiments[leader.id].append(art.sentiment_score)

        updated = 0
        for leader in leaders:
            sents = leader_sentiments.get(leader.id, [])
            if sents:
                import numpy as np
                avg_sent = float(np.mean(sents))
                if leader.approval_rating is not None:
                    shift = avg_sent * 2
                    new_approval = max(5, min(95, leader.approval_rating + shift))
                    if abs(new_approval - leader.approval_rating) > 0.5:
                        leader.approval_rating = round(new_approval, 1)
                        updated += 1

        events_created = 0
        leaders_marked_replaced = 0
        all_countries = {c.code for c in db.query(Country).all()}

        DEPARTURE_KEYWORDS = ['resigns', 'resigned', 'ousted', 'impeached', 'removed from office',
                              'steps down', 'stepped down', 'leaves office', 'left office',
                              'no longer', 'replaced by', 'successor']
        ARRIVAL_KEYWORDS = ['elected', 'inaugurated', 'sworn in', 'takes office',
                            'new president', 'new prime minister', 'appointed',
                            'named prime minister', 'named president', 'becomes president',
                            'becomes prime minister']

        for art in articles:
            title = art.title or ''
            title_lower = title.lower()
            content_lower = (art.content or '')[:500].lower()
            full_text = title_lower + ' ' + content_lower

            if any(kw in title_lower for kw in DEPARTURE_KEYWORDS):
                country = art.primary_country
                if country and country in all_countries:
                    for name_lower, leader in leader_names.items():
                        if leader.country_code == country and name_lower in full_text:
                            if leader.is_current:
                                leader.is_current = False
                                leader.left_office = art.published_at or datetime.now(timezone.utc)
                                leaders_marked_replaced += 1
                                logger.info(f"Leader departure detected: {leader.name} ({country}) from '{art.source_name}'")

            if any(kw in title_lower for kw in ARRIVAL_KEYWORDS + DEPARTURE_KEYWORDS + ['coup']):
                country = art.primary_country
                if country and country in all_countries:
                    existing = db.query(PoliticalEvent).filter(
                        PoliticalEvent.title == title[:200]
                    ).first()
                    if not existing:
                        for kw, etype in [
                            ('elected', 'election'), ('inaugurated', 'inauguration'),
                            ('sworn in', 'inauguration'), ('resigns', 'resignation'),
                            ('ousted', 'regime_change'), ('impeached', 'impeachment'),
                            ('coup', 'regime_change'), ('appointed', 'appointment'),
                            ('steps down', 'resignation'), ('replaced by', 'leadership_change'),
                        ]:
                            if kw in title_lower:
                                event_type = etype
                                break
                        else:
                            event_type = 'political_change'

                        event = PoliticalEvent(
                            country_code=country,
                            event_type=event_type,
                            title=title[:200],
                            description=(art.content or title)[:500],
                            event_date=art.published_at or datetime.now(timezone.utc),
                            severity=art.severity or 0.7,
                            impact_assessment=f"Detected from news: {art.source_name}",
                            related_leaders=[],
                        )
                        db.add(event)
                        events_created += 1

        db.commit()
        logger.info(f"Political update: {updated} approvals updated, {events_created} events, {leaders_marked_replaced} departures detected")
    except Exception as e:
        db.rollback()
        logger.error(f"Political news update error: {e}")
    finally:
        db.close()


WIKIDATA_NAME_BLOCKLIST = {
    "Mojtaba Khamenei is dead",
    "Mojtaba Khamenei",
    "Gadi Eisenkot",
    "Ilir Meta",
    "Serhii Koretskyi",
    "Serhiy Koretskyi",
}

# Countries where head_of_government from Wikidata should keep title "President"
# (the SPARQL P6 query returns them as head_of_government but they are Presidents)
PRESIDENT_NOT_PM_COUNTRIES = {"IRN", "USA", "BRA", "ARG", "MEX", "CHL", "COL", "PER"}

MONARCH_COUNTRIES = {
    "GBR", "AUS", "CAN", "NZL", "JAM", "PNG", "BLZ", "BHS", "SLB", "TUV",
    "PLW", "GRD", "ATG", "KNA", "LCA", "VCT",
    "BEL", "NLD", "LUX", "ESP", "SWE", "NOR", "DNK", "JPN", "THA",
    "MYS", "BHR", "JOR", "KWT", "MAR", "OMN", "QAT", "SAU", "ARE",
    "BRN", "TON", "BTN", "KHM", "LSO", "SWZ",
}

MONARCH_TITLE_MAP = {
    "GBR": "King", "AUS": "King", "CAN": "King", "NZL": "King",
    "JAM": "King", "PNG": "King", "BLZ": "King", "BHS": "King",
    "SLB": "King", "TUV": "King", "PLW": "King", "GRD": "King",
    "ATG": "King", "KNA": "King", "LCA": "King", "VCT": "King",
    "BEL": "King", "NLD": "King", "LUX": "Grand Duke",
    "ESP": "King", "SWE": "King", "NOR": "King", "DNK": "King",
    "JPN": "Emperor", "THA": "King", "MYS": "King",
    "BHR": "King", "JOR": "King", "KWT": "Emir", "MAR": "King",
    "OMN": "Sultan", "QAT": "Emir", "SAU": "King", "ARE": "President",
    "BRN": "Sultan", "TON": "King", "BTN": "King",
    "KHM": "King", "LSO": "King", "SWZ": "King",
}

NO_PM_COUNTRIES = {
    "USA", "BRA", "ARG", "MEX", "CHL", "COL", "PER", "ECU", "BOL", "URY",
    "VEN", "CRI", "PAN", "GTM", "HND", "SLV", "NIC", "DOM",
    "ZAF", "NGA", "GHA", "KEN", "AGO", "BWA",
    "TUR", "CYP",
    "PHL", "IDN", "TWN",
}

import re
_CLEAN_NAME_RE = re.compile(r"[^a-zA-ZÀ-ÿ\u0100-\u017F\s\-'.()]")
_JUNK_PHRASES = re.compile(
    r"\b(is dead|was |died |formerly |née |born |also known as)\b.*",
    re.IGNORECASE,
)

def _clean_leader_name(name):
    name = _JUNK_PHRASES.sub("", name).strip()
    name = _CLEAN_NAME_RE.sub("", name).strip()
    name = re.sub(r"\s+", " ", name).strip(" .-'")
    return name if len(name) >= 2 else ""


def _names_are_similar(a, b):
    a_norm = a.lower().replace("-", " ").replace("'", "").split()
    b_norm = b.lower().replace("-", " ").replace("'", "").split()
    if a_norm == b_norm:
        return True
    a_set, b_set = set(a_norm), set(b_norm)
    if len(a_set & b_set) >= max(len(a_set), len(b_set)) - 1 and len(a_set & b_set) >= 2:
        return True
    return False


def ingest_leaders_from_wikidata():
    from backend.database import init_db
    init_db()
    import httpx as requests

    SPARQL_URL = "https://query.wikidata.org/sparql"

    HEAD_OF_STATE_QUERY = """
    SELECT DISTINCT ?countryISO ?leaderLabel ?startDate ?role
    WHERE {
      ?country wdt:P31 wd:Q6256 .
      ?country wdt:P298 ?countryISO .
      ?country p:P35 ?stmt .
      ?stmt ps:P35 ?leader .
      FILTER NOT EXISTS { ?stmt pq:P582 ?endDate }
      OPTIONAL { ?stmt pq:P580 ?startDate . }
      BIND("head_of_state" AS ?role)
      SERVICE wikibase:label { bd:serviceParam wikibase:language "en" . }
    }
    ORDER BY ?countryISO
    """

    HEAD_OF_GOV_QUERY = """
    SELECT DISTINCT ?countryISO ?leaderLabel ?startDate ?role
    WHERE {
      ?country wdt:P31 wd:Q6256 .
      ?country wdt:P298 ?countryISO .
      ?country p:P6 ?stmt .
      ?stmt ps:P6 ?leader .
      FILTER NOT EXISTS { ?stmt pq:P582 ?endDate }
      OPTIONAL { ?stmt pq:P580 ?startDate . }
      BIND("head_of_government" AS ?role)
      SERVICE wikibase:label { bd:serviceParam wikibase:language "en" . }
    }
    ORDER BY ?countryISO
    """

    PARTY_QUERY = """
    SELECT DISTINCT ?leaderLabel ?partyLabel
    WHERE {
      {
        ?country wdt:P31 wd:Q6256 .
        ?country p:P35/ps:P35 ?leader .
      } UNION {
        ?country wdt:P31 wd:Q6256 .
        ?country p:P6/ps:P6 ?leader .
      }
      ?leader wdt:P102 ?party .
      SERVICE wikibase:label { bd:serviceParam wikibase:language "en" . }
    }
    """

    db = SessionLocal()
    try:
        from backend.models.political import PoliticalLeader
        from backend.models.countries import Country

        valid_codes = {c.code for c in db.query(Country).all()}
        headers = {"User-Agent": "Vantage-Platform/1.0"}

        cleanup_count = 0
        for bad_name in WIKIDATA_NAME_BLOCKLIST:
            bad = db.query(PoliticalLeader).filter(PoliticalLeader.name == bad_name).all()
            for b in bad:
                db.delete(b)
                cleanup_count += 1
        bad_like = db.query(PoliticalLeader).filter(PoliticalLeader.name.like("%is dead%")).all()
        for b in bad_like:
            db.delete(b)
            cleanup_count += 1
        bad_like2 = db.query(PoliticalLeader).filter(PoliticalLeader.name.like("%was %")).all()
        for b in bad_like2:
            db.delete(b)
            cleanup_count += 1
        monarch_dupes = db.query(PoliticalLeader).filter(
            PoliticalLeader.country_code.in_(MONARCH_COUNTRIES),
            PoliticalLeader.category == 'head_of_state',
            PoliticalLeader.title == 'President',
        ).all()
        for md in monarch_dupes:
            correct_title = MONARCH_TITLE_MAP.get(md.country_code, "Monarch")
            others = db.query(PoliticalLeader).filter(
                PoliticalLeader.country_code == md.country_code,
                PoliticalLeader.name == md.name,
                PoliticalLeader.id != md.id,
            ).all()
            if others:
                db.delete(md)
                cleanup_count += 1
            else:
                md.title = correct_title
                cleanup_count += 1

        for no_pm_code in NO_PM_COUNTRIES:
            bad_pms = db.query(PoliticalLeader).filter(
                PoliticalLeader.country_code == no_pm_code,
                PoliticalLeader.title == "Prime Minister",
                PoliticalLeader.category.in_(["head_of_state", "head_of_government"]),
            ).all()
            for b in bad_pms:
                db.delete(b)
                cleanup_count += 1
        for iso3 in valid_codes:
            same_role = db.query(PoliticalLeader).filter(
                PoliticalLeader.country_code == iso3,
                PoliticalLeader.is_current == True,
                PoliticalLeader.category.in_(["head_of_state", "head_of_government"]),
            ).all()
            seen_names = []
            for leader in sorted(same_role, key=lambda l: l.in_office_since or datetime.min.replace(tzinfo=timezone.utc), reverse=True):
                is_dup = False
                for sn in seen_names:
                    if _names_are_similar(leader.name, sn):
                        is_dup = True
                        break
                if is_dup:
                    db.delete(leader)
                    cleanup_count += 1
                else:
                    seen_names.append(leader.name)
        if cleanup_count:
            db.flush()
            logger.info(f"Wikidata cleanup: removed {cleanup_count} bad/duplicate entries")

        leaders_data = {}

        for query_name, query in [
            ("heads_of_state", HEAD_OF_STATE_QUERY),
            ("heads_of_government", HEAD_OF_GOV_QUERY),
        ]:
            try:
                resp = requests.get(
                    SPARQL_URL,
                    params={"query": query, "format": "json"},
                    headers=headers,
                    timeout=60,
                )
                if resp.status_code != 200:
                    logger.warning(f"Wikidata {query_name} returned {resp.status_code}")
                    continue
                results = resp.json().get("results", {}).get("bindings", [])
                logger.info(f"Wikidata {query_name}: {len(results)} entries")
            except httpx.HTTPError as e:
                logger.error(f"Wikidata {query_name} request failed: {e}")
                continue

            for row in results:
                iso3 = row.get("countryISO", {}).get("value", "")
                if iso3 not in valid_codes:
                    continue
                raw_name = row.get("leaderLabel", {}).get("value", "")
                if not raw_name or raw_name.startswith("Q"):
                    continue
                name = _clean_leader_name(raw_name)
                if not name:
                    logger.debug(f"Wikidata: skipping garbage name '{raw_name}' for {iso3}")
                    continue
                if name in WIKIDATA_NAME_BLOCKLIST or raw_name in WIKIDATA_NAME_BLOCKLIST:
                    logger.debug(f"Wikidata: blocklisted '{name}' for {iso3}")
                    continue
                role = row.get("role", {}).get("value", "head_of_state")
                start_str = row.get("startDate", {}).get("value", "")

                if role == "head_of_government" and iso3 in NO_PM_COUNTRIES:
                    logger.debug(f"Wikidata: skipping PM '{name}' for {iso3} (no-PM country)")
                    continue

                key = (iso3, name)
                if key not in leaders_data:
                    leaders_data[key] = {
                        "iso3": iso3, "name": name, "role": role,
                        "start_str": start_str, "party": "", "title": "",
                    }

                if role == "head_of_government":
                    if iso3 in PRESIDENT_NOT_PM_COUNTRIES:
                        leaders_data[key]["title"] = "President"
                    else:
                        leaders_data[key]["title"] = "Prime Minister"
                elif not leaders_data[key]["title"]:
                    leaders_data[key]["title"] = MONARCH_TITLE_MAP.get(iso3, "President")

        party_map = {}
        try:
            resp = requests.get(
                SPARQL_URL,
                params={"query": PARTY_QUERY, "format": "json"},
                headers=headers,
                timeout=60,
            )
            if resp.status_code == 200:
                for row in resp.json().get("results", {}).get("bindings", []):
                    lname = row.get("leaderLabel", {}).get("value", "")
                    party = row.get("partyLabel", {}).get("value", "")
                    if lname and party and not party.startswith("Q"):
                        party_map[lname] = party
                logger.info(f"Wikidata parties: {len(party_map)} entries")
        except httpx.HTTPError as e:
            logger.error(f"Wikidata party query failed: {e}")

        formerly_removed = {
            r[0] for r in db.query(PoliticalLeader.name).filter(
                PoliticalLeader.is_current == False,
                PoliticalLeader.left_office.isnot(None),
            ).all()
        }

        by_country = defaultdict(list)
        for (iso3, name), data in leaders_data.items():
            by_country[iso3].append((name, data))
        deduped_leaders = {}
        for iso3, entries in by_country.items():
            seen = []
            for name, data in entries:
                duplicate_of = None
                for existing_name, _ in seen:
                    if _names_are_similar(name, existing_name):
                        duplicate_of = existing_name
                        break
                if duplicate_of:
                    dup_data = deduped_leaders[(iso3, duplicate_of)]
                    cur_start = data.get("start_str", "")
                    dup_start = dup_data.get("start_str", "")
                    if cur_start > dup_start:
                        del deduped_leaders[(iso3, duplicate_of)]
                        seen = [(n, d) for n, d in seen if n != duplicate_of]
                        deduped_leaders[(iso3, name)] = data
                        seen.append((name, data))
                        logger.debug(f"Wikidata dedup: '{duplicate_of}' replaced by '{name}' for {iso3}")
                    else:
                        logger.debug(f"Wikidata dedup: skipping '{name}', keeping '{duplicate_of}' for {iso3}")
                else:
                    deduped_leaders[(iso3, name)] = data
                    seen.append((name, data))

        leaders_data = deduped_leaders

        import unicodedata

        wikidata_current = defaultdict(dict)
        for (iso3, name), data in leaders_data.items():
            role_key = "head_of_government" if data["role"] == "head_of_government" else "head_of_state"
            wikidata_current[iso3][role_key] = (name, data)

        replaced = 0
        for iso3, roles in wikidata_current.items():
            for role_key, (wiki_name, wiki_data) in roles.items():
                db_cat = role_key
                if role_key == "head_of_state":
                    db_cats = ["head_of_state"]
                else:
                    db_cats = ["head_of_government", "head_of_state"]

                current_holders = db.query(PoliticalLeader).filter(
                    PoliticalLeader.country_code == iso3,
                    PoliticalLeader.is_current == True,
                    PoliticalLeader.category.in_(db_cats),
                ).all()

                wiki_norm = unicodedata.normalize("NFKD", wiki_name).encode("ascii", "ignore").decode().lower()
                title_match = wiki_data.get("title", "").lower()

                for holder in current_holders:
                    holder_norm = unicodedata.normalize("NFKD", holder.name).encode("ascii", "ignore").decode().lower()
                    is_same = _names_are_similar(wiki_name, holder.name) or wiki_norm == holder_norm
                    holder_title = (holder.title or "").lower()
                    same_role = (
                        (title_match and holder_title and title_match == holder_title) or
                        holder.category == db_cat
                    )
                    if not is_same and same_role:
                        holder.is_current = False
                        holder.left_office = datetime.now(timezone.utc)
                        replaced += 1
                        logger.info(f"Leader replaced: {holder.name} ({iso3} {holder.title}) → {wiki_name}")

        if replaced:
            db.flush()
            logger.info(f"Wikidata replacement: {replaced} former leaders marked as not current")

        added, updated = 0, 0
        for (iso3, name), data in leaders_data.items():
            if name in formerly_removed:
                continue

            party = party_map.get(name, "")
            title = data["title"] or "Head of State"

            start_date = None
            if data["start_str"]:
                try:
                    start_date = datetime.fromisoformat(data["start_str"].replace("Z", "+00:00"))
                except (ValueError, TypeError):
                    pass

            name_norm = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
            existing = db.query(PoliticalLeader).filter(
                PoliticalLeader.name == name,
                PoliticalLeader.is_current == True,
            ).first()
            if not existing:
                existing = db.query(PoliticalLeader).filter(
                    PoliticalLeader.country_code == iso3,
                    PoliticalLeader.is_current == True,
                    PoliticalLeader.category == 'head_of_state',
                ).all()
                for ex in existing:
                    ex_norm = unicodedata.normalize("NFKD", ex.name).encode("ascii", "ignore").decode()
                    if ex_norm.lower() == name_norm.lower():
                        existing = ex
                        break
                else:
                    existing = None

            if existing:
                changed = False
                if party and existing.party != party:
                    existing.party = party
                    changed = True
                cat = 'head_of_government' if data["role"] == "head_of_government" else 'head_of_state'
                if existing.category != cat:
                    existing.category = cat
                    changed = True
                if title and existing.title != title:
                    existing.title = title
                    changed = True
                if changed:
                    updated += 1
            else:
                cat = 'head_of_government' if data["role"] == "head_of_government" else 'head_of_state'
                leader = PoliticalLeader(
                    country_code=iso3,
                    name=name,
                    title=title,
                    party=party or "Independent",
                    in_office_since=start_date or datetime.now(timezone.utc),
                    ideology="Unknown",
                    is_current=True,
                    category=cat,
                )
                db.add(leader)
                added += 1

        db.commit()
        logger.info(f"Wikidata ingestion: {added} added, {updated} updated, {replaced} replaced from {len(leaders_data)} entries")

    except httpx.HTTPError as e:
        logger.error(f"Wikidata request failed: {e}")
    except Exception as e:
        db.rollback()
        logger.error(f"Wikidata ingestion error: {e}")
    finally:
        db.close()


def ingest_extended_leaders_from_wikidata():
    from backend.database import init_db
    init_db()
    import httpx as requests

    SPARQL_URL = "https://query.wikidata.org/sparql"
    headers = {"User-Agent": "Vantage-Platform/1.0"}

    CENTRAL_BANK_QUERY = """
    SELECT DISTINCT ?countryISO ?leaderLabel ?startDate ?orgLabel
    WHERE {
      ?country wdt:P31 wd:Q6256 .
      ?country wdt:P298 ?countryISO .
      ?country wdt:P1304 ?org .
      ?org wdt:P31/wdt:P279* wd:Q66344 .
      ?org p:P488 ?stmt .
      ?stmt ps:P488 ?leader .
      FILTER NOT EXISTS { ?stmt pq:P582 ?endDate }
      OPTIONAL { ?stmt pq:P580 ?startDate . }
      SERVICE wikibase:label { bd:serviceParam wikibase:language "en" . }
    }
    ORDER BY ?countryISO
    """


    db = SessionLocal()
    try:
        from backend.models.political import PoliticalLeader
        from backend.models.countries import Country
        import unicodedata

        valid_codes = {c.code for c in db.query(Country).all()}
        added = 0

        queries = [
            ("central_bank", CENTRAL_BANK_QUERY, "central_bank", "Central Bank Governor"),
        ]

        for query_label, query, category, default_title in queries:
            try:
                resp = requests.get(
                    SPARQL_URL,
                    params={"query": query, "format": "json"},
                    headers=headers,
                    timeout=60,
                )
                if resp.status_code != 200:
                    logger.warning(f"Wikidata {query_label} returned {resp.status_code}")
                    continue
                results = resp.json().get("results", {}).get("bindings", [])
                logger.info(f"Wikidata {query_label}: {len(results)} entries")
            except Exception as e:
                logger.error(f"Wikidata {query_label} request failed: {e}")
                continue

            for row in results:
                iso3 = row.get("countryISO", {}).get("value", "")
                if iso3 not in valid_codes:
                    continue
                raw_name = row.get("leaderLabel", {}).get("value", "")
                if not raw_name or raw_name.startswith("Q"):
                    continue
                name = _clean_leader_name(raw_name)
                if not name or name in WIKIDATA_NAME_BLOCKLIST:
                    continue

                title = default_title
                if query_label == "central_bank":
                    org_name = row.get("orgLabel", {}).get("value", "")
                    if org_name and not org_name.startswith("Q"):
                        title = f"Governor, {org_name}"
                elif query_label in ("defense", "foreign_affairs"):
                    pos_name = row.get("posLabel", {}).get("value", "")
                    if pos_name and not pos_name.startswith("Q"):
                        title = pos_name

                start_str = row.get("startDate", {}).get("value", "")
                start_date = None
                if start_str:
                    try:
                        start_date = datetime.fromisoformat(start_str.replace("Z", "+00:00"))
                    except (ValueError, TypeError):
                        pass

                name_norm = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
                existing = db.query(PoliticalLeader).filter(
                    PoliticalLeader.name == name,
                    PoliticalLeader.is_current == True,
                ).first()
                if not existing:
                    existing = db.query(PoliticalLeader).filter(
                        PoliticalLeader.country_code == iso3,
                        PoliticalLeader.category == category,
                        PoliticalLeader.is_current == True,
                    ).all()
                    for ex in existing:
                        ex_norm = unicodedata.normalize("NFKD", ex.name).encode("ascii", "ignore").decode()
                        if _names_are_similar(name, ex.name) or ex_norm.lower() == name_norm.lower():
                            existing = ex
                            break
                    else:
                        existing = None

                if not existing:
                    leader = PoliticalLeader(
                        country_code=iso3,
                        name=name,
                        title=title,
                        party="Independent",
                        in_office_since=start_date or datetime.now(timezone.utc),
                        ideology="Unknown",
                        is_current=True,
                        category=category,
                    )
                    db.add(leader)
                    added += 1

        db.commit()
        logger.info(f"Extended Wikidata ingestion: {added} new leaders added (central bank, defense, foreign affairs)")

    except Exception as e:
        db.rollback()
        logger.error(f"Extended Wikidata ingestion error: {e}")
    finally:
        db.close()


async def run_political_ingestion():
    seed_political_data()
    ingest_leaders_from_wikidata()
    ingest_extended_leaders_from_wikidata()
    update_political_data_from_news()
