"""Translate the starter data (vaccine names, toxicity list, default task titles) from Romanian to English.
Only rows that still hold the original Romanian text are changed, so admin edits are kept."""
from django.db import migrations

VACCINES = {
    'Rabie': 'Rabies',
    'Polivalent (DHPPi)': 'Combination vaccine (DHPPi)',
    'Leptospiroză': 'Leptospirosis',
    'Tuse de canisă (Bordetella)': 'Kennel cough (Bordetella)',
    'Trivalent (FVRCP)': 'Feline combination (FVRCP)',
    'Leucemie felină (FeLV)': 'Feline leukemia (FeLV)',
    'Mixomatoză + boala hemoragică (VHD)': 'Myxomatosis + rabbit haemorrhagic disease (RHD)',
}

TOXICITY_COMMON_NAMES = {
    'pothos': 'pothos',
    'monstera': 'monstera',
    'philodendron': 'philodendron',
    'dieffenbachia': 'dieffenbachia',
    'crin': 'lily',
    'crin de zi': 'daylily',
    'aloe': 'aloe',
    'leandru': 'oleander',
    'palmier sago': 'sago palm',
    'limba soacrei': 'snake plant',
    'ficus': 'weeping fig',
    'iederă': 'english ivy',
    'crinul păcii': 'peace lily',
    'zamioculcas': 'zz plant',
    'lalea': 'tulip',
    'narcisă': 'daffodil',
    'azalee': 'azalea',
}

TOXICITY_NOTES = {
    'Iritații ale gurii, salivație, vărsături.': 'Mouth irritation, drooling, vomiting.',
    'Cristale de oxalat: iritații ale gurii și gâtului.': 'Oxalate crystals: mouth and throat irritation.',
    'Cristale de oxalat: iritații, salivație.': 'Oxalate crystals: irritation, drooling.',
    'Umflarea gurii și a gâtului, dificultăți la înghițit.': 'Swelling of the mouth and throat, difficulty swallowing.',
    'FOARTE periculos: poate cauza insuficiență renală acută la pisici.': 'VERY dangerous: can cause acute kidney failure in cats.',
    'Probleme digestive ușoare.': 'Mild digestive upset.',
    'Poate cauza insuficiență renală la pisici.': 'Can cause kidney failure in cats.',
    'Vărsături, diaree, letargie.': 'Vomiting, diarrhoea, lethargy.',
    'Afectează inima; extrem de toxic.': 'Affects the heart; extremely toxic.',
    'Toxic pentru ficat; foarte periculos.': 'Toxic to the liver; very dangerous.',
    'Greață, vărsături.': 'Nausea, vomiting.',
    'Iritații ale pielii și ale gurii.': 'Skin and mouth irritation.',
    'Vărsături, salivație, diaree.': 'Vomiting, drooling, diarrhoea.',
    'Cristale de oxalat: iritații ale gurii.': 'Oxalate crystals: mouth irritation.',
    'Iritații ale gurii, vărsături.': 'Mouth irritation, vomiting.',
    'Bulbii sunt cei mai toxici.': 'The bulbs are the most toxic part.',
    'Vărsături, probleme cardiace; bulbii sunt cei mai toxici.': 'Vomiting, heart problems; the bulbs are the most toxic part.',
    'Salivație, vărsături, slăbiciune, probleme cardiace.': 'Drooling, vomiting, weakness, heart problems.',
}

TASK_TITLES = {
    'Udat': 'Watering',
    'Fertilizat': 'Fertilizing',
    'Schimbat pământul': 'Repotting',
    'Vaccin': 'Vaccine',
    'Deparazitare': 'Deworming',
    'Hrănire': 'Feeding',
}


def _rename(model, field, mapping, reverse=False):
    for old, new in mapping.items():
        if reverse:
            old, new = new, old
        model.objects.filter(**{field: old}).update(**{field: new})


def _apply(apps, reverse):
    VaccineRule = apps.get_model("core", "VaccineRule")
    Toxicity = apps.get_model("core", "Toxicity")
    CareTask = apps.get_model("core", "CareTask")
    if not reverse:
        # A vaccine may already exist under its English name (seed_data ran first): drop the Romanian duplicate.
        for ro, en in VACCINES.items():
            for rule in VaccineRule.objects.filter(vaccine=ro):
                if VaccineRule.objects.filter(species=rule.species, vaccine=en).exists():
                    rule.delete()
    _rename(VaccineRule, "vaccine", VACCINES, reverse)
    _rename(Toxicity, "common_name", TOXICITY_COMMON_NAMES, reverse)
    _rename(Toxicity, "note", TOXICITY_NOTES, reverse)
    _rename(CareTask, "title", TASK_TITLES, reverse)
    _rename(CareTask, "title", VACCINES, reverse)  # vaccine reminders are titled after the vaccine


def forwards(apps, schema_editor):
    _apply(apps, reverse=False)


def backwards(apps, schema_editor):
    _apply(apps, reverse=True)


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0007_english_labels"),
    ]

    operations = [
        migrations.RunPython(forwards, backwards),
    ]
