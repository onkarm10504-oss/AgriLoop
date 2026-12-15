DISTRICT_SUBDISTRICTS = {
    "Ahilyanagar (Ahmednagar)": [
        "Parner",
        "Nagar",
        "Shrigonda",
        "Karjat",
        "Jamkhed",
        "Pathardi",
        "Shevgaon",
        "Nevasa",
        "Rahuri",
        "Sangamner",
        "Akole",
        "Kopargaon",
        "Rahata",
        "Shrirampur",
    ],
    "Pune": [
        "Haveli",
        "Pune City",
        "Mulshi",
        "Maval",
        "Khed",
        "Junnar",
        "Ambegaon",
        "Shirur",
        "Daund",
        "Indapur",
        "Baramati",
        "Purandar",
        "Bhor",
        "Velhe",
    ],
    "Satara": [
        "Satara",
        "Karad",
        "Wai",
        "Mahabaleshwar",
        "Phaltan",
        "Man",
        "Khatav",
        "Koregaon",
        "Patan",
        "Jaoli",
        "Khandala",
    ],
    "Nashik": [
        "Nashik",
        "Igatpuri",
        "Dindori",
        "Peth",
        "Trimbakeshwar",
        "Kalwan",
        "Deola",
        "Baglan",
        "Malegaon",
        "Nandgaon",
        "Chandwad",
        "Niphad",
        "Sinnar",
        "Yeola",
        "Surgana",
    ],
    "Solapur": [
        "Solapur North",
        "Solapur South",
        "Barshi",
        "Akkalkot",
        "Mohol",
        "Madha",
        "Karmala",
        "Pandharpur",
        "Malshiras",
        "Sangole",
        "Mangalvedhe",
    ],
    "Kolhapur": [
        "Karvir",
        "Panhala",
        "Shahuwadi",
        "Kagal",
        "Hatkanangale",
        "Shirol",
        "Radhanagari",
        "Gaganbawada",
        "Bhudargad",
        "Ajra",
        "Gadhinglaj",
        "Chandgad",
    ],
}


def get_district_choices():
    return [("", "-- Select District --")] + [(d, d) for d in DISTRICT_SUBDISTRICTS.keys()]


def get_all_subdistrict_choices():
    choices = [("", "-- Select Sub-District (Taluka) --")]
    for subs in DISTRICT_SUBDISTRICTS.values():
        for s in subs:
            choices.append((s, s))
    return choices