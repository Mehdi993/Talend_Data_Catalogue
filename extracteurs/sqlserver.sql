
/***************************************************************
    PROJET     : Universal Database Metadata Extractor
    MOTEUR     : Microsoft SQL Server
    VERSION    : 2.0
    FORMAT     : JSON
    OBJECTIF   : Documentation technique et fonctionnelle (standard de métadonnées 1.0)

    COMPATIBILITE : SQL Server 2016 et supérieur

    SECURITE :
      - Lecture seule des catalogues système
      - Aucune lecture des données métier
      - Aucune modification des objets de la base

    RESULTAT :
      Un document JSON unique contenant les métadonnées
      des schémas sélectionnés.
***************************************************************/

SET NOCOUNT ON;

---------------------------------------------------------------
-- 01. PARAMETRES D'EXTRACTION
---------------------------------------------------------------

DECLARE @MetadataVersion VARCHAR(10) = '1.0';
DECLARE @ExtractorVersion VARCHAR(10) = '2.0';

DECLARE @IncludeRowCounts BIT = 1;
DECLARE @IncludePartitions BIT = 1;
DECLARE @IncludeDependencies BIT = 1;
DECLARE @IncludeSourceCode BIT = 1;

DECLARE @Metadata NVARCHAR(MAX);

---------------------------------------------------------------
-- 02. SCHEMAS A DOCUMENTER (a adapter a chaque projet)
---------------------------------------------------------------

DECLARE @Schemas TABLE
(
    schema_name SYSNAME PRIMARY KEY
);

INSERT INTO @Schemas (schema_name)
VALUES
    (N'ODS'),
    (N'DWH'),
    (N'DTM'),
    (N'AUDIT');

---------------------------------------------------------------
-- 03. CONTROLE DU PERIMETRE
---------------------------------------------------------------

IF NOT EXISTS
(
    SELECT 1
    FROM sys.schemas AS s
    INNER JOIN @Schemas AS f
        ON f.schema_name = s.name
)
BEGIN
    THROW 50001,
        'Aucun des schemas demandes ne correspond a un schema visible.',
        1;
END;

---------------------------------------------------------------
-- 04. INVENTAIRE DES OBJETS
---------------------------------------------------------------

;WITH CTE_Objects AS
(
    SELECT
        o.object_id,
        o.schema_id,
        o.parent_object_id,
        o.name AS object_name,
        o.type AS object_type_code,
        o.type_desc AS native_object_type,
        o.create_date,
        o.modify_date,
        s.name AS schema_name,

        CASE
            WHEN o.type = 'U'
                THEN 'TABLE'
            WHEN o.type = 'V'
                THEN 'VIEW'
            WHEN o.type IN ('P', 'PC')
                THEN 'PROCEDURE'
            WHEN o.type IN ('FN', 'IF', 'TF', 'FS', 'FT', 'AF')
                THEN 'FUNCTION'
            WHEN o.type IN ('TR', 'TA')
                THEN 'TRIGGER'
            WHEN o.type = 'SN'
                THEN 'SYNONYM'
            WHEN o.type = 'SO'
                THEN 'SEQUENCE'
        END AS object_type

    FROM sys.objects AS o

    INNER JOIN sys.schemas AS s
        ON s.schema_id = o.schema_id

    INNER JOIN @Schemas AS f
        ON f.schema_name = s.name

    WHERE o.is_ms_shipped = 0

      AND o.type IN
      (
          'U',   -- Tables
          'V',   -- Vues
          'P',   -- Procedures SQL
          'PC',  -- Procedures CLR
          'FN',  -- Fonctions scalaires
          'IF',  -- Fonctions table inline
          'TF',  -- Fonctions table multistatement
          'FS',  -- Fonctions scalaires CLR
          'FT',  -- Fonctions table CLR
          'AF',  -- Agregats CLR
          'TR',  -- Triggers SQL
          'TA',  -- Triggers CLR
          'SN',  -- Synonymes
          'SO'   -- Sequences
      )
),

---------------------------------------------------------------
-- 05. VOLUMETRIE ESTIMEE
---------------------------------------------------------------

CTE_RowCounts AS
(
    SELECT
        p.object_id,
        SUM(p.rows) AS estimated_row_count

    FROM sys.partitions AS p

    INNER JOIN CTE_Objects AS o
        ON o.object_id = p.object_id

    WHERE p.index_id IN (0, 1)
      AND o.object_type_code = 'U'
      AND @IncludeRowCounts = 1

    GROUP BY
        p.object_id
)

---------------------------------------------------------------
-- 06. GENERATION DU DOCUMENT JSON
---------------------------------------------------------------

