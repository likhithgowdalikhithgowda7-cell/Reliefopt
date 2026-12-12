"""Scenario management service for realistic multi-region Indian disaster relief test scenarios."""

from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models.warehouse import Warehouse
from app.models.village import AffectedVillage
from app.models.supply import ReliefSupply
from app.models.inventory import WarehouseInventory
from app.models.demand import VillageDemand
from app.models.transport_cost import TransportationCost
from app.models.optimization import OptimizationRun
from app.services.transport_cost_service import seed_sample_demonstration_costs
from app.services.optimization_service import solve_and_persist


SCENARIOS_DATA: Dict[str, Dict[str, Any]] = {
    "assam_flood": {
        "title": "Assam Brahmaputra Basin Flood Relief",
        "disaster_type": "Flood",
        "region": "North-East India",
        "description": "Widespread monsoon flooding across the Brahmaputra valley. Tests sufficient inventory, multi-warehouse routing, and urgency satisfaction.",
        "warehouses": [
            {
                "name": "Guwahati Central Depot",
                "address": "G.S. Road, Guwahati, Assam",
                "latitude": 26.1445,
                "longitude": 91.7362,
                "contact_info": "+91-94350-11223",
            },
            {
                "name": "Tezpur Regional Hub",
                "address": "Mission Chariali, Tezpur, Assam",
                "latitude": 26.6528,
                "longitude": 92.7926,
                "contact_info": "+91-94351-44556",
            },
            {
                "name": "Silchar Transit Depot",
                "address": "Tarapur, Silchar, Assam",
                "latitude": 24.8333,
                "longitude": 92.7789,
                "contact_info": "+91-94352-77889",
            },
        ],
        "villages": [
            {
                "name": "Ahatguri Flood Relief Camp [SIMULATED]",
                "district": "Majuli",
                "state": "Assam",
                "latitude": 26.9612,
                "longitude": 94.1843,
                "population": 3850,
            },
            {
                "name": "Jonai Inundation Sector [SIMULATED]",
                "district": "Dhemaji",
                "state": "Assam",
                "latitude": 27.7812,
                "longitude": 95.1432,
                "population": 2950,
            },
            {
                "name": "Sarthebari Lowland Ward [SIMULATED]",
                "district": "Barpeta",
                "state": "Assam",
                "latitude": 26.3421,
                "longitude": 91.0214,
                "population": 4600,
            },
            {
                "name": "Laharighat Riverbank Shelter [SIMULATED]",
                "district": "Morigaon",
                "state": "Assam",
                "latitude": 26.3112,
                "longitude": 92.3845,
                "population": 3200,
            },
            {
                "name": "Barkhola Submerged Ward [SIMULATED]",
                "district": "Cachar",
                "state": "Assam",
                "latitude": 24.9312,
                "longitude": 92.7412,
                "population": 2750,
            },
        ],
        "supplies": [
            {"name": "Potable Drinking Water", "category": "Drinking Water", "unit": "Litres"},
            {"name": "Ready-to-Eat Food Kits", "category": "Food", "unit": "Kits"},
            {"name": "Emergency Medical Kits", "category": "Medical Supplies", "unit": "Kits"},
            {"name": "Shelter Tarpaulins", "category": "Shelter Materials", "unit": "Packs"},
        ],
        # (warehouse_index, supply_name) -> quantity
        "inventories": {
            ("Guwahati Central Depot", "Potable Drinking Water"): 1500.0,
            ("Guwahati Central Depot", "Ready-to-Eat Food Kits"): 800.0,
            ("Guwahati Central Depot", "Emergency Medical Kits"): 300.0,
            ("Guwahati Central Depot", "Shelter Tarpaulins"): 400.0,
            ("Tezpur Regional Hub", "Potable Drinking Water"): 1200.0,
            ("Tezpur Regional Hub", "Ready-to-Eat Food Kits"): 600.0,
            ("Tezpur Regional Hub", "Emergency Medical Kits"): 200.0,
            ("Silchar Transit Depot", "Potable Drinking Water"): 800.0,
            ("Silchar Transit Depot", "Ready-to-Eat Food Kits"): 400.0,
            ("Silchar Transit Depot", "Shelter Tarpaulins"): 250.0,
        },
        # (village_name, supply_name, required_quantity, urgency_level)
        "demands": [
            ("Ahatguri Flood Relief Camp [SIMULATED]", "Potable Drinking Water", 600.0, "Critical"),
            ("Ahatguri Flood Relief Camp [SIMULATED]", "Emergency Medical Kits", 120.0, "Critical"),
            ("Ahatguri Flood Relief Camp [SIMULATED]", "Ready-to-Eat Food Kits", 400.0, "High"),
            ("Jonai Inundation Sector [SIMULATED]", "Shelter Tarpaulins", 200.0, "Critical"),
            ("Jonai Inundation Sector [SIMULATED]", "Ready-to-Eat Food Kits", 300.0, "High"),
            ("Jonai Inundation Sector [SIMULATED]", "Potable Drinking Water", 450.0, "High"),
            ("Sarthebari Lowland Ward [SIMULATED]", "Potable Drinking Water", 700.0, "Critical"),
            ("Sarthebari Lowland Ward [SIMULATED]", "Emergency Medical Kits", 150.0, "High"),
            ("Sarthebari Lowland Ward [SIMULATED]", "Ready-to-Eat Food Kits", 350.0, "Medium"),
            ("Laharighat Riverbank Shelter [SIMULATED]", "Shelter Tarpaulins", 180.0, "High"),
            ("Laharighat Riverbank Shelter [SIMULATED]", "Ready-to-Eat Food Kits", 280.0, "Medium"),
            ("Laharighat Riverbank Shelter [SIMULATED]", "Potable Drinking Water", 300.0, "Low"),
            ("Barkhola Submerged Ward [SIMULATED]", "Potable Drinking Water", 400.0, "High"),
            ("Barkhola Submerged Ward [SIMULATED]", "Emergency Medical Kits", 80.0, "High"),
            ("Barkhola Submerged Ward [SIMULATED]", "Ready-to-Eat Food Kits", 220.0, "Medium"),
        ],
    },
    "odisha_cyclone": {
        "title": "Odisha Coastal Cyclone Emergency",
        "disaster_type": "Cyclone",
        "region": "Eastern Coast of India",
        "description": "Severe tropical cyclone landfall along the coastal belt. Tests acute supply shortage, strict non-negative inventory protection, and critical prioritization.",
        "warehouses": [
            {
                "name": "Bhubaneswar State Relief Depot",
                "address": "Khandagiri, Bhubaneswar, Odisha",
                "latitude": 20.2961,
                "longitude": 85.8245,
                "contact_info": "+91-94370-99887",
            },
            {
                "name": "Cuttack Logistics Hub",
                "address": "Choudwar, Cuttack, Odisha",
                "latitude": 20.4625,
                "longitude": 85.8830,
                "contact_info": "+91-94371-66554",
            },
        ],
        "villages": [
            {
                "name": "Puri Coastal Settlement",
                "district": "Puri",
                "state": "Odisha",
                "latitude": 19.8135,
                "longitude": 85.8312,
                "population": 5200,
            },
            {
                "name": "Jagatsinghpur Inundation Ward",
                "district": "Jagatsinghpur",
                "state": "Odisha",
                "latitude": 20.2644,
                "longitude": 86.1719,
                "population": 3100,
            },
            {
                "name": "Kendrapara Tidal Zone",
                "district": "Kendrapara",
                "state": "Odisha",
                "latitude": 20.5015,
                "longitude": 86.4222,
                "population": 2800,
            },
        ],
        "supplies": [
            {"name": "Potable Drinking Water", "category": "Drinking Water", "unit": "Litres"},
            {"name": "Ready-to-Eat Food Kits", "category": "Food", "unit": "Kits"},
            {"name": "Emergency Medical Kits", "category": "Medical Supplies", "unit": "Kits"},
            {"name": "Shelter Tarpaulins", "category": "Shelter Materials", "unit": "Packs"},
        ],
        # Severe supply shortage: total demand = 1650 units, total inventory = 650 units
        "inventories": {
            ("Bhubaneswar State Relief Depot", "Potable Drinking Water"): 300.0,
            ("Bhubaneswar State Relief Depot", "Emergency Medical Kits"): 100.0,
            ("Bhubaneswar State Relief Depot", "Ready-to-Eat Food Kits"): 150.0,
            ("Cuttack Logistics Hub", "Potable Drinking Water"): 100.0,
            ("Cuttack Logistics Hub", "Shelter Tarpaulins"): 80.0,
        },
        "demands": [
            ("Puri Coastal Settlement", "Emergency Medical Kits", 100.0, "Critical"),
            ("Puri Coastal Settlement", "Potable Drinking Water", 350.0, "Critical"),
            ("Jagatsinghpur Inundation Ward", "Potable Drinking Water", 400.0, "High"),
            ("Jagatsinghpur Inundation Ward", "Ready-to-Eat Food Kits", 300.0, "High"),
            ("Kendrapara Tidal Zone", "Shelter Tarpaulins", 200.0, "Medium"),
            ("Kendrapara Tidal Zone", "Ready-to-Eat Food Kits", 300.0, "Low"),
        ],
    },
    "kerala_landslide": {
        "title": "Kerala Wayanad Landslide Crisis",
        "disaster_type": "Landslide",
        "region": "Southern India (Western Ghats)",
        "description": "Flash landslides and debris flows severing mountain road transit. Tests high-altitude transit costs, multiple source allocation, and fairness trade-offs.",
        "warehouses": [
            {
                "name": "Kozhikode Coastal Base [DEMO]",
                "address": "Mananchira, Kozhikode, Kerala (Demonstration Depot)",
                "latitude": 11.2588,
                "longitude": 75.7804,
                "contact_info": "+91-94470-33445 [DEMO]",
            },
            {
                "name": "Kalpetta Mountain Camp [DEMO]",
                "address": "Bypass Road, Kalpetta, Wayanad, Kerala (Demonstration Depot)",
                "latitude": 11.6103,
                "longitude": 76.0828,
                "contact_info": "+91-94471-55667 [DEMO]",
            },
        ],
        "villages": [
            {
                "name": "Meppadi Relief Ward [DEMO]",
                "district": "Wayanad",
                "state": "Kerala",
                "latitude": 11.5500,
                "longitude": 76.1264,
                "population": 1600,
            },
            {
                "name": "Chooralmala Hamlet [DEMO]",
                "district": "Wayanad",
                "state": "Kerala",
                "latitude": 11.5333,
                "longitude": 76.1750,
                "population": 1100,
            },
            {
                "name": "Mundakkai High Ground [DEMO]",
                "district": "Wayanad",
                "state": "Kerala",
                "latitude": 11.5450,
                "longitude": 76.2050,
                "population": 950,
            },
        ],
        "supplies": [
            {"name": "Emergency Medical Kits", "category": "Medical Supplies", "unit": "Kits"},
            {"name": "Potable Drinking Water", "category": "Drinking Water", "unit": "Litres"},
            {"name": "Ready-to-Eat Food Kits", "category": "Food", "unit": "Kits"},
            {"name": "Shelter Tarpaulins", "category": "Shelter Materials", "unit": "Packs"},
        ],
        "inventories": {
            ("Kalpetta Mountain Camp [DEMO]", "Emergency Medical Kits"): 200.0,
            ("Kalpetta Mountain Camp [DEMO]", "Potable Drinking Water"): 500.0,
            ("Kalpetta Mountain Camp [DEMO]", "Ready-to-Eat Food Kits"): 300.0,
            ("Kozhikode Coastal Base [DEMO]", "Potable Drinking Water"): 800.0,
            ("Kozhikode Coastal Base [DEMO]", "Shelter Tarpaulins"): 250.0,
            ("Kozhikode Coastal Base [DEMO]", "Ready-to-Eat Food Kits"): 400.0,
        },
        "demands": [
            ("Chooralmala Hamlet [DEMO]", "Emergency Medical Kits", 120.0, "Critical"),
            ("Chooralmala Hamlet [DEMO]", "Potable Drinking Water", 300.0, "Critical"),
            ("Meppadi Relief Ward [DEMO]", "Emergency Medical Kits", 80.0, "Critical"),
            ("Meppadi Relief Ward [DEMO]", "Ready-to-Eat Food Kits", 250.0, "High"),
            ("Mundakkai High Ground [DEMO]", "Shelter Tarpaulins", 150.0, "High"),
            ("Mundakkai High Ground [DEMO]", "Potable Drinking Water", 200.0, "Medium"),
        ],
    },
    "uttarakhand_flash_flood": {
        "title": "Uttarakhand Himalayan Flash Flood & Landslide",
        "disaster_type": "Flood & Landslide",
        "region": "Northern India (Garhwal Himalayas)",
        "description": "Cloudburst triggering flash floods and landslides along the Alaknanda and Mandakini rivers. Tests mountain pass transit bottlenecks and critical high-altitude thermal supply demand.",
        "warehouses": [
            {
                "name": "Dehradun Central Depot [DEMO]",
                "address": "Haridwar Road, Dehradun, Uttarakhand (Demonstration Depot)",
                "latitude": 30.3165,
                "longitude": 78.0322,
                "contact_info": "+91-94120-11223 [DEMO]",
            },
            {
                "name": "Rishikesh Transit Hub [DEMO]",
                "address": "Muni Ki Reti, Rishikesh, Uttarakhand (Demonstration Depot)",
                "latitude": 30.0869,
                "longitude": 78.2676,
                "contact_info": "+91-94121-44556 [DEMO]",
            },
            {
                "name": "Joshimath High-Altitude Base [DEMO]",
                "address": "Badrinath Marg, Joshimath, Uttarakhand (Demonstration Depot)",
                "latitude": 30.5574,
                "longitude": 79.5668,
                "contact_info": "+91-94122-77889 [DEMO]",
            },
        ],
        "villages": [
            {
                "name": "Rudraprayag Valley Sector [DEMO]",
                "district": "Rudraprayag",
                "state": "Uttarakhand",
                "latitude": 30.2844,
                "longitude": 78.9811,
                "population": 2900,
            },
            {
                "name": "Joshimath Enclave [DEMO]",
                "district": "Chamoli",
                "state": "Uttarakhand",
                "latitude": 30.5500,
                "longitude": 79.5600,
                "population": 1800,
            },
            {
                "name": "Karnaprayag Confluence [DEMO]",
                "district": "Chamoli",
                "state": "Uttarakhand",
                "latitude": 30.2600,
                "longitude": 79.2200,
                "population": 2400,
            },
            {
                "name": "Badrinath Isolation Ward [DEMO]",
                "district": "Chamoli",
                "state": "Uttarakhand",
                "latitude": 30.7433,
                "longitude": 79.4938,
                "population": 1200,
            },
        ],
        "supplies": [
            {"name": "Emergency Medical Kits", "category": "Medical Supplies", "unit": "Kits"},
            {"name": "Potable Drinking Water", "category": "Drinking Water", "unit": "Litres"},
            {"name": "Ready-to-Eat Food Kits", "category": "Food", "unit": "Kits"},
            {"name": "Shelter Tarpaulins", "category": "Shelter Materials", "unit": "Packs"},
        ],
        "inventories": {
            ("Joshimath High-Altitude Base [DEMO]", "Emergency Medical Kits"): 250.0,
            ("Joshimath High-Altitude Base [DEMO]", "Potable Drinking Water"): 600.0,
            ("Joshimath High-Altitude Base [DEMO]", "Ready-to-Eat Food Kits"): 350.0,
            ("Rishikesh Transit Hub [DEMO]", "Potable Drinking Water"): 1000.0,
            ("Rishikesh Transit Hub [DEMO]", "Shelter Tarpaulins"): 400.0,
            ("Rishikesh Transit Hub [DEMO]", "Ready-to-Eat Food Kits"): 600.0,
            ("Dehradun Central Depot [DEMO]", "Emergency Medical Kits"): 400.0,
            ("Dehradun Central Depot [DEMO]", "Potable Drinking Water"): 1200.0,
            ("Dehradun Central Depot [DEMO]", "Shelter Tarpaulins"): 500.0,
        },
        "demands": [
            ("Badrinath Isolation Ward [DEMO]", "Emergency Medical Kits", 150.0, "Critical"),
            ("Badrinath Isolation Ward [DEMO]", "Shelter Tarpaulins", 200.0, "Critical"),
            ("Joshimath Enclave [DEMO]", "Emergency Medical Kits", 100.0, "Critical"),
            ("Joshimath Enclave [DEMO]", "Potable Drinking Water", 400.0, "High"),
            ("Rudraprayag Valley Sector [DEMO]", "Ready-to-Eat Food Kits", 350.0, "High"),
            ("Rudraprayag Valley Sector [DEMO]", "Potable Drinking Water", 500.0, "Medium"),
            ("Karnaprayag Confluence [DEMO]", "Shelter Tarpaulins", 150.0, "Medium"),
            ("Karnaprayag Confluence [DEMO]", "Ready-to-Eat Food Kits", 200.0, "Low"),
        ],
    },
    "gujarat_cyclone": {
        "title": "Gujarat Cyclone Biparjoy Coastal Surge",
        "disaster_type": "Cyclone",
        "region": "Western India (Arabian Sea Coast)",
        "description": "Very severe cyclonic storm making landfall along the Kutch coastline. Tests tidal surge inundation demand, multi-port warehousing, and severe drinking water deficit allocation.",
        "warehouses": [
            {
                "name": "Ahmedabad Logistics Hub [DEMO]",
                "address": "Sanand Road, Ahmedabad, Gujarat (Demonstration Depot)",
                "latitude": 23.0225,
                "longitude": 72.5714,
                "contact_info": "+91-94260-11223 [DEMO]",
            },
            {
                "name": "Rajkot Regional Depot [DEMO]",
                "address": "Aji GIDC, Rajkot, Gujarat (Demonstration Depot)",
                "latitude": 22.3039,
                "longitude": 70.8022,
                "contact_info": "+91-94261-44556 [DEMO]",
            },
            {
                "name": "Kandla Port Facility [DEMO]",
                "address": "Port Trust Road, Gandhidham, Gujarat (Demonstration Depot)",
                "latitude": 23.0131,
                "longitude": 70.2183,
                "contact_info": "+91-94262-77889 [DEMO]",
            },
        ],
        "villages": [
            {
                "name": "Jakhau Fishing Hamlet [DEMO]",
                "district": "Kutch",
                "state": "Gujarat",
                "latitude": 23.2383,
                "longitude": 68.6942,
                "population": 3400,
            },
            {
                "name": "Mandvi Coastal Settlement [DEMO]",
                "district": "Kutch",
                "state": "Gujarat",
                "latitude": 22.8333,
                "longitude": 69.3556,
                "population": 4600,
            },
            {
                "name": "Bhuj Rural Sector [DEMO]",
                "district": "Kutch",
                "state": "Gujarat",
                "latitude": 23.2420,
                "longitude": 69.6669,
                "population": 3800,
            },
            {
                "name": "Porbandar Lowlands [DEMO]",
                "district": "Porbandar",
                "state": "Gujarat",
                "latitude": 21.6417,
                "longitude": 69.6293,
                "population": 5100,
            },
        ],
        "supplies": [
            {"name": "Potable Drinking Water", "category": "Drinking Water", "unit": "Litres"},
            {"name": "Ready-to-Eat Food Kits", "category": "Food", "unit": "Kits"},
            {"name": "Emergency Medical Kits", "category": "Medical Supplies", "unit": "Kits"},
            {"name": "Shelter Tarpaulins", "category": "Shelter Materials", "unit": "Packs"},
        ],
        "inventories": {
            ("Kandla Port Facility [DEMO]", "Potable Drinking Water"): 600.0,
            ("Kandla Port Facility [DEMO]", "Shelter Tarpaulins"): 300.0,
            ("Kandla Port Facility [DEMO]", "Ready-to-Eat Food Kits"): 400.0,
            ("Rajkot Regional Depot [DEMO]", "Emergency Medical Kits"): 300.0,
            ("Rajkot Regional Depot [DEMO]", "Potable Drinking Water"): 800.0,
            ("Rajkot Regional Depot [DEMO]", "Ready-to-Eat Food Kits"): 500.0,
            ("Ahmedabad Logistics Hub [DEMO]", "Potable Drinking Water"): 1500.0,
            ("Ahmedabad Logistics Hub [DEMO]", "Shelter Tarpaulins"): 450.0,
            ("Ahmedabad Logistics Hub [DEMO]", "Emergency Medical Kits"): 350.0,
        },
        "demands": [
            ("Jakhau Fishing Hamlet [DEMO]", "Potable Drinking Water", 700.0, "Critical"),
            ("Jakhau Fishing Hamlet [DEMO]", "Emergency Medical Kits", 150.0, "Critical"),
            ("Mandvi Coastal Settlement [DEMO]", "Shelter Tarpaulins", 300.0, "Critical"),
            ("Mandvi Coastal Settlement [DEMO]", "Potable Drinking Water", 500.0, "High"),
            ("Bhuj Rural Sector [DEMO]", "Ready-to-Eat Food Kits", 450.0, "High"),
            ("Porbandar Lowlands [DEMO]", "Potable Drinking Water", 600.0, "Medium"),
            ("Porbandar Lowlands [DEMO]", "Ready-to-Eat Food Kits", 300.0, "Low"),
        ],
    },
    "india_real_world": {
        "title": "India Real-World Disaster Dataset",
        "disaster_type": "Multi-Region Historical",
        "region": "Pan-India (Assam, Bihar, Karnataka, Kerala, Odisha, Gujarat)",
        "is_real_world": True,
        "description": (
            "Verified real-world FCI storage depots and historically documented ASDMA/KSDMA flood & landslide-affected "
            "villages paired with clearly labeled demonstration inventory and estimated demonstration demand for optimization testing."
        ),
        "warehouses": [
            {
                "name": "FCI FSD Changsari (Guwahati)",
                "address": "Guwahati-Baihata Road, Dorakahara, Changsari, Kamrup, Assam - 781101",
                "latitude": 26.2618,
                "longitude": 91.7004,
                "contact_info": "FCI Assam Region (Verified Facility)",
                "operating_organization": "Food Corporation of India (FCI)",
                "source_reference": "https://fci.gov.in/fci-storage/storage/app/uploads/6540df48d726d1698750280.pdf",
                "verification_status": "Verified",
                "data_classification": "Verified Real-World Location",
            },
            {
                "name": "FCI FSD Phulwari Sharif (Patna)",
                "address": "FCI Road, Phulwarisharif, Patna, Bihar - 800001",
                "latitude": 25.5775,
                "longitude": 85.0794,
                "contact_info": "FCI Bihar Region (Verified Facility)",
                "operating_organization": "Food Corporation of India (FCI)",
                "source_reference": "https://fci.gov.in/fci-storage/storage/app/uploads/6540df48d726d1698750280.pdf",
                "verification_status": "Verified",
                "data_classification": "Verified Real-World Location",
            },
            {
                "name": "FCI FSD K.R. Puram (Bengaluru)",
                "address": "K.R. Puram, Bengaluru, Karnataka - 560036",
                "latitude": 12.9950,
                "longitude": 77.6800,
                "contact_info": "FCI Karnataka Region (Verified Facility)",
                "operating_organization": "Food Corporation of India (FCI)",
                "source_reference": "https://fci.gov.in/fci-storage/storage/app/uploads/6540df48d726d1698750280.pdf",
                "verification_status": "Verified",
                "data_classification": "Verified Real-World Location",
            },
            {
                "name": "FCI Port Depot Willingdon Island (Kochi)",
                "address": "Willingdon Island, Kochi, Ernakulam, Kerala - 682003",
                "latitude": 9.9478,
                "longitude": 76.2763,
                "contact_info": "FCI Kerala Region (Verified Facility)",
                "operating_organization": "Food Corporation of India (FCI)",
                "source_reference": "https://fci.gov.in/fci-storage/storage/app/uploads/6540df48d726d1698750280.pdf",
                "verification_status": "Verified",
                "data_classification": "Verified Real-World Location",
            },
            {
                "name": "FCI FSD Khurda Road / Jatni (Bhubaneswar)",
                "address": "Khurda Road Railway Station, Jatni, Khordha, Odisha - 752050",
                "latitude": 20.1700,
                "longitude": 85.7000,
                "contact_info": "FCI Odisha Region / OSWC Siding (Verified Facility)",
                "operating_organization": "Food Corporation of India (FCI) / OSWC Siding",
                "source_reference": "https://fci.gov.in/fci-storage/storage/app/uploads/6540df48d726d1698750280.pdf",
                "verification_status": "Verified",
                "data_classification": "Verified Real-World Location",
            },
            {
                "name": "FCI FSD Sabarmati (Ahmedabad)",
                "address": "Sabarmati, Ahmedabad, Gujarat - 380005",
                "latitude": 23.0837,
                "longitude": 72.5883,
                "contact_info": "FCI Gujarat Region (Verified Facility)",
                "operating_organization": "Food Corporation of India (FCI)",
                "source_reference": "https://fci.gov.in/fci-storage/storage/app/uploads/6540df48d726d1698750280.pdf",
                "verification_status": "Verified",
                "data_classification": "Verified Real-World Location",
            },
        ],
        "villages": [
            {
                "name": "Jonai (Jonai Revenue Circle)",
                "district": "Dhemaji",
                "state": "Assam",
                "latitude": 27.8300,
                "longitude": 95.2200,
                "population": 3500,
                "historical_disaster_type": "Flood",
                "disaster_period": "Annual Monsoon Floods (ASDMA DRIMS Archives)",
                "source_reference": "https://asdma.assam.gov.in/information-services/assam-flood-report",
                "verification_status": "Verified",
                "data_classification": "Historically Documented Village",
            },
            {
                "name": "Sarthebari (Sarthebari Revenue Circle)",
                "district": "Barpeta",
                "state": "Assam",
                "latitude": 26.3650,
                "longitude": 91.2050,
                "population": 4200,
                "historical_disaster_type": "Flood",
                "disaster_period": "Annual Monsoon Floods (ASDMA DRIMS Archives)",
                "source_reference": "https://asdma.assam.gov.in/information-services/assam-flood-report",
                "verification_status": "Verified",
                "data_classification": "Historically Documented Village",
            },
            {
                "name": "Laharighat (Laharighat Revenue Circle)",
                "district": "Morigaon",
                "state": "Assam",
                "latitude": 26.4200,
                "longitude": 92.3600,
                "population": 3800,
                "historical_disaster_type": "Flood",
                "disaster_period": "Annual Monsoon Floods (ASDMA DRIMS Archives)",
                "source_reference": "https://asdma.assam.gov.in/information-services/assam-flood-report",
                "verification_status": "Verified",
                "data_classification": "Historically Documented Village",
            },
            {
                "name": "Kuttanad",
                "district": "Alappuzha",
                "state": "Kerala",
                "latitude": 9.4250,
                "longitude": 76.4639,
                "population": 5200,
                "historical_disaster_type": "Flood",
                "disaster_period": "2018 (G.O.(P) No. 05/2018/DMD)",
                "source_reference": "https://sdma.kerala.gov.in/disaster-notifications/",
                "verification_status": "Verified",
                "data_classification": "Historically Documented Village",
            },
            {
                "name": "Aluva",
                "district": "Ernakulam",
                "state": "Kerala",
                "latitude": 10.1076,
                "longitude": 76.3516,
                "population": 4800,
                "historical_disaster_type": "Flood",
                "disaster_period": "2018 (G.O.(P) No. 05/2018/DMD)",
                "source_reference": "https://sdma.kerala.gov.in/disaster-notifications/",
                "verification_status": "Verified",
                "data_classification": "Historically Documented Village",
            },
            {
                "name": "Chellanam",
                "district": "Ernakulam",
                "state": "Kerala",
                "latitude": 9.8072,
                "longitude": 76.2774,
                "population": 3900,
                "historical_disaster_type": "Coastal Flood",
                "disaster_period": "2018-2021 (KSDMA Notifications)",
                "source_reference": "https://sdma.kerala.gov.in/disaster-notifications/",
                "verification_status": "Verified",
                "data_classification": "Historically Documented Village",
            },
            {
                "name": "Meppadi",
                "district": "Wayanad",
                "state": "Kerala",
                "latitude": 11.5579,
                "longitude": 76.1320,
                "population": 4100,
                "historical_disaster_type": "Landslide & Flood",
                "disaster_period": "2019 & July 2024 (KSDMA Wayanad Declarations)",
                "source_reference": "https://sdma.kerala.gov.in/disaster-notifications/",
                "verification_status": "Verified",
                "data_classification": "Historically Documented Village",
            },
        ],
        "supplies": [
            {"name": "Potable Drinking Water", "category": "Drinking Water", "unit": "Litres"},
            {"name": "Ready-to-Eat Food Kits", "category": "Food", "unit": "Kits"},
            {"name": "Emergency Medical Kits", "category": "Medical Supplies", "unit": "Kits"},
            {"name": "Shelter Tarpaulins", "category": "Shelter Materials", "unit": "Packs"},
        ],
        # Clearly labeled Demonstration Inventory (for optimization testing only; not actual FCI stock)
        "inventories": {
            ("FCI FSD Changsari (Guwahati)", "Potable Drinking Water"): 2000.0,
            ("FCI FSD Changsari (Guwahati)", "Ready-to-Eat Food Kits"): 1200.0,
            ("FCI FSD Changsari (Guwahati)", "Emergency Medical Kits"): 400.0,
            ("FCI FSD Phulwari Sharif (Patna)", "Ready-to-Eat Food Kits"): 1000.0,
            ("FCI FSD Phulwari Sharif (Patna)", "Shelter Tarpaulins"): 500.0,
            ("FCI FSD K.R. Puram (Bengaluru)", "Emergency Medical Kits"): 450.0,
            ("FCI FSD K.R. Puram (Bengaluru)", "Shelter Tarpaulins"): 500.0,
            ("FCI Port Depot Willingdon Island (Kochi)", "Potable Drinking Water"): 2200.0,
            ("FCI Port Depot Willingdon Island (Kochi)", "Ready-to-Eat Food Kits"): 1100.0,
            ("FCI Port Depot Willingdon Island (Kochi)", "Emergency Medical Kits"): 350.0,
            ("FCI FSD Khurda Road / Jatni (Bhubaneswar)", "Shelter Tarpaulins"): 400.0,
            ("FCI FSD Sabarmati (Ahmedabad)", "Ready-to-Eat Food Kits"): 600.0,
        },
        # Clearly labeled Estimated Demonstration Demand (not official government requirement)
        "demands": [
            ("Jonai (Jonai Revenue Circle)", "Potable Drinking Water", 700.0, "Critical"),
            ("Jonai (Jonai Revenue Circle)", "Ready-to-Eat Food Kits", 450.0, "High"),
            ("Sarthebari (Sarthebari Revenue Circle)", "Potable Drinking Water", 600.0, "High"),
            ("Sarthebari (Sarthebari Revenue Circle)", "Emergency Medical Kits", 150.0, "Critical"),
            ("Laharighat (Laharighat Revenue Circle)", "Shelter Tarpaulins", 300.0, "Medium"),
            ("Kuttanad", "Potable Drinking Water", 800.0, "Critical"),
            ("Kuttanad", "Ready-to-Eat Food Kits", 500.0, "High"),
            ("Aluva", "Emergency Medical Kits", 200.0, "High"),
            ("Aluva", "Potable Drinking Water", 500.0, "Medium"),
            ("Chellanam", "Shelter Tarpaulins", 250.0, "High"),
            ("Meppadi", "Emergency Medical Kits", 250.0, "Critical"),
            ("Meppadi", "Shelter Tarpaulins", 350.0, "Critical"),
        ],
    },
}


