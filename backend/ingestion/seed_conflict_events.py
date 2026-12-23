"""
Seed realistic conflict events across all active conflict zones.
Run via: docker compose exec backend python -m backend.ingestion.seed_conflict_events
"""
import random
from datetime import datetime, timedelta, timezone

from backend.database import SessionLocal
from backend.models.conflict import ConflictEvent, ConflictZone
from sqlalchemy import text

ZONE_DATA = {
    "Russia-Ukraine War": {
        "country": "UKR",
        "locations": [
            ("Donetsk", 37.80, 48.00), ("Bakhmut", 38.00, 48.60),
            ("Zaporizhzhia", 35.14, 47.84), ("Kherson", 32.62, 46.63),
            ("Kharkiv", 36.23, 49.99), ("Avdiivka", 37.75, 48.14),
            ("Lyman", 37.80, 48.98), ("Tokmak", 35.70, 47.25),
            ("Kupyansk", 37.62, 49.71), ("Vuhledar", 37.25, 47.78),
            ("Robotyne", 35.84, 47.45), ("Orikhiv", 35.78, 47.56),
            ("Marinka", 37.51, 47.94), ("Kreminna", 38.22, 49.05),
        ],
        "actors": [
            ("Ukrainian Armed Forces", "state_forces", "Russian Armed Forces", "state_forces"),
            ("Ukrainian 3rd Assault Brigade", "state_forces", "Russian 72nd Motor Rifle Div", "state_forces"),
            ("Ukrainian National Guard", "state_forces", "Wagner PMC", "external_forces"),
            ("Ukrainian SOF", "state_forces", "Russian VDV Airborne", "state_forces"),
            ("Ukrainian Territorial Defence", "state_forces", "Russian Marine Infantry", "state_forces"),
        ],
        "types": ["battle", "explosion_remote_violence", "explosion_remote_violence", "battle", "strategic_development"],
        "sub_types": ["Armed clash", "Shelling/artillery", "Drone strike", "Air/drone strike", "Troop movement"],
        "notes_templates": [
            "Heavy shelling reported in {loc} area. Multiple explosions heard throughout the night.",
            "FPV drone attack on fortified positions near {loc}. Casualties reported on both sides.",
            "Artillery duel near {loc}. Civilian infrastructure damaged in surrounding areas.",
            "Assault operations near {loc}. Ukrainian forces repelled attack on defensive positions.",
            "MLRS strikes on logistics hub near {loc}. Secondary explosions observed.",
            "Kamikaze drone attack on military convoy near {loc}.",
            "Ground assault on fortified positions near {loc}. Intense close-quarters combat reported.",
        ],
        "weight": 80,
    },
    "Israel-Palestine Conflict": {
        "country": "PSE",
        "locations": [
            ("Gaza City", 34.47, 31.52), ("Khan Younis", 34.30, 31.35),
            ("Rafah", 34.25, 31.28), ("Jabalia", 34.48, 31.53),
            ("Deir al-Balah", 34.35, 31.42), ("Nuseirat", 34.39, 31.45),
            ("Beit Hanoun", 34.53, 31.54), ("Nablus", 35.26, 32.22),
            ("Jenin", 35.30, 32.46), ("Tulkarm", 35.03, 32.31),
            ("Bureij Camp", 34.38, 31.46), ("Shujayea", 34.46, 31.51),
        ],
        "actors": [
            ("Israel Defense Forces", "state_forces", "Hamas", "rebel_group"),
            ("IDF 162nd Division", "state_forces", "Al-Qassam Brigades", "rebel_group"),
            ("IDF Shin Bet", "state_forces", "Palestinian Islamic Jihad", "rebel_group"),
            ("Israeli Air Force", "state_forces", "Hamas", "rebel_group"),
            ("IDF Border Police", "state_forces", "Armed Palestinians", "militia"),
        ],
        "types": ["battle", "explosion_remote_violence", "violence_against_civilians", "explosion_remote_violence", "protest"],
        "sub_types": ["Urban warfare", "Airstrike", "Attack on civilians", "Artillery shelling", "Demonstration"],
        "notes_templates": [
            "IDF airstrike on suspected militant position in {loc}. Residential buildings damaged.",
            "Ground operations in {loc}. House-to-house searches and armed clashes reported.",
            "Rocket fire from {loc} intercepted by Iron Dome. IDF retaliatory strikes followed.",
            "Humanitarian convoy shelled near {loc}. Aid distribution disrupted.",
            "Targeted strike in {loc}. Multiple casualties reported including civilians.",
            "Exchange of fire between IDF forces and armed groups near {loc} refugee camp.",
        ],
        "weight": 70,
    },
    "Sudan Civil War": {
        "country": "SDN",
        "locations": [
            ("Khartoum", 32.53, 15.59), ("Omdurman", 32.48, 15.64),
            ("El-Fasher", 25.36, 13.63), ("Nyala", 24.88, 12.05),
            ("El-Geneina", 22.45, 13.45), ("Port Sudan", 37.22, 19.62),
            ("Wad Madani", 33.52, 14.40), ("El-Obeid", 30.22, 13.18),
            ("Bahri", 32.55, 15.65), ("Kassala", 36.40, 15.45),
        ],
        "actors": [
            ("Sudanese Armed Forces (SAF)", "state_forces", "Rapid Support Forces (RSF)", "militia"),
            ("SAF Air Force", "state_forces", "RSF paramilitaries", "militia"),
            ("SAF Artillery", "state_forces", "RSF mobile units", "militia"),
            ("Joint Resistance Forces", "rebel_group", "RSF", "militia"),
        ],
        "types": ["battle", "violence_against_civilians", "explosion_remote_violence", "battle", "riot"],
        "sub_types": ["Armed clash", "Sexual violence", "Airstrike", "Siege warfare", "Looting/property destruction"],
        "notes_templates": [
            "Heavy fighting in {loc} as SAF attempts to recapture positions from RSF.",
            "RSF forces attacked civilian areas in {loc}. Reports of looting and sexual violence.",
            "Airstrike on RSF positions in {loc}. Collateral damage to residential areas.",
            "Street battles in {loc}. Artillery and small arms fire throughout the day.",
            "RSF shelling of {loc} market area. Multiple civilian casualties reported.",
        ],
        "weight": 75,
    },
    "Myanmar Civil War": {
        "country": "MMR",
        "locations": [
            ("Sagaing", 95.98, 21.88), ("Myitkyina", 97.40, 25.38),
            ("Lashio", 97.75, 22.93), ("Monywa", 95.13, 21.91),
            ("Mandalay", 96.08, 21.97), ("Loikaw", 97.21, 19.68),
            ("Hakha", 93.60, 22.65), ("Dawei", 98.20, 14.08),
            ("Kawkareik", 98.85, 16.55), ("Hsipaw", 97.30, 22.62),
        ],
        "actors": [
            ("Myanmar National Democratic Alliance Army", "rebel_group", "Tatmadaw (Myanmar Military)", "state_forces"),
            ("People's Defence Force", "rebel_group", "Myanmar Army", "state_forces"),
            ("Kachin Independence Army", "rebel_group", "Tatmadaw", "state_forces"),
            ("Karen National Liberation Army", "rebel_group", "Tatmadaw", "state_forces"),
            ("Chin National Front", "rebel_group", "Myanmar Military Junta", "state_forces"),
        ],
        "types": ["battle", "explosion_remote_violence", "violence_against_civilians", "battle", "strategic_development"],
        "sub_types": ["Guerrilla assault", "Airstrike", "Village raid", "Ambush", "Territory captured"],
        "notes_templates": [
            "Resistance forces ambushed military convoy near {loc}. Several vehicles destroyed.",
            "Junta airstrike on {loc} area. Multiple civilian homes destroyed.",
            "PDF fighters captured military outpost near {loc}. Junta forces retreated.",
            "Tatmadaw artillery bombardment of {loc} village. Civilian displacement reported.",
            "EAO forces launched offensive near {loc}. Multiple checkpoints seized.",
        ],
        "weight": 45,
    },
    "Syrian Civil War": {
        "country": "SYR",
        "locations": [
            ("Idlib", 36.63, 35.93), ("Aleppo", 37.16, 36.20),
            ("Deir ez-Zor", 40.14, 35.33), ("Raqqa", 39.01, 35.95),
            ("Daraa", 36.10, 32.63), ("Homs", 36.72, 34.73),
            ("Al-Hasakah", 40.75, 36.50), ("Latakia", 35.78, 35.52),
            ("Qamishli", 41.23, 37.05), ("Manbij", 38.05, 36.53),
        ],
        "actors": [
            ("HTS (Hay'at Tahrir al-Sham)", "rebel_group", "Syrian Arab Army", "state_forces"),
            ("Syrian Democratic Forces (SDF)", "rebel_group", "Turkish-backed SNA", "external_forces"),
            ("Israeli Air Force", "external_forces", "Iranian IRGC positions", "external_forces"),
            ("Russian Aerospace Forces", "external_forces", "HTS militants", "rebel_group"),
            ("SDF/YPG", "rebel_group", "ISIS remnants", "rebel_group"),
        ],
        "types": ["explosion_remote_violence", "battle", "strategic_development", "explosion_remote_violence", "battle"],
        "sub_types": ["Airstrike", "Armed clash", "Agreement/ceasefire", "Drone strike", "IED explosion"],
        "notes_templates": [
            "Israeli airstrike on suspected Iranian weapons depot near {loc}.",
            "HTS offensive against regime positions near {loc}. Artillery exchanges reported.",
            "SDF operations against ISIS cells near {loc}. Several militants detained.",
            "Russian airstrikes on rebel positions in {loc} province.",
            "Turkish drone strike on SDF position near {loc}.",
        ],
        "weight": 40,
    },
    "Sahel Insurgency": {
        "country": "MLI",
        "alt_countries": ["BFA", "NER"],
        "locations": [
            ("Gao", -0.04, 16.27), ("Timbuktu", -3.01, 16.77),
            ("Mopti", -4.19, 14.49), ("Kidal", 1.73, 18.44),
            ("Djibo", -1.63, 14.10), ("Ouagadougou", -1.52, 12.37),
            ("Tillaberi", 1.45, 13.51), ("Niamey", 2.11, 13.51),
            ("Menaka", 2.40, 15.92), ("Dori", -0.03, 14.03),
        ],
        "actors": [
            ("JNIM (Jama'at Nusrat al-Islam)", "rebel_group", "Malian Armed Forces", "state_forces"),
            ("ISGS (Islamic State Greater Sahara)", "rebel_group", "Burkinabe Army", "state_forces"),
            ("Wagner Group / Africa Corps", "external_forces", "JNIM fighters", "rebel_group"),
            ("JNIM", "rebel_group", "Niger Armed Forces", "state_forces"),
            ("Tuareg separatists (CMA)", "rebel_group", "Malian Army / Wagner", "state_forces"),
        ],
        "types": ["battle", "explosion_remote_violence", "violence_against_civilians", "battle", "riot"],
        "sub_types": ["Ambush", "IED detonation", "Attack on village", "Armed clash", "Anti-government protest"],
        "notes_templates": [
            "JNIM ambush on military patrol near {loc}. Multiple soldiers killed.",
            "IED detonation on supply route near {loc}. Military vehicle destroyed.",
            "Militant attack on village near {loc}. Civilian casualties and displacement.",
            "Counterterrorism operation near {loc}. Air support from partner forces.",
            "Wagner-backed forces clashed with insurgents near {loc}.",
        ],
        "weight": 40,
    },
    "Somalia Al-Shabaab": {
        "country": "SOM",
        "locations": [
            ("Mogadishu", 45.34, 2.05), ("Beledweyne", 45.20, 4.74),
            ("Kismayo", 42.54, -0.35), ("Baidoa", 43.65, 2.11),
            ("Galkayo", 47.43, 6.77), ("El Bur", 46.62, 4.31),
            ("Marka", 44.77, 1.71), ("Dhusamareb", 46.39, 5.53),
        ],
        "actors": [
            ("Al-Shabaab", "rebel_group", "Somali National Army", "state_forces"),
            ("Al-Shabaab", "rebel_group", "AMISOM/ATMIS", "external_forces"),
            ("Somali Special Forces (Danab)", "state_forces", "Al-Shabaab", "rebel_group"),
            ("Clan militia", "militia", "Al-Shabaab", "rebel_group"),
        ],
        "types": ["battle", "explosion_remote_violence", "violence_against_civilians", "explosion_remote_violence", "battle"],
        "sub_types": ["Armed clash", "Suicide bombing", "Assassination", "IED/VBIED", "Mortar attack"],
        "notes_templates": [
            "Al-Shabaab VBIED attack in {loc}. Multiple casualties at security checkpoint.",
            "SNA offensive against al-Shabaab positions near {loc}. Territory recaptured.",
            "Al-Shabaab mortar attack on military base near {loc}.",
            "US drone strike on al-Shabaab leadership target near {loc}.",
            "Clan militia clashed with al-Shabaab fighters near {loc}.",
        ],
        "weight": 35,
    },
    "DRC Eastern Conflict": {
        "country": "COD",
        "locations": [
            ("Goma", 29.23, -1.68), ("Bukavu", 28.86, -2.51),
            ("Beni", 29.47, 0.49), ("Butembo", 29.29, 0.14),
            ("Lubero", 29.24, -0.16), ("Rutshuru", 29.45, -1.19),
            ("Masisi", 28.81, -1.40), ("Uvira", 29.14, -3.40),
        ],
        "actors": [
            ("M23 rebels", "rebel_group", "FARDC (Congolese Army)", "state_forces"),
            ("ADF (Allied Democratic Forces)", "rebel_group", "FARDC / MONUSCO", "state_forces"),
            ("Mai-Mai militia", "militia", "M23", "rebel_group"),
            ("Rwandan-backed M23", "rebel_group", "FARDC / SADC forces", "state_forces"),
        ],
        "types": ["battle", "violence_against_civilians", "battle", "explosion_remote_violence", "riot"],
        "sub_types": ["Armed clash", "Attack on village", "Territory seizure", "Mortar attack", "Anti-MONUSCO protest"],
        "notes_templates": [
            "M23 advanced on {loc}, displacing thousands of civilians.",
            "ADF attack on village near {loc}. Machete killings reported.",
            "FARDC counteroffensive near {loc}. Heavy fighting with M23 rebels.",
            "MONUSCO peacekeepers engaged in defensive action near {loc}.",
            "Anti-government protests in {loc} over security failures.",
        ],
        "weight": 35,
    },
    "Ethiopian Tigray/Amhara": {
        "country": "ETH",
        "locations": [
            ("Mekelle", 39.47, 13.50), ("Shire", 38.28, 14.10),
            ("Axum", 38.72, 14.13), ("Adwa", 38.90, 14.17),
            ("Gondar", 37.47, 12.61), ("Bahir Dar", 37.39, 11.60),
            ("Lalibela", 39.04, 12.03), ("Dessie", 39.63, 11.13),
        ],
        "actors": [
            ("Fano militia", "militia", "Ethiopian National Defence Force", "state_forces"),
            ("ENDF", "state_forces", "Fano Amhara insurgents", "militia"),
            ("Tigray People's Liberation Front", "rebel_group", "Eritrean Defence Forces", "external_forces"),
            ("Amhara regional forces", "militia", "ENDF", "state_forces"),
        ],
        "types": ["battle", "violence_against_civilians", "strategic_development", "battle", "protest"],
        "sub_types": ["Armed clash", "Extrajudicial killing", "Troop movement", "Ambush", "Anti-government protest"],
        "notes_templates": [
            "Fano fighters ambushed ENDF convoy near {loc}.",
            "ENDF security operation in {loc}. Mass arrests reported.",
            "Clashes between Fano and government forces in {loc} outskirts.",
            "Protests in {loc} against federal government military operations.",
            "Eritrean forces reported operating near {loc} border area.",
        ],
        "weight": 30,
    },
    "Yemen Civil War": {
        "country": "YEM",
        "locations": [
            ("Marib", 45.33, 15.47), ("Hodeidah", 42.95, 14.80),
            ("Sanaa", 44.21, 15.35), ("Aden", 45.04, 12.80),
            ("Taiz", 44.02, 13.58), ("Hajjah", 43.60, 15.69),
            ("Al Bayda", 45.57, 14.17), ("Shabwah", 47.02, 14.53),
        ],
        "actors": [
            ("Ansar Allah (Houthis)", "rebel_group", "Saudi-led Coalition", "external_forces"),
            ("Houthi forces", "rebel_group", "Yemeni Government forces", "state_forces"),
            ("Southern Transitional Council", "rebel_group", "Houthis", "rebel_group"),
            ("US Navy", "external_forces", "Houthi naval forces", "rebel_group"),
        ],
        "types": ["explosion_remote_violence", "battle", "explosion_remote_violence", "strategic_development", "violence_against_civilians"],
        "sub_types": ["Missile/drone attack", "Armed clash", "Naval incident", "Red Sea shipping attack", "Sniper/targeted killing"],
        "notes_templates": [
            "Houthi drone attack on coalition positions near {loc}.",
            "Frontline clashes between Houthi and government forces near {loc}.",
            "US/UK airstrike on Houthi missile sites near {loc}.",
            "Houthi anti-ship missile fired from {loc} area toward Red Sea shipping.",
            "Ground fighting intensified near {loc} as Houthis push south.",
        ],
        "weight": 30,
    },
    "Haiti Gang Crisis": {
        "country": "HTI",
        "locations": [
            ("Port-au-Prince", -72.34, 18.54), ("Cite Soleil", -72.33, 18.56),
            ("Carrefour", -72.40, 18.53), ("Delmas", -72.30, 18.55),
            ("Petion-Ville", -72.29, 18.51), ("Croix-des-Bouquets", -72.23, 18.57),
            ("Tabarre", -72.27, 18.56), ("Martissant", -72.35, 18.52),
        ],
        "actors": [
            ("Viv Ansanm gang alliance", "militia", "Haitian National Police", "state_forces"),
            ("400 Mawozo gang", "militia", "Haitian National Police", "state_forces"),
            ("Gran Grif gang", "militia", "MSS Kenya forces", "external_forces"),
            ("G-Pep coalition", "militia", "Rival gang alliance", "militia"),
            ("Armed gang fighters", "militia", "Haitian National Police", "state_forces"),
        ],
        "types": ["battle", "violence_against_civilians", "violence_against_civilians", "battle", "riot"],
        "sub_types": ["Armed clash", "Kidnapping", "Sexual violence", "Territory seizure", "Looting/arson"],
        "notes_templates": [
            "Gang fighters seized control of neighbourhood in {loc}. Residents fleeing.",
            "Mass kidnapping reported near {loc}. Ransom demands issued.",
            "Armed gang attack on residential area in {loc}. Multiple civilian casualties.",
            "HNP and MSS forces conducted operation in {loc}. Exchanges of fire reported.",
            "Gang-on-gang territorial battle in {loc}. Homes set ablaze.",
        ],
        "weight": 40,
    },
    "Mozambique Cabo Delgado Insurgency": {
        "country": "MOZ",
        "locations": [
            ("Mocimboa da Praia", 40.35, -11.35), ("Palma", 40.47, -10.78),
            ("Macomia", 40.11, -12.24), ("Muidumbe", 40.00, -11.90),
            ("Mueda", 39.56, -11.67), ("Montepuez", 38.99, -13.12),
            ("Nangade", 39.68, -11.07), ("Chiure", 40.08, -13.42),
        ],
        "actors": [
            ("Ansar al-Sunna (IS-Moz)", "rebel_group", "Mozambican Armed Forces (FADM)", "state_forces"),
            ("IS-Mozambique fighters", "rebel_group", "SADC Mission forces (SAMIM)", "external_forces"),
            ("IS-linked insurgents", "rebel_group", "Rwandan forces", "external_forces"),
            ("Insurgent fighters", "rebel_group", "FADM / local militia", "state_forces"),
        ],
        "types": ["battle", "violence_against_civilians", "battle", "explosion_remote_violence", "strategic_development"],
        "sub_types": ["Armed clash", "Village raid", "Ambush", "IED detonation", "Territory recapture"],
        "notes_templates": [
            "Insurgent attack on village near {loc}. Homes burned, civilians displaced.",
            "FADM and SADC forces engaged insurgents near {loc}. Several militants killed.",
            "Rwandan forces recaptured position near {loc}. Insurgents retreated north.",
            "IED detonation on road near {loc}. Military vehicle damaged.",
            "Beheadings reported in village near {loc}. Population fleeing southward.",
        ],
        "weight": 25,
    },
}


