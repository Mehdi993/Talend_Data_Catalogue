# 04. Standard de métadonnées de base de données, version 1.0

Validé avec Mehdi le 01/12/2026. Le standard est **le format produit par l'extracteur SQL Server de Mehdi** (`extracteurs/sqlserver.sql`), pris tel quel. Les extracteurs des autres moteurs (Oracle, PostgreSQL, MySQL) produiront **le même fichier** ; ils seront écrits au fil des clients qui en ont besoin.

## 1. Principes

- **Lecture seule** des catalogues système. Aucune donnée métier lue, aucun `COUNT(*)`, aucun objet créé (pas d'index, pas de table de travail).
- **Un seul fichier JSON** (`metadata.json`) par base et par extraction, produit chez le client par son DBA ou par le consultant.
- **Schémas à extraire paramétrables** dans l'extracteur (section 02 de la requête). Les règles propres à un projet (schémas exclus de l'analyse, jobs ignorés) ne vont **pas** dans l'extracteur : elles relèvent de la configuration du projet.
- Code source des objets conservé en entier ; s'il est illisible, `source_code_status` dit pourquoi.
- Aucun mot de passe, aucun nom de serveur dans l'export.
- Le fichier contient des données du client : il reste **hors du dépôt Git** (par exemple `D:\IA\TDC\`).

## 2. Structure

```
metadata_version        "1.0"   (le produit accepte les versions 1.x)
extractor_version       version de l'extracteur
database_engine         SQL_SERVER | ORACLE | POSTGRESQL | MYSQL
database_version, database_edition, database_product_level
database_name           nom physique (change d'un environnement à l'autre)
extraction_date_utc
compatibility_level, database_collation   (la collation dit si les noms sont sensibles à la casse : _CS_ / _CI_)
has_database_view_definition              droit de lire le code des objets
include_row_counts, include_partitions, include_dependencies, include_source_code
requested_schemas[]     {schema_name, is_visible}
schemas[]               {schema_name, schema_owner, description,
                         objects[]}
```

Chaque objet (`objects[]`) porte un `object_type` commun : `TABLE`, `VIEW`, `PROCEDURE`, `FUNCTION`, `TRIGGER`, `SYNONYM`, `SEQUENCE`, plus le type natif du moteur.

| Champ de l'objet | Contenu |
|---|---|
| `object_name`, `qualified_name`, `object_type`, `native_object_type`, `create_date`, `modify_date`, `description` | identification |
| `estimated_row_count` | volumétrie lue dans le catalogue système (tables) |
| `sql_definition`, `source_code_status` | code ; `AVAILABLE`, `UNAVAILABLE` (droit manquant), `NOT_APPLICABLE`, `CLR_OBJECT`, `NOT_REQUESTED` |
| `columns[]` | position, nom, type natif et de base, **type logique commun** (`INTEGER`, `BIG_INTEGER`, `DECIMAL`, `FLOAT`, `BOOLEAN`, `STRING`, `LARGE_TEXT`, `DATE`, `TIME`, `DATETIME`, `DATETIME_OFFSET`, `BINARY`, `UUID`, `ROW_VERSION`, `XML`, `SPATIAL`, `OTHER`), longueur, précision, échelle, nullable, identité, calculée, valeur par défaut, clé primaire, clé étrangère, description |
| `parameters[]` | paramètres des procédures et fonctions |
| `indexes[]` | type, unique, clé primaire, filtre, colonnes indexées, partitions et compression |
| `key_constraints[]`, `foreign_keys[]`, `check_constraints[]`, `default_constraints[]` | contraintes |
| `dependencies[]` | objets utilisés par cet objet (lineage des vues et procédures) |
| `referenced_by[]` | objets qui utilisent cet objet |
| propriétés propres au type | tables temporelles, triggers (table, événements), synonymes (cible), séquences |

## 3. Ce que le produit en fait

- `python manage.py importer_base <metadata.json> --base-logique <NOM>` (`collecteurs/base.py`, application `donnees`). Chaque import est une photo datée ; réimporter le même export le remplace.
- **Clé stable** : `table:<base logique>.<schéma>.<nom>` pour les tables et les vues (les jobs les lisent et les écrivent de la même façon), `procedure:`, `fonction:`, `trigger:`, `synonyme:`, `sequence:` pour les autres. La **base logique** est un nom fixe choisi par projet, le même en REC et en PROD (le nom physique change). Si la collation n'est pas sensible à la casse, la clé est en majuscules.
- Les colonnes, index, contraintes et dépendances sont gardés tels que dans l'export (champ `details`).
- Les schémas exclus de l'analyse pour un projet sont donnés à l'import (`--ignorer-schemas`), jamais dans l'extracteur.

## 4. Limites connues

- SQL Server : `sys.sql_expression_dependencies` ne voit pas le SQL dynamique (`EXEC(@sql)`). Le lineage tiré des dépendances est donc partiel, et doit être affiché comme tel.
- `object_id` n'est pas stable d'un environnement à l'autre : il n'est jamais utilisé comme clé.
- PostgreSQL et MySQL donnent une volumétrie approximative (`reltuples` peut valoir -1 si la table n'a jamais été analysée) : à signaler dans leurs extracteurs.