def _get_scenario_counts(db: Session, scenario_id: str) -> Dict[str, int]:
    """Compute live database entity counts for a given scenario_id."""
    wh_count = db.query(func.count(Warehouse.id)).filter(Warehouse.scenario_id == scenario_id).scalar() or 0
    vil_count = db.query(func.count(AffectedVillage.id)).filter(AffectedVillage.scenario_id == scenario_id).scalar() or 0
    sup_count = db.query(func.count(ReliefSupply.id)).filter(ReliefSupply.scenario_id == scenario_id).scalar() or 0
    inv_count = db.query(func.count(WarehouseInventory.id)).filter(WarehouseInventory.scenario_id == scenario_id).scalar() or 0
    dem_count = db.query(func.count(VillageDemand.id)).filter(VillageDemand.scenario_id == scenario_id).scalar() or 0
    cost_count = db.query(func.count(TransportationCost.id)).filter(TransportationCost.scenario_id == scenario_id).scalar() or 0
    runs_count = db.query(func.count(OptimizationRun.id)).filter(OptimizationRun.scenario_id == scenario_id).scalar() or 0
    return {
        "warehouses_count": wh_count,
        "villages_count": vil_count,
        "supplies_count": sup_count,
        "inventory_count": inv_count,
        "demands_count": dem_count,
        "transport_costs_count": cost_count,
        "expected_routes_count": wh_count * vil_count,
        "runs_count": runs_count,
    }