def seed_events():
    db = SessionLocal()
    now = datetime.now(timezone.utc)
    count = 0

    # Get valid country codes from DB
    valid_codes = set(
        r[0] for r in db.execute(text("SELECT code FROM countries")).fetchall()
    )

    # Get all conflict zones for reference
    zones = db.query(ConflictZone).all()
    zone_names = {z.name for z in zones}

    for zone_name, data in ZONE_DATA.items():
        if zone_name not in zone_names:
            print(f"  Skipping {zone_name} — not in DB")
            continue

        country = data["country"]
        if country not in valid_codes:
            print(f"  Skipping {zone_name} — {country} not in countries table")
            continue

        alt_countries = [c for c in data.get("alt_countries", []) if c in valid_codes]
        n_events = data["weight"]
        locations = data["locations"]
        actors_list = data["actors"]
        types = data["types"]
        sub_types = data["sub_types"]
        templates = data["notes_templates"]

        for i in range(n_events):
            sid = f"seed-{zone_name[:3].lower()}-{i}"

            existing = db.query(ConflictEvent.id).filter(
                ConflictEvent.source == "seed",
                ConflictEvent.source_id == sid,
            ).first()
            if existing:
                continue

            loc_name, base_lon, base_lat = random.choice(locations)
            lat = base_lat + random.uniform(-0.3, 0.3)
            lon = base_lon + random.uniform(-0.3, 0.3)

            use_country = country
            if alt_countries and random.random() < 0.3:
                use_country = random.choice(alt_countries)

            event_date = now - timedelta(
                days=random.uniform(0, 30),
                hours=random.uniform(0, 24),
            )

            etype = random.choice(types)
            sub_type = random.choice(sub_types)
            actor_set = random.choice(actors_list)
            a1, a1t, a2, a2t = actor_set

            fat = 0
            fat_civ = 0
            if etype == "battle":
                fat = random.choices([0, 1, 2, 3, 5, 8, 12, 20, 35], weights=[10, 15, 20, 15, 10, 8, 5, 3, 1])[0]
            elif etype == "explosion_remote_violence":
                fat = random.choices([0, 1, 2, 4, 7, 15, 30], weights=[15, 20, 15, 12, 8, 4, 2])[0]
                fat_civ = min(fat, random.randint(0, max(1, fat)))
            elif etype == "violence_against_civilians":
                fat = random.choices([0, 1, 2, 5, 10, 25], weights=[10, 15, 20, 15, 5, 2])[0]
                fat_civ = fat
            elif etype in ("protest", "riot"):
                fat = random.choices([0, 0, 0, 1, 2, 3], weights=[40, 20, 10, 5, 3, 1])[0]

            severity = min(1.0, 0.2 + fat * 0.03 + random.uniform(0, 0.3))
            is_state = "state_forces" in (a1t, a2t)

            note = random.choice(templates).format(loc=loc_name)

            tags = [etype]
            if fat > 10:
                tags.append("mass_casualty")
            if etype == "explosion_remote_violence":
                tags.append("remote_violence")

            ev = ConflictEvent(
                source="seed",
                source_id=sid,
                event_date=event_date,
                country_code=use_country,
                region=loc_name.split(",")[0] if "," in loc_name else loc_name,
                location_name=loc_name,
                latitude=round(lat, 4),
                longitude=round(lon, 4),
                event_type=etype,
                sub_event_type=sub_type,
                actor1=a1,
                actor1_type=a1t,
                actor2=a2,
                actor2_type=a2t,
                fatalities=fat,
                fatalities_civilians=fat_civ,
                notes=note,
                severity=round(severity, 3),
                is_state_actor_involved=is_state,
                tags=tags,
            )
            db.add(ev)
            count += 1

    db.commit()
    db.close()
    print(f"Seeded {count} conflict events")


def refresh_seed_events():
    """Delete all seed events and regenerate with fresh dates.

    Keeps the conflict map populated with 30 days of realistic events
    even though no live conflict-event API is connected yet.
    """
    db = SessionLocal()
    deleted = db.query(ConflictEvent).filter(ConflictEvent.source == "seed").delete()
    db.commit()
    db.close()
    print(f"Deleted {deleted} old seed events")
    seed_events()


if __name__ == "__main__":
    seed_events()
