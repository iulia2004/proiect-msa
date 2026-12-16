from urllib.parse import urlparse

from django.conf import settings
from django.contrib.sites.models import Site
from django.core.management.base import BaseCommand

from core.models import Toxicity, VaccineRule

VACCINES = [
    # species, vaccine, interval_days, boosters (None = repeats forever)
    ("caine", "Rabies", 365, None),
    ("caine", "Combination vaccine (DHPPi)", 365, None),
    ("caine", "Leptospirosis", 365, None),
    ("caine", "Kennel cough (Bordetella)", 365, None),
    ("pisica", "Rabies", 365, None),
    ("pisica", "Feline combination (FVRCP)", 365, None),
    ("pisica", "Feline leukemia (FeLV)", 365, None),
    ("iepure", "Myxomatosis + rabbit haemorrhagic disease (RHD)", 365, None),
]

# plant_name (latin/genus), common_name, species, level, note
D, P = "caine", "pisica"
TOXIC = [
    ("Epipremnum", "pothos", D, "mediu", "Mouth irritation, drooling, vomiting."),
    ("Epipremnum", "pothos", P, "mediu", "Mouth irritation, drooling, vomiting."),
    ("Monstera", "monstera", D, "mediu", "Oxalate crystals: mouth and throat irritation."),
    ("Monstera", "monstera", P, "mediu", "Oxalate crystals: mouth and throat irritation."),
    ("Philodendron", "philodendron", D, "mediu", "Oxalate crystals: irritation, drooling."),
    ("Philodendron", "philodendron", P, "mediu", "Oxalate crystals: irritation, drooling."),
    ("Dieffenbachia", "dieffenbachia", D, "ridicat", "Swelling of the mouth and throat, difficulty swallowing."),
    ("Dieffenbachia", "dieffenbachia", P, "ridicat", "Swelling of the mouth and throat, difficulty swallowing."),
    ("Lilium", "lily", P, "letal", "VERY dangerous: can cause acute kidney failure in cats."),
    ("Lilium", "lily", D, "usor", "Mild digestive upset."),
    ("Hemerocallis", "daylily", P, "letal", "Can cause kidney failure in cats."),
    ("Aloe", "aloe", D, "mediu", "Vomiting, diarrhoea, lethargy."),
    ("Aloe", "aloe", P, "mediu", "Vomiting, diarrhoea, lethargy."),
    ("Nerium oleander", "oleander", D, "letal", "Affects the heart; extremely toxic."),
    ("Nerium oleander", "oleander", P, "letal", "Affects the heart; extremely toxic."),
    ("Cycas revoluta", "sago palm", D, "letal", "Toxic to the liver; very dangerous."),
    ("Cycas revoluta", "sago palm", P, "letal", "Toxic to the liver; very dangerous."),
    ("Dracaena trifasciata", "snake plant", D, "usor", "Nausea, vomiting."),
    ("Dracaena trifasciata", "snake plant", P, "usor", "Nausea, vomiting."),
    ("Sansevieria", "snake plant", D, "usor", "Nausea, vomiting."),
    ("Sansevieria", "snake plant", P, "usor", "Nausea, vomiting."),
    ("Ficus benjamina", "weeping fig", D, "usor", "Skin and mouth irritation."),
    ("Ficus benjamina", "weeping fig", P, "usor", "Skin and mouth irritation."),
    ("Hedera", "english ivy", D, "mediu", "Vomiting, drooling, diarrhoea."),
    ("Hedera", "english ivy", P, "mediu", "Vomiting, drooling, diarrhoea."),
    ("Spathiphyllum", "peace lily", D, "mediu", "Oxalate crystals: mouth irritation."),
    ("Spathiphyllum", "peace lily", P, "mediu", "Oxalate crystals: mouth irritation."),
    ("Zamioculcas", "zz plant", D, "mediu", "Mouth irritation, vomiting."),
    ("Zamioculcas", "zz plant", P, "mediu", "Mouth irritation, vomiting."),
    ("Tulipa", "tulip", D, "mediu", "The bulbs are the most toxic part."),
    ("Tulipa", "tulip", P, "mediu", "The bulbs are the most toxic part."),
    ("Narcissus", "daffodil", D, "ridicat", "Vomiting, heart problems; the bulbs are the most toxic part."),
    ("Narcissus", "daffodil", P, "ridicat", "Vomiting, heart problems; the bulbs are the most toxic part."),
    ("Rhododendron", "azalea", D, "ridicat", "Drooling, vomiting, weakness, heart problems."),
    ("Rhododendron", "azalea", P, "ridicat", "Drooling, vomiting, weakness, heart problems."),
]


class Command(BaseCommand):
    help = "Load starter vaccine rules and plant toxicity list (safe to run many times)"

    def handle(self, *args, **opts):
        for sp, name, days, boost in VACCINES:
            VaccineRule.objects.get_or_create(
                species=sp, vaccine=name, defaults={"interval_days": days, "boosters": boost})
        for plant, common, sp, level, note in TOXIC:
            Toxicity.objects.get_or_create(
                plant_name=plant, pet_species=sp,
                defaults={"common_name": common, "level": level, "note": note})
        # Emails (e.g. password reset) use the Site name; keep it in sync with SITE_URL instead of "example.com".
        Site.objects.update_or_create(
            pk=settings.SITE_ID,
            defaults={"domain": urlparse(settings.SITE_URL).netloc or "localhost", "name": "Flauna"},
        )
        self.stdout.write("Seed data OK")