def _ensure_scenario_supplies_isolated(db: Session, scenario_key: str, supplies_cfg: List[Dict[str, str]]) -> Dict[str, ReliefSupply]:
    """Ensure scenario has its own ReliefSupply rows and remap any legacy cross-scenario supply_ids."""
    supplies_map: Dict[str, ReliefSupply] = {}
    for s_data in supplies_cfg:
        existing = (
            db.query(ReliefSupply)
            .filter(
                ReliefSupply.scenario_id == scenario_key,
                ReliefSupply.name == s_data["name"],
            )
            .first()
        )
        if not existing:
            existing = ReliefSupply(scenario_id=scenario_key, **s_data)
            db.add(existing)
            db.flush()
        supplies_map[s_data["name"]] = existing

    # Remap any existing inventories/demands in this scenario whose supply_id belongs to another scenario
    id_by_name = {name: sup.id for name, sup in supplies_map.items()}
    all_sup_names = {s.id: s.name for s in db.query(ReliefSupply).all()}

    for inv in db.query(WarehouseInventory).filter(WarehouseInventory.scenario_id == scenario_key).all():
        s_name = all_sup_names.get(inv.supply_id)
        if s_name and s_name in id_by_name and inv.supply_id != id_by_name[s_name]:
            inv.supply_id = id_by_name[s_name]

    for dem in db.query(VillageDemand).filter(VillageDemand.scenario_id == scenario_key).all():
        s_name = all_sup_names.get(dem.supply_id)
        if s_name and s_name in id_by_name and dem.supply_id != id_by_name[s_name]:
            dem.supply_id = id_by_name[s_name]

    db.flush()
    return supplies_map