SELECT @Metadata =
(
    SELECT

        -------------------------------------------------------
        -- 06.01. IDENTIFICATION DE L'EXPORT
        -------------------------------------------------------

        @MetadataVersion AS metadata_version,
        @ExtractorVersion AS extractor_version,

        'SQL_SERVER' AS database_engine,

        CONVERT(NVARCHAR(128),
            SERVERPROPERTY('ProductVersion'))
            AS database_version,

        CONVERT(NVARCHAR(128),
            SERVERPROPERTY('Edition'))
            AS database_edition,

        CONVERT(NVARCHAR(128),
            SERVERPROPERTY('ProductLevel'))
            AS database_product_level,

        DB_NAME() AS database_name,

        TODATETIMEOFFSET(SYSUTCDATETIME(), '+00:00')
            AS extraction_date_utc,

        d.compatibility_level,
        d.collation_name AS database_collation,

        CONVERT(BIT,
            HAS_PERMS_BY_NAME(
                DB_NAME(),
                'DATABASE',
                'VIEW DEFINITION'
            )
        ) AS has_database_view_definition,

        @IncludeRowCounts
            AS include_row_counts,

        @IncludePartitions
            AS include_partitions,

        @IncludeDependencies
            AS include_dependencies,

        @IncludeSourceCode
            AS include_source_code,

        -------------------------------------------------------
        -- 06.02. SCHEMAS DEMANDES
        -------------------------------------------------------

        JSON_QUERY
        (
            (
                SELECT
                    f.schema_name,

                    CONVERT(BIT,
                        CASE
                            WHEN s.schema_id IS NULL THEN 0
                            ELSE 1
                        END
                    ) AS is_visible

                FROM @Schemas AS f

                LEFT JOIN sys.schemas AS s
                    ON s.name = f.schema_name

                ORDER BY f.schema_name

                FOR JSON PATH, INCLUDE_NULL_VALUES
            )
        ) AS requested_schemas,

        -------------------------------------------------------
        -- 06.03. INVENTAIRE DES SCHEMAS
        -------------------------------------------------------

        JSON_QUERY
        (
            (
                SELECT
                    s.name AS schema_name,

                    USER_NAME(s.principal_id)
                        AS schema_owner,

                    CONVERT(NVARCHAR(MAX), sep.value)
                        AS description,

                    ------------------------------------------------
                    -- 06.04. OBJETS DU SCHEMA
                    ------------------------------------------------

                    JSON_QUERY
                    (
                        (
                            SELECT
                                o.object_id,
                                o.schema_name,
                                o.object_name,

                                QUOTENAME(o.schema_name)
                                + N'.'
                                + QUOTENAME(o.object_name)
                                    AS qualified_name,

                                o.object_type,
                                o.native_object_type,
                                o.object_type_code,
                                o.create_date,
                                o.modify_date,

                                CONVERT(NVARCHAR(MAX), ep.value)
                                    AS description,

                                rc.estimated_row_count,

                                --------------------------------
                                -- PROPRIETES DES TABLES
                                --------------------------------

                                t.is_memory_optimized,
                                t.durability_desc,
                                t.temporal_type_desc,

                                OBJECT_SCHEMA_NAME(
                                    t.history_table_id
                                ) AS history_table_schema,

                                OBJECT_NAME(
                                    t.history_table_id
                                ) AS history_table_name,

                                v.with_check_option,

                                --------------------------------
                                -- CODE SQL DES OBJETS
                                --------------------------------

                                CASE
                                    WHEN @IncludeSourceCode = 1
                                    THEN sm.definition
                                END AS sql_definition,

                                CASE
                                    WHEN @IncludeSourceCode = 0
                                        THEN 'NOT_REQUESTED'

                                    WHEN o.object_type_code IN
                                        ('PC','FS','FT','AF','TA')
                                        THEN 'CLR_OBJECT'

                                    WHEN o.object_type_code NOT IN
                                        ('V','P','FN','IF','TF','TR')
                                        THEN 'NOT_APPLICABLE'

                                    WHEN sm.definition IS NULL
                                        THEN 'UNAVAILABLE'

                                    ELSE 'AVAILABLE'
                                END AS source_code_status,

                                sm.uses_ansi_nulls,
                                sm.uses_quoted_identifier,
                                sm.is_schema_bound,
                                sm.is_recompiled,
                                sm.null_on_null_input,

                                --------------------------------
                                -- SYNONYMES
                                --------------------------------

                                sy.base_object_name
                                    AS synonym_target,

                                --------------------------------
                                -- TRIGGERS
                                --------------------------------

                                OBJECT_SCHEMA_NAME(
                                    tr.parent_id
                                ) AS trigger_parent_schema,

                                OBJECT_NAME(
                                    tr.parent_id
                                ) AS trigger_parent_object,

                                tr.is_disabled
                                    AS trigger_is_disabled,

                                tr.is_instead_of_trigger,

                                JSON_QUERY
                                (
                                    (
                                        SELECT
                                            te.type_desc
                                                AS event_type

                                        FROM sys.trigger_events AS te

                                        WHERE te.object_id =
                                            o.object_id

                                        ORDER BY te.type_desc

                                        FOR JSON PATH
                                    )
                                ) AS trigger_events,

                                --------------------------------
                                -- SEQUENCES
                                --------------------------------

                                sqt.name AS sequence_data_type,

                                CONVERT(NVARCHAR(128),
                                    sq.start_value)
                                    AS sequence_start_value,

                                CONVERT(NVARCHAR(128),
                                    sq.increment)
                                    AS sequence_increment,

                                CONVERT(NVARCHAR(128),
                                    sq.minimum_value)
                                    AS sequence_min_value,

                                CONVERT(NVARCHAR(128),
                                    sq.maximum_value)
                                    AS sequence_max_value,

                                CONVERT(NVARCHAR(128),
                                    sq.current_value)
                                    AS sequence_current_value,

                                sq.is_cycling
                                    AS sequence_is_cycling,

                                sq.is_cached
                                    AS sequence_is_cached,

                                sq.cache_size
                                    AS sequence_cache_size,

                                sq.is_exhausted
                                    AS sequence_is_exhausted,

                                --------------------------------
                                -- 06.05. COLONNES
                                --------------------------------

                                JSON_QUERY
                                (
                                    (
                                        SELECT
                                            c.column_id
                                                AS ordinal_position,

                                            c.name AS column_name,

                                            ut.name
                                                AS native_data_type,

                                            bt.name AS base_data_type,

                                            SCHEMA_NAME(ut.schema_id)
                                                AS data_type_schema,

                                            ut.is_user_defined,

                                            CASE
                                                WHEN bt.name IN
                                                    ('tinyint',
                                                     'smallint',
                                                     'int')
                                                    THEN 'INTEGER'

                                                WHEN bt.name = 'bigint'
                                                    THEN 'BIG_INTEGER'

                                                WHEN bt.name IN
                                                    ('decimal',
                                                     'numeric',
                                                     'money',
                                                     'smallmoney')
                                                    THEN 'DECIMAL'

                                                WHEN bt.name IN
                                                    ('float', 'real')
                                                    THEN 'FLOAT'

                                                WHEN bt.name = 'bit'
                                                    THEN 'BOOLEAN'

                                                WHEN bt.name IN
                                                    ('varchar',
                                                     'nvarchar')
                                                    AND c.max_length = -1
                                                    THEN 'LARGE_TEXT'

                                                WHEN bt.name IN
                                                    ('text', 'ntext')
                                                    THEN 'LARGE_TEXT'

                                                WHEN bt.name IN
                                                    ('char', 'nchar',
                                                     'varchar',
                                                     'nvarchar')
                                                    THEN 'STRING'

                                                WHEN bt.name = 'date'
                                                    THEN 'DATE'

                                                WHEN bt.name = 'time'
                                                    THEN 'TIME'

                                                WHEN bt.name IN
                                                    ('datetime',
                                                     'datetime2',
                                                     'smalldatetime')
                                                    THEN 'DATETIME'

                                                WHEN bt.name =
                                                    'datetimeoffset'
                                                    THEN
                                                    'DATETIME_OFFSET'

                                                WHEN bt.name IN
                                                    ('binary',
                                                     'varbinary',
                                                     'image')
                                                    THEN 'BINARY'

                                                WHEN bt.name =
                                                    'uniqueidentifier'
                                                    THEN 'UUID'

                                                WHEN bt.name IN
                                                    ('timestamp',
                                                     'rowversion')
                                                    THEN 'ROW_VERSION'

                                                WHEN bt.name = 'xml'
                                                    THEN 'XML'

                                                WHEN ut.name IN
                                                    ('geometry',
                                                     'geography')
                                                    THEN 'SPATIAL'

                                                ELSE 'OTHER'
                                            END AS logical_data_type,

                                            c.max_length
                                                AS max_length_bytes,

                                            CASE
                                                WHEN bt.name IN
                                                    ('nvarchar','nchar')
                                                    AND c.max_length > 0
                                                    THEN c.max_length / 2

                                                WHEN bt.name IN
                                                    ('varchar','char')
                                                    AND c.max_length > 0
                                                    THEN c.max_length
                                            END AS declared_string_length,

                                            CONVERT(BIT,
                                                CASE
                                                    WHEN c.max_length = -1
                                                        THEN 1
                                                    ELSE 0
                                                END
                                            ) AS is_max_length,

                                            c.precision,
                                            c.scale,
                                            c.is_nullable,
                                            c.is_identity,
                                            c.is_computed,
                                            c.is_hidden,
                                            c.is_rowguidcol,
                                            c.is_sparse,
                                            c.is_column_set,
                                            c.collation_name,

                                            c.generated_always_type_desc,

                                            CONVERT(NVARCHAR(128),
                                                ic.seed_value)
                                                AS identity_seed,

                                            CONVERT(NVARCHAR(128),
                                                ic.increment_value)
                                                AS identity_increment,

                                            dc.name
                                                AS default_constraint_name,

                                            CASE
                                                WHEN @IncludeSourceCode = 1
                                                THEN OBJECT_DEFINITION(
                                                    c.default_object_id
                                                )
                                            END AS default_value,

                                            CASE
                                                WHEN @IncludeSourceCode = 1
                                                THEN cc.definition
                                            END AS computed_expression,

                                            cc.is_persisted,

                                            ----------------------------
                                            -- CLE PRIMAIRE
                                            ----------------------------

                                            CONVERT(BIT,
                                                CASE
                                                    WHEN EXISTS
                                                    (
                                                        SELECT 1
                                                        FROM sys.indexes AS pk

                                                        INNER JOIN
                                                            sys.index_columns
                                                            AS pkc

                                                            ON pkc.object_id =
                                                               pk.object_id

                                                            AND pkc.index_id =
                                                                pk.index_id

                                                        WHERE pk.object_id =
                                                            c.object_id

                                                          AND
                                                            pk.is_primary_key = 1

                                                          AND pkc.column_id =
                                                            c.column_id

                                                          AND pkc.key_ordinal > 0
                                                    )
                                                    THEN 1
                                                    ELSE 0
                                                END
                                            ) AS is_primary_key,

                                            ----------------------------
                                            -- CLE ETRANGERE
                                            ----------------------------

                                            CONVERT(BIT,
                                                CASE
                                                    WHEN EXISTS
                                                    (
                                                        SELECT 1

                                                        FROM
                                                            sys.foreign_key_columns
                                                            AS fkc

                                                        WHERE
                                                            fkc.parent_object_id =
                                                            c.object_id

                                                          AND
                                                            fkc.parent_column_id =
                                                            c.column_id
                                                    )
                                                    THEN 1
                                                    ELSE 0
                                                END
                                            ) AS is_foreign_key,

                                            CONVERT(NVARCHAR(MAX),
                                                cep.value)
                                                AS description

                                        FROM sys.columns AS c

                                        INNER JOIN sys.types AS ut
                                            ON ut.user_type_id =
                                                c.user_type_id

                                        LEFT JOIN sys.types AS bt
                                            ON bt.user_type_id =
                                                c.system_type_id

                                            AND bt.system_type_id =
                                                c.system_type_id

                                        LEFT JOIN sys.identity_columns AS ic
                                            ON ic.object_id =
                                                c.object_id

                                            AND ic.column_id =
                                                c.column_id

                                        LEFT JOIN sys.computed_columns AS cc
                                            ON cc.object_id =
                                                c.object_id

                                            AND cc.column_id =
                                                c.column_id

                                        LEFT JOIN sys.default_constraints AS dc
                                            ON dc.object_id =
                                                c.default_object_id

                                        LEFT JOIN sys.extended_properties AS cep
                                            ON cep.class = 1
                                            AND cep.major_id = c.object_id
                                            AND cep.minor_id = c.column_id
                                            AND cep.name = N'MS_Description'

                                        WHERE c.object_id = o.object_id

                                        ORDER BY c.column_id

                                        FOR JSON PATH,
                                            INCLUDE_NULL_VALUES
                                    )
                                ) AS columns,

                                --------------------------------
                                -- 06.06. PARAMETRES SQL
                                --------------------------------

                                JSON_QUERY
                                (
                                    (
                                        SELECT
                                            p.parameter_id
                                                AS ordinal_position,

                                            p.name AS parameter_name,

                                            pt.name AS native_data_type,

                                            SCHEMA_NAME(pt.schema_id)
                                                AS data_type_schema,

                                            p.max_length AS max_length_bytes,
                                            p.precision,
                                            p.scale,
                                            p.is_output,
                                            p.is_readonly,
                                            p.has_default_value,

                                            CONVERT(NVARCHAR(MAX),
                                                p.default_value)
                                                AS default_value,

                                            CONVERT(NVARCHAR(MAX),
                                                pep.value)
                                                AS description

                                        FROM sys.parameters AS p

                                        INNER JOIN sys.types AS pt
                                            ON pt.user_type_id =
                                                p.user_type_id

                                        LEFT JOIN
                                            sys.extended_properties AS pep

                                            ON pep.class = 2
                                            AND pep.major_id = p.object_id
                                            AND pep.minor_id = p.parameter_id
                                            AND pep.name = N'MS_Description'

                                        WHERE p.object_id = o.object_id

                                        ORDER BY p.parameter_id

                                        FOR JSON PATH,
                                            INCLUDE_NULL_VALUES
                                    )
                                ) AS parameters,

                                --------------------------------
                                -- 06.07. INDEX ET STOCKAGE
                                --------------------------------

                                JSON_QUERY
                                (
                                    (
                                        SELECT
                                            i.index_id,
                                            i.name AS index_name,
                                            i.type_desc AS index_type,

                                            i.is_unique,
                                            i.is_primary_key,
                                            i.is_unique_constraint,

                                            i.is_disabled,
                                            i.is_hypothetical,
                                            i.fill_factor,
                                            i.is_padded,
                                            i.ignore_dup_key,

                                            i.has_filter,

                                            CASE
                                                WHEN @IncludeSourceCode = 1
                                                THEN i.filter_definition
                                            END AS filter_definition,

                                            i.allow_row_locks,
                                            i.allow_page_locks,

                                            hi.bucket_count
                                                AS hash_bucket_count,

                                            ds.name AS data_space_name,
                                            ds.type_desc AS data_space_type,

                                            ps.name
                                                AS partition_scheme_name,

                                            pf.name
                                                AS partition_function_name,

                                            pf.boundary_value_on_right,

                                            CONVERT(NVARCHAR(MAX),
                                                iep.value)
                                                AS description,

                                            ----------------------------
                                            -- COLONNES INDEXEES
                                            ----------------------------

                                            JSON_QUERY
                                            (
                                                (
                                                    SELECT
                                                        c.name
                                                            AS column_name,

                                                        ix.index_column_id,

                                                        ix.key_ordinal,

                                                        ix.partition_ordinal,

                                                        ix.is_included_column,

                                                        CASE
                                                            WHEN i.type IN (1,2)
                                                             AND ix.key_ordinal > 0
                                                            THEN
                                                                CASE
                                                                    WHEN
                                                                        ix.is_descending_key = 1
                                                                    THEN 'DESC'
                                                                    ELSE 'ASC'
                                                                END
                                                        END AS sort_direction,

                                                        CASE
                                                            WHEN ix.column_id = 0
                                                                THEN 'ROW_LOCATOR'

                                                            WHEN i.type IN (5,6)
                                                                THEN 'COLUMNSTORE'

                                                            WHEN ix.key_ordinal > 0
                                                                THEN 'KEY'

                                                            WHEN ix.is_included_column = 1
                                                                THEN 'INCLUDE'

                                                            WHEN ix.partition_ordinal > 0
                                                                THEN 'PARTITION'

                                                            ELSE 'OTHER'
                                                        END AS column_role

                                                    FROM
                                                        sys.index_columns AS ix

                                                    LEFT JOIN sys.columns AS c

                                                        ON c.object_id =
                                                            ix.object_id

                                                        AND c.column_id =
                                                            ix.column_id

                                                    WHERE ix.object_id =
                                                        i.object_id

                                                      AND ix.index_id =
                                                        i.index_id

                                                    ORDER BY
                                                        ix.index_column_id

                                                    FOR JSON PATH,
                                                        INCLUDE_NULL_VALUES
                                                )
                                            ) AS index_columns,

                                            ----------------------------
                                            -- PARTITIONS ET COMPRESSION
                                            ----------------------------

                                            JSON_QUERY
                                            (
                                                (
                                                    SELECT
                                                        p.partition_number,

                                                        CASE
                                                            WHEN @IncludeRowCounts = 1
                                                            THEN p.rows
                                                        END AS estimated_row_count,

                                                        p.data_compression_desc
                                                            AS compression_type,

                                                        COALESCE(
                                                            pfg.name,
                                                            fg.name
                                                        ) AS filegroup_name

                                                    FROM sys.partitions AS p

                                                    LEFT JOIN
                                                        sys.destination_data_spaces
                                                        AS dds

                                                        ON
                                                            dds.partition_scheme_id =
                                                            ps.data_space_id

                                                        AND dds.destination_id =
                                                            p.partition_number

                                                    LEFT JOIN
                                                        sys.filegroups AS pfg

                                                        ON pfg.data_space_id =
                                                            dds.data_space_id

                                                    LEFT JOIN
                                                        sys.filegroups AS fg

                                                        ON fg.data_space_id =
                                                            i.data_space_id

                                                    WHERE p.object_id =
                                                        i.object_id

                                                      AND p.index_id =
                                                        i.index_id

                                                      AND @IncludePartitions = 1

                                                    ORDER BY
                                                        p.partition_number

                                                    FOR JSON PATH,
                                                        INCLUDE_NULL_VALUES
                                                )
                                            ) AS partitions,

                                            ----------------------------
                                            -- BORNES DE PARTITIONNEMENT
                                            ----------------------------

                                            JSON_QUERY
                                            (
                                                (
                                                    SELECT
                                                        prv.boundary_id,

                                                        CONVERT(NVARCHAR(4000),
                                                            prv.value)
                                                            AS boundary_value,

                                                        CONVERT(NVARCHAR(128),
                                                            SQL_VARIANT_PROPERTY(
                                                                prv.value,
                                                                'BaseType'
                                                            )
                                                        ) AS boundary_data_type

                                                    FROM
                                                        sys.partition_range_values
                                                        AS prv

                                                    WHERE prv.function_id =
                                                        pf.function_id

                                                      AND @IncludePartitions = 1

                                                    ORDER BY prv.boundary_id

                                                    FOR JSON PATH,
                                                        INCLUDE_NULL_VALUES
                                                )
                                            ) AS partition_boundaries

                                        FROM sys.indexes AS i

                                        LEFT JOIN sys.data_spaces AS ds
                                            ON ds.data_space_id =
                                                i.data_space_id

                                        LEFT JOIN sys.partition_schemes AS ps
                                            ON ps.data_space_id =
                                                i.data_space_id

                                        LEFT JOIN sys.partition_functions AS pf
                                            ON pf.function_id =
                                                ps.function_id

                                        LEFT JOIN sys.hash_indexes AS hi
                                            ON hi.object_id =
                                                i.object_id

                                            AND hi.index_id =
                                                i.index_id

                                        LEFT JOIN
                                            sys.extended_properties AS iep

                                            ON iep.class = 7
                                            AND iep.major_id = i.object_id
                                            AND iep.minor_id = i.index_id
                                            AND iep.name = N'MS_Description'

                                        WHERE i.object_id = o.object_id

                                        ORDER BY i.index_id

                                        FOR JSON PATH,
                                            INCLUDE_NULL_VALUES
                                    )
                                ) AS indexes,

                                --------------------------------
                                -- 06.08. CLES PRIMAIRES ET UNIQUE
                                --------------------------------

                                JSON_QUERY
                                (
                                    (
                                        SELECT
                                            kc.name AS constraint_name,
                                            kc.type_desc AS constraint_type,

                                            ki.name AS associated_index,

                                            JSON_QUERY
                                            (
                                                (
                                                    SELECT
                                                        c.name
                                                            AS column_name,

                                                        kic.key_ordinal,

                                                        CASE
                                                            WHEN ki.type IN (1,2)
                                                            THEN
                                                                CASE
                                                                    WHEN
                                                                        kic.is_descending_key = 1
                                                                    THEN 'DESC'
                                                                    ELSE 'ASC'
                                                                END
                                                        END AS sort_direction

                                                    FROM
                                                        sys.index_columns AS kic

                                                    INNER JOIN sys.columns AS c

                                                        ON c.object_id =
                                                            kic.object_id

                                                        AND c.column_id =
                                                            kic.column_id

                                                    WHERE kic.object_id =
                                                        kc.parent_object_id

                                                      AND kic.index_id =
                                                        kc.unique_index_id

                                                      AND kic.key_ordinal > 0

                                                    ORDER BY kic.key_ordinal

                                                    FOR JSON PATH,
                                                        INCLUDE_NULL_VALUES
                                                )
                                            ) AS key_columns

                                        FROM sys.key_constraints AS kc

                                        INNER JOIN sys.indexes AS ki

                                            ON ki.object_id =
                                                kc.parent_object_id

                                            AND ki.index_id =
                                                kc.unique_index_id

                                        WHERE kc.parent_object_id =
                                            o.object_id

                                        ORDER BY kc.name

                                        FOR JSON PATH,
                                            INCLUDE_NULL_VALUES
                                    )
                                ) AS key_constraints,

                                --------------------------------
                                -- 06.09. CLES ETRANGERES
                                --------------------------------

                                JSON_QUERY
                                (
                                    (
                                        SELECT
                                            fk.name AS foreign_key_name,

                                            DB_NAME()
                                                AS referenced_database,

                                            rs.name AS referenced_schema,

                                            rt.name AS referenced_table,

                                            fk.is_disabled,
                                            fk.is_not_trusted,
                                            fk.is_not_for_replication,

                                            fk.delete_referential_action_desc
                                                AS on_delete,

                                            fk.update_referential_action_desc
                                                AS on_update,

                                            JSON_QUERY
                                            (
                                                (
                                                    SELECT
                                                        fkc.constraint_column_id
                                                            AS column_order,

                                                        pc.name
                                                            AS source_column,

                                                        rc2.name
                                                            AS referenced_column

                                                    FROM
                                                        sys.foreign_key_columns
                                                        AS fkc

                                                    INNER JOIN sys.columns AS pc

                                                        ON pc.object_id =
                                                            fkc.parent_object_id

                                                        AND pc.column_id =
                                                            fkc.parent_column_id

                                                    LEFT JOIN sys.columns AS rc2

                                                        ON rc2.object_id =
                                                            fkc.referenced_object_id

                                                        AND rc2.column_id =
                                                            fkc.referenced_column_id

                                                    WHERE
                                                        fkc.constraint_object_id =
                                                        fk.object_id

                                                    ORDER BY
                                                        fkc.constraint_column_id

                                                    FOR JSON PATH,
                                                        INCLUDE_NULL_VALUES
                                                )
                                            ) AS column_mapping

                                        FROM sys.foreign_keys AS fk

                                        LEFT JOIN sys.tables AS rt

                                            ON rt.object_id =
                                                fk.referenced_object_id

                                        LEFT JOIN sys.schemas AS rs

                                            ON rs.schema_id =
                                                rt.schema_id

                                        WHERE fk.parent_object_id =
                                            o.object_id

                                        ORDER BY fk.name

                                        FOR JSON PATH,
                                            INCLUDE_NULL_VALUES
                                    )
                                ) AS foreign_keys,

                                --------------------------------
                                -- 06.10. CONTRAINTES CHECK
                                --------------------------------

                                JSON_QUERY
                                (
                                    (
                                        SELECT
                                            chk.name
                                                AS constraint_name,

                                            c.name AS column_name,

                                            CASE
                                                WHEN @IncludeSourceCode = 1
                                                THEN chk.definition
                                            END AS definition,

                                            chk.is_disabled,
                                            chk.is_not_trusted,
                                            chk.is_not_for_replication,

                                            CONVERT(NVARCHAR(MAX),
                                                chkep.value)
                                                AS description

                                        FROM sys.check_constraints AS chk

                                        LEFT JOIN sys.columns AS c

                                            ON c.object_id =
                                                chk.parent_object_id

                                            AND c.column_id =
                                                chk.parent_column_id

                                        LEFT JOIN
                                            sys.extended_properties AS chkep

                                            ON chkep.class = 1
                                            AND chkep.major_id =
                                                chk.object_id
                                            AND chkep.minor_id = 0
                                            AND chkep.name = N'MS_Description'

                                        WHERE chk.parent_object_id =
                                            o.object_id

                                        ORDER BY chk.name

                                        FOR JSON PATH,
                                            INCLUDE_NULL_VALUES
                                    )
                                ) AS check_constraints,

                                --------------------------------
                                -- 06.11. CONTRAINTES DEFAULT
                                --------------------------------

                                JSON_QUERY
                                (
                                    (
                                        SELECT
                                            dc.name
                                                AS constraint_name,

                                            c.name AS column_name,

                                            CASE
                                                WHEN @IncludeSourceCode = 1
                                                THEN dc.definition
                                            END AS definition,

                                            dc.is_system_named

                                        FROM sys.default_constraints AS dc

                                        INNER JOIN sys.columns AS c

                                            ON c.object_id =
                                                dc.parent_object_id

                                            AND c.column_id =
                                                dc.parent_column_id

                                        WHERE dc.parent_object_id =
                                            o.object_id

                                        ORDER BY c.column_id

                                        FOR JSON PATH,
                                            INCLUDE_NULL_VALUES
                                    )
                                ) AS default_constraints,

                                --------------------------------
                                -- 06.12. DATA LINEAGE
                                -- DEPENDANCES SORTANTES
                                --------------------------------

                                JSON_QUERY
                                (
                                    (
                                        SELECT
                                            dep.referenced_server_name
                                                AS referenced_server,

                                            COALESCE(
                                                dep.referenced_database_name,
                                                CASE
                                                    WHEN dep.referenced_id
                                                         IS NOT NULL
                                                    THEN DB_NAME()
                                                END
                                            ) AS referenced_database,

                                            COALESCE(
                                                dep.referenced_schema_name,
                                                OBJECT_SCHEMA_NAME(
                                                    dep.referenced_id
                                                )
                                            ) AS referenced_schema,

                                            dep.referenced_entity_name
                                                AS referenced_object,

                                            dep.referenced_id
                                                AS referenced_object_id,

                                            COL_NAME(
                                                dep.referencing_id,
                                                dep.referencing_minor_id
                                            ) AS referencing_column,

                                            COL_NAME(
                                                dep.referenced_id,
                                                dep.referenced_minor_id
                                            ) AS referenced_column,

                                            dep.referenced_class_desc,
                                            dep.is_schema_bound_reference,
                                            dep.is_caller_dependent,
                                            dep.is_ambiguous

                                        FROM
                                            sys.sql_expression_dependencies
                                            AS dep

                                        WHERE dep.referencing_id =
                                            o.object_id

                                          AND @IncludeDependencies = 1

                                        ORDER BY
                                            dep.referenced_entity_name,
                                            dep.referenced_minor_id

                                        FOR JSON PATH,
                                            INCLUDE_NULL_VALUES
                                    )
                                ) AS dependencies,

                                --------------------------------
                                -- 06.13. DATA LINEAGE
                                -- OBJETS UTILISANT CET OBJET
                                --------------------------------

                                JSON_QUERY
                                (
                                    (
                                        SELECT DISTINCT
                                            OBJECT_SCHEMA_NAME(
                                                dep.referencing_id
                                            ) AS referencing_schema,

                                            OBJECT_NAME(
                                                dep.referencing_id
                                            ) AS referencing_object,

                                            ro.type_desc
                                                AS referencing_object_type

                                        FROM
                                            sys.sql_expression_dependencies
                                            AS dep

                                        INNER JOIN sys.objects AS ro

                                            ON ro.object_id =
                                                dep.referencing_id

                                        WHERE dep.referenced_id =
                                            o.object_id

                                          AND @IncludeDependencies = 1

                                        ORDER BY
                                            referencing_schema,
                                            referencing_object

                                        FOR JSON PATH,
                                            INCLUDE_NULL_VALUES
                                    )
                                ) AS referenced_by

                            ------------------------------------
                            -- SOURCES PRINCIPALES DES OBJETS
                            ------------------------------------

                            FROM CTE_Objects AS o

                            LEFT JOIN CTE_RowCounts AS rc
                                ON rc.object_id = o.object_id

                            LEFT JOIN sys.tables AS t
                                ON t.object_id = o.object_id

                            LEFT JOIN sys.views AS v
                                ON v.object_id = o.object_id

                            LEFT JOIN sys.sql_modules AS sm
                                ON sm.object_id = o.object_id

                            LEFT JOIN sys.synonyms AS sy
                                ON sy.object_id = o.object_id

                            LEFT JOIN sys.triggers AS tr
                                ON tr.object_id = o.object_id

                            LEFT JOIN sys.sequences AS sq
                                ON sq.object_id = o.object_id

                            LEFT JOIN sys.types AS sqt
                                ON sqt.user_type_id =
                                    sq.user_type_id

                            LEFT JOIN sys.extended_properties AS ep
                                ON ep.class = 1
                                AND ep.major_id = o.object_id
                                AND ep.minor_id = 0
                                AND ep.name = N'MS_Description'

                            WHERE o.schema_id = s.schema_id

                            ORDER BY
                                o.object_type,
                                o.object_name

                            FOR JSON PATH,
                                INCLUDE_NULL_VALUES
                        )
                    ) AS objects

                FROM sys.schemas AS s

                INNER JOIN @Schemas AS f
                    ON f.schema_name = s.name

                LEFT JOIN sys.extended_properties AS sep
                    ON sep.class = 3
                    AND sep.major_id = s.schema_id
                    AND sep.minor_id = 0
                    AND sep.name = N'MS_Description'

                ORDER BY s.name

                FOR JSON PATH,
                    INCLUDE_NULL_VALUES
            )
        ) AS schemas

    FROM sys.databases AS d

    WHERE d.database_id = DB_ID()

    FOR JSON PATH,
        WITHOUT_ARRAY_WRAPPER,
        INCLUDE_NULL_VALUES
);

---------------------------------------------------------------
-- 07. CONTROLE DU DOCUMENT JSON
---------------------------------------------------------------

IF ISNULL(ISJSON(@Metadata), 0) <> 1
BEGIN
    THROW 50002,
        'Erreur : le document JSON genere est invalide.',
        1;
END;

---------------------------------------------------------------
-- 08. RESULTAT FINAL
---------------------------------------------------------------

SELECT @Metadata AS database_metadata_json;
