"""The laboratory's equipment: 35 items, added by `flask seed-lab-equipment`.

Each item is a laboratory resource of type "equipment". A student requests it, the lab
technician approves the request, the student collects it at the lab desk (QR scan) and
returns it there. max_hours is the longest loan; after `uses` loans or `days` days the item
is flagged for a service or calibration check.
"""

# location: [(name, max_hours, uses before service, days between services, description)]
LAB_EQUIPMENT = {
    "Electronics lab": [
        ("Digital Multimeter (Fluke 117)", 72, 60, 180, "Voltage, current, resistance and continuity."),
        ("Bench Power Supply (0-30 V, 5 A)", 24, 50, 180, "Adjustable DC supply for circuit work."),
        ("Function Generator (20 MHz)", 24, 40, 180, "Sine, square and triangle signals."),
        ("Soldering Station (Hakko FX-888D)", 8, 40, 90, "Use in the lab only; return the tip clean."),
        ("Hot Air Rework Station", 8, 30, 90, "For surface-mount components."),
        ("Logic Analyzer (8 channel)", 72, 40, 180, "Captures I2C, SPI and UART signals."),
        ("LCR Meter", 24, 40, 180, "Measures inductance, capacitance and resistance."),
        ("Breadboard and Jumper Wire Kit", 168, 10, 60, "830-point breadboard with jumper wires."),
        ("Raspberry Pi 4 Kit (4 GB)", 168, 15, 60, "Board, power supply, case and 32 GB card."),
        ("ESP32 IoT Development Kit", 168, 10, 60, "Wi-Fi and Bluetooth board with sensors."),
        ("Sensor Kit (37 sensors)", 168, 10, 60, "Temperature, light, motion and more."),
        ("Robotics Car Kit", 168, 10, 60, "Motors, chassis and motor driver."),
    ],
    "Computer and networking lab": [
        ("Cisco Router (ISR 1100)", 72, 40, 180, "For routing and network configuration practicals."),
        ("Cisco Switch (Catalyst 24-port)", 72, 40, 180, "Managed switch for VLAN practicals."),
        ("Network Cable Tester", 72, 50, 180, "Checks RJ45 and RJ11 cables."),
        ("Crimping Tool Kit (RJ45)", 24, 50, 120, "Crimper, stripper and connectors."),
        ("Wireless Access Point", 72, 40, 180, "For Wi-Fi setup practicals."),
        ("Laptop (Core i5, 16 GB)", 72, 30, 90, "Windows and Linux dual boot."),
        ("Graphics Tablet (Wacom)", 72, 30, 120, "For design and drawing work."),
        ("External Hard Drive (2 TB)", 72, 30, 120, "Wiped after every loan."),
        ("Webcam and Headset Set", 72, 30, 120, "For recording and online presentations."),
        ("VR Headset (Meta Quest)", 24, 20, 90, "Charge before returning."),
    ],
    "Science lab": [
        ("Compound Light Microscope", 24, 40, 180, "40x to 1000x magnification."),
        ("Stereo Microscope", 24, 40, 180, "For dissection and inspection work."),
        ("Digital Weighing Balance (0.01 g)", 24, 50, 90, "Calibrate before use."),
        ("pH Meter", 24, 40, 60, "Rinse the probe after use."),
        ("Spectrophotometer (UV-Vis)", 8, 30, 90, "Use in the lab only."),
        ("Hot Plate Magnetic Stirrer", 8, 40, 90, "Use in the lab only."),
        ("Laboratory Centrifuge", 8, 40, 90, "Use in the lab only."),
        ("Water Quality Test Kit", 72, 20, 90, "pH, turbidity and dissolved oxygen."),
        ("GPS Receiver (handheld)", 168, 30, 180, "For field mapping and GIS work."),
    ],
    "Maker space": [
        ("Laser Cutter (40 W)", 4, 30, 60, "Use in the lab only; staff present."),
        ("Cordless Drill Set", 24, 40, 120, "Drill, bits and charger."),
        ("Digital Vernier Caliper", 72, 50, 180, "0-150 mm."),
        ("Portable Projector (mini)", 72, 30, 120, "HDMI input; with remote and cable."),
    ],
}

assert sum(len(v) for v in LAB_EQUIPMENT.values()) == 35, "the lab should hold exactly 35 items"


def all_equipment():
    """Yield (name, max_hours, uses, days, description, location) for every item."""
    for location, items in LAB_EQUIPMENT.items():
        for name, hours, uses, days, description in items:
            yield name, hours, uses, days, description, location


def seed_lab_equipment():
    """Add any of the 35 items not already in the catalogue. Safe to run more than once."""
    from .extensions import db
    from .models import Resource

    existing = {name for (name,) in db.session.query(Resource.name)}
    added = 0
    for name, hours, uses, days, description, location in all_equipment():
        if name in existing:
            continue
        db.session.add(Resource(
            name=name[:120], area="laboratory", resource_type="equipment",
            location=f"Laboratory, {location}", description=description,
            is_equipment=True,          # collected and returned by QR scan
            requires_approval=True,     # the lab technician approves each request
            max_hours=hours,
            max_uses_before_service=uses,
            service_interval_days=days,
        ))
        added += 1
    db.session.commit()
    total = Resource.query.filter_by(area="laboratory", resource_type="equipment").count()
    return f"Added {added} laboratory items ({total} equipment items in the laboratory now)."