def seed_scenario(
    db: Session,
    scenario_key: str,
    run_solver: bool = True,
) -> Dict[str, Any]:
    """Activate or seed an isolated disaster relief scenario without modifying other scenarios."""
    if scenario_key == "original":
        counts = _get_scenario_counts(db, "original")
        latest_run = (
            db.query(OptimizationRun)
            .filter(OptimizationRun.scenario_id == "original")
            .order_by(OptimizationRun.id.desc())
            .first()
        )
        return {
            "scenario_key": "original",
            "title": "Original Project Data",
            "disaster_type": "Baseline",
            "region": "Assam & Karnataka (Original Dataset)",
            "description": "Preserved original ReliefOpt project dataset.",
            "is_demo": False,
            "already_seeded": True,
            **counts,
            "optimization_run_id": latest_run.run_id if latest_run else None,
            "solver_status": latest_run.status if latest_run else None,
            "overall_fulfilment_pct": latest_run.overall_fulfilment_pct if latest_run else None,
            "critical_fulfilment_pct": latest_run.critical_fulfilment_pct if latest_run else None,
            "total_transport_cost": latest_run.total_transport_cost if latest_run else None,
        }

    if scenario_key not in SCENARIOS_DATA:
        raise ValueError(
            f"Unknown scenario '{scenario_key}'. Available: {', '.join(SCENARIOS_DATA.keys())}"
        )

    config = SCENARIOS_DATA[scenario_key]
    existing_counts = _get_scenario_counts(db, scenario_key)
    already_seeded = (
        existing_counts["warehouses_count"] > 0
        and existing_counts["villages_count"] > 0
    )

    # Always ensure supplies for this scenario are isolated
    supplies_map = _ensure_scenario_supplies_isolated(db, scenario_key, config["supplies"])

    if not already_seeded:
        # 2. Create Warehouses scoped to scenario_key
        wh_map: Dict[str, Warehouse] = {}
        for w_data in config["warehouses"]:
            existing_wh = (
                db.query(Warehouse)
                .filter(Warehouse.scenario_id == scenario_key, Warehouse.name == w_data["name"])
                .first()
            )
            if not existing_wh:
                existing_wh = Warehouse(scenario_id=scenario_key, **w_data, is_active=True)
                db.add(existing_wh)
                db.flush()
            wh_map[w_data["name"]] = existing_wh

        # 3. Create Villages scoped to scenario_key
        vil_map: Dict[str, AffectedVillage] = {}
        for v_data in config["villages"]:
            existing_v = (
                db.query(AffectedVillage)
                .filter(
                    AffectedVillage.scenario_id == scenario_key,
                    AffectedVillage.name == v_data["name"],
                    AffectedVillage.district == v_data["district"],
                )
                .first()
            )
            if not existing_v:
                existing_v = AffectedVillage(scenario_id=scenario_key, **v_data, is_active=True)
                db.add(existing_v)
                db.flush()
            vil_map[v_data["name"]] = existing_v

        # 4. Set Warehouse Inventory scoped to scenario_key
        for (wh_name, sup_name), qty in config["inventories"].items():
            wh = wh_map.get(wh_name)
            sup = supplies_map.get(sup_name)
            if not wh or not sup:
                continue
            inv = (
                db.query(WarehouseInventory)
                .filter(
                    WarehouseInventory.scenario_id == scenario_key,
                    WarehouseInventory.warehouse_id == wh.id,
                    WarehouseInventory.supply_id == sup.id,
                )
                .first()
            )
            if not inv:
                inv = WarehouseInventory(
                    scenario_id=scenario_key,
                    warehouse_id=wh.id,
                    supply_id=sup.id,
                    available_quantity=float(qty),
                )
                db.add(inv)
        db.flush()

        # 5. Set Village Demands scoped to scenario_key
        for vil_name, sup_name, qty, urgency in config["demands"]:
            vil = vil_map.get(vil_name)
            sup = supplies_map.get(sup_name)
            if not vil or not sup:
                continue
            demand = (
                db.query(VillageDemand)
                .filter(
                    VillageDemand.scenario_id == scenario_key,
                    VillageDemand.village_id == vil.id,
                    VillageDemand.supply_id == sup.id,
                )
                .first()
            )
            if not demand:
                demand_remark = (
                    "Estimated demonstration demand for optimization testing (not official government requirement)"
                    if config.get("is_real_world")
                    else f"Synthetic demo data for scenario: {config['title']}"
                )
                demand = VillageDemand(
                    scenario_id=scenario_key,
                    village_id=vil.id,
                    supply_id=sup.id,
                    required_quantity=float(qty),
                    urgency_level=urgency,
                    remarks=demand_remark,
                )
                db.add(demand)
        db.flush()

    # 6. Populate any missing Haversine Transportation Costs strictly within scenario_key
    seed_sample_demonstration_costs(db, scenario_id=scenario_key)
    db.commit()

    # 7. Execute Google OR-Tools optimization run only if requested and either freshly seeded or no runs exist yet
    latest_run = (
        db.query(OptimizationRun)
        .filter(OptimizationRun.scenario_id == scenario_key)
        .order_by(OptimizationRun.id.desc())
        .first()
    )
    solve_result = None
    if run_solver and (not already_seeded or latest_run is None):
        solve_result = solve_and_persist(
            db,
            scenario_name=f"{config['title']} (Baseline)",
            is_scenario=False,
            scenario_id=scenario_key,
        )

    final_counts = _get_scenario_counts(db, scenario_key)
    active_run = solve_result or latest_run

    return {
        "scenario_key": scenario_key,
        "title": config["title"],
        "disaster_type": config.get("disaster_type", "Disaster"),
        "region": config["region"],
        "description": config["description"],
        "is_demo": not bool(config.get("is_real_world", False)),
        "is_real_world": bool(config.get("is_real_world", False)),
        "already_seeded": already_seeded,
        **final_counts,
        "optimization_run_id": active_run.run_id if active_run else None,
        "solver_status": active_run.status if active_run else None,
        "overall_fulfilment_pct": active_run.overall_fulfilment_pct if active_run else None,
        "critical_fulfilment_pct": active_run.critical_fulfilment_pct if active_run else None,
        "total_transport_cost": active_run.total_transport_cost if active_run else None,
    }


