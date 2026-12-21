from app import rules
from app.lab_equipment import all_equipment, seed_lab_equipment
from app.models import Resource


def test_seed_lab_equipment_adds_35_once(app):
    with app.app_context():
        assert "Added 35 laboratory items" in seed_lab_equipment()
        assert "Added 0 laboratory items" in seed_lab_equipment()
        items = Resource.query.filter_by(area="laboratory", resource_type="equipment").all()
        assert len(items) == 35 and len({i.name for i in items}) == 35
        assert all(i.is_equipment and i.requires_approval for i in items)
        # Every loan fits the system's longest allowed equipment loan
        assert all(1 <= i.max_hours <= rules.MAX_LOAN_DAYS * 24 for i in items)


def test_names_fit_and_do_not_clash_with_the_samples():
    from app.seed import RESOURCES
    samples = {r[0] for r in RESOURCES}
    for name, *_ in all_equipment():
        assert len(name) <= 120 and name not in samples
