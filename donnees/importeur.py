"""Import d'un export de métadonnées de base (metadata.json, standard 1.0) dans la base du catalogue."""

from django.db import transaction

from collecteurs.base import lire, objets

from .models import LectureBase, ObjetBase


@transaction.atomic
def importer_base(fichier, base_logique=None, schemas_ignores=(), schemas_techniques=()):
    d = lire(fichier)
    base_logique = base_logique or d["database_name"]
    # Réimporter le même export le remplace (même base logique, même date d'extraction).
    LectureBase.objects.filter(base_logique=base_logique, extrait_le=d.get("extraction_date_utc") or "").delete()
    lec = LectureBase.objects.create(
        fichier=str(fichier), base_logique=base_logique, base_physique=d["database_name"],
        moteur=d["database_engine"], version_moteur=d.get("database_version") or "",
        edition=d.get("database_edition") or "", collation=d.get("database_collation") or "",
        extrait_le=d.get("extraction_date_utc") or "", version_standard=d.get("metadata_version") or "",
        version_extracteur=d.get("extractor_version") or "", schemas_ignores=[s.upper() for s in schemas_ignores],
        schemas_techniques=[s.upper() for s in schemas_techniques], droit_code=d.get("has_database_view_definition"),
        schemas=d.get("requested_schemas") or [{"schema_name": s.get("schema_name"), "is_visible": True}
                                               for s in d["schemas"]])
    ObjetBase.objects.bulk_create((ObjetBase(lecture=lec, **o) for o in objets(d, base_logique)), batch_size=500)
    return lec, d