def list_available_scenarios(db: Optional[Session] = None) -> List[Dict[str, Any]]:
    """Return catalog of all datasets: Original Project Data plus the 5 independent disaster scenarios."""
    catalog: List[Dict[str, Any]] = []

    orig_counts = (
        _get_scenario_counts(db, "original")
        if db is not None
        else {
            "warehouses_count": 0,
            "villages_count": 0,
            "supplies_count": 0,
            "inventory_count": 0,
            "demands_count": 0,
            "transport_costs_count": 0,
            "expected_routes_count": 0,
            "runs_count": 0,
        }
    )
    catalog.append(
        {
            "key": "original",
            "title": "Original Project Data",
            "disaster_type": "Baseline Project",
            "region": "Assam & Karnataka (Default Dataset)",
            "description": "Original ReliefOpt project dataset with preserved warehouses, villages, inventory, demands, and transportation cost matrix.",
            "is_demo": False,
            "is_seeded": True,
            **orig_counts,
        }
    )

    for key, data in SCENARIOS_DATA.items():
        if db is not None:
            counts = _get_scenario_counts(db, key)
            is_seeded = counts["warehouses_count"] > 0 and counts["villages_count"] > 0
        else:
            wh_c = len(data["warehouses"])
            vil_c = len(data["villages"])
            counts = {
                "warehouses_count": wh_c,
                "villages_count": vil_c,
                "supplies_count": len(data["supplies"]),
                "inventory_count": len(data["inventories"]),
                "demands_count": len(data["demands"]),
                "transport_costs_count": wh_c * vil_c,
                "expected_routes_count": wh_c * vil_c,
                "runs_count": 0,
            }
            is_seeded = False

        catalog.append(
            {
                "key": key,
                "title": data["title"],
                "disaster_type": data.get("disaster_type", "Disaster"),
                "region": data["region"],
                "description": data["description"],
                "is_demo": not bool(data.get("is_real_world", False)),
                "is_real_world": bool(data.get("is_real_world", False)),
                "is_seeded": is_seeded,
                **counts,
            }
        )

    return catalog
