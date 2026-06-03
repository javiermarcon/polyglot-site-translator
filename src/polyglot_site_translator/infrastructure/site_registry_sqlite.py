"""SQLite-backed site registry repository."""

from __future__ import annotations

import json
import sqlite3

from polyglot_site_translator.domain.remote_connections.models import (
    BuiltinRemoteConnectionType,
    RemoteConnectionConfig,
    RemoteConnectionFlags,
)
from polyglot_site_translator.domain.site_registry.errors import (
    SiteRegistryConfigurationError,
    SiteRegistryConflictError,
    SiteRegistryNotFoundError,
    SiteRegistryPersistenceError,
)
from polyglot_site_translator.domain.site_registry.models import (
    RegisteredSite,
    SiteProject,
)
from polyglot_site_translator.domain.source_audit.catalog_destinations import (
    POCatalogDestinationPolicy,
    build_catalog_destination_policy_from_mapping,
)
from polyglot_site_translator.domain.sync.scope import (
    ProjectSyncRuleOverride,
    SyncFilterType,
    SyncRuleBehavior,
)
from polyglot_site_translator.infrastructure.database_location import (
    SQLiteDatabaseLocation,
    resolve_sqlite_database_location,
)
from polyglot_site_translator.infrastructure.settings import TomlSettingsService
from polyglot_site_translator.infrastructure.site_secrets import (
    LocalKeySiteSecretCipher,
)
from polyglot_site_translator.presentation.errors import ControlledServiceError


class SqliteSiteRegistryRepository:
    """Persist site registry records in SQLite.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def __init__(
        self,
        *,
        location: SQLiteDatabaseLocation,
        secret_cipher: LocalKeySiteSecretCipher,
    ) -> None:
        """Store repository dependencies and ensure the registry schema exists.

        Args:
            self:
                Value supplied to this callable.
            location:
                Value supplied to this callable.
            secret_cipher:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self._location = location
        self._secret_cipher = secret_cipher
        self._ensure_schema()

    def create_site(self, site: RegisteredSite) -> RegisteredSite:
        """Insert a new site registry record.

        Args:
            self:
                Value supplied to this callable.
            site:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            _map_integrity_error:
                Raised when this callable hits the corresponding error path.
            SiteRegistryPersistenceError:
                Raised when this callable hits the corresponding error path.
        """
        project_statement = """
            INSERT INTO site_registry (
                id,
                name,
                framework_type,
                local_path,
                default_locale,
                compile_mo,
                use_external_translator,
                use_translation_cache,
                only_fuzzy,
                dry_run,
                stats_only,
                report_inconsistencies,
                scan_source_strings,
                generate_source_entries,
                catalog_destination_override,
                is_active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        connection_statement = """
            INSERT INTO site_remote_connections (
                id,
                site_project_id,
                connection_type,
                host,
                port,
                username,
                password_encrypted,
                remote_path,
                passive_mode,
                verify_host,
                use_adapter_sync_filters
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        try:
            with self._connect() as connection:
                connection.execute(project_statement, _project_params(site.project))
                if site.remote_connection is not None:
                    connection.execute(
                        connection_statement,
                        _connection_params(site.remote_connection, self._secret_cipher),
                    )
                    _replace_sync_rule_overrides(connection, site.remote_connection)
        except sqlite3.IntegrityError as error:
            raise _map_integrity_error(site.name) from error
        except sqlite3.Error as error:
            msg = (
                f"SQLite site registry write failed at {self._location.database_path}."
            )
            raise SiteRegistryPersistenceError(msg) from error
        return site

    def list_sites(self) -> list[RegisteredSite]:
        """Return persisted site registry records ordered by name.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            SiteRegistryPersistenceError:
                Raised when this callable hits the corresponding error path.
        """
        statement = """
            SELECT
                project.id,
                project.name,
                project.framework_type,
                project.local_path,
                project.default_locale,
                project.compile_mo,
                project.use_external_translator,
                project.use_translation_cache,
                project.only_fuzzy,
                project.dry_run,
                project.stats_only,
                project.report_inconsistencies,
                project.scan_source_strings,
                project.generate_source_entries,
                project.catalog_destination_override,
                project.is_active,
                remote.id AS remote_id,
                remote.connection_type,
                remote.host,
                remote.port,
                remote.username,
                remote.password_encrypted,
                remote.remote_path,
                remote.passive_mode,
                remote.verify_host,
                remote.use_adapter_sync_filters
            FROM site_registry AS project
            LEFT JOIN site_remote_connections AS remote
                ON remote.site_project_id = project.id
            ORDER BY project.name COLLATE NOCASE
        """
        try:
            with self._connect() as connection:
                rows = connection.execute(statement).fetchall()
                overrides_by_site = _fetch_sync_rule_overrides(connection)
        except sqlite3.Error as error:
            msg = f"SQLite site registry read failed at {self._location.database_path}."
            raise SiteRegistryPersistenceError(msg) from error
        return [
            _map_row_to_site(
                row,
                self._secret_cipher,
                overrides_by_site.get(str(row["id"]), ()),
            )
            for row in rows
        ]

    def get_site(self, site_id: str) -> RegisteredSite:
        """Return a single site registry record.

        Args:
            self:
                Value supplied to this callable.
            site_id:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            SiteRegistryNotFoundError:
                Raised when this callable hits the corresponding error path.
            SiteRegistryPersistenceError:
                Raised when this callable hits the corresponding error path.
        """
        statement = """
            SELECT
                project.id,
                project.name,
                project.framework_type,
                project.local_path,
                project.default_locale,
                project.compile_mo,
                project.use_external_translator,
                project.use_translation_cache,
                project.only_fuzzy,
                project.dry_run,
                project.stats_only,
                project.report_inconsistencies,
                project.scan_source_strings,
                project.generate_source_entries,
                project.catalog_destination_override,
                project.is_active,
                remote.id AS remote_id,
                remote.connection_type,
                remote.host,
                remote.port,
                remote.username,
                remote.password_encrypted,
                remote.remote_path,
                remote.passive_mode,
                remote.verify_host,
                remote.use_adapter_sync_filters
            FROM site_registry AS project
            LEFT JOIN site_remote_connections AS remote
                ON remote.site_project_id = project.id
            WHERE project.id = ?
        """
        try:
            with self._connect() as connection:
                row = connection.execute(statement, (site_id,)).fetchone()
                overrides_by_site = _fetch_sync_rule_overrides(
                    connection, site_ids=(site_id,)
                )
        except sqlite3.Error as error:
            msg = f"SQLite site registry read failed at {self._location.database_path}."
            raise SiteRegistryPersistenceError(msg) from error
        if row is None:
            msg = f"Unknown site id: {site_id}"
            raise SiteRegistryNotFoundError(msg)
        return _map_row_to_site(
            row,
            self._secret_cipher,
            overrides_by_site.get(site_id, ()),
        )

    def update_site(self, site: RegisteredSite) -> RegisteredSite:
        """Persist changes for an existing site registry record.

        Args:
            self:
                Value supplied to this callable.
            site:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            _map_integrity_error:
                Raised when this callable hits the corresponding error path.
            SiteRegistryPersistenceError:
                Raised when this callable hits the corresponding error path.
            SiteRegistryNotFoundError:
                Raised when this callable hits the corresponding error path.
        """
        project_statement = """
            UPDATE site_registry
            SET
                name = ?,
                framework_type = ?,
                local_path = ?,
                default_locale = ?,
                compile_mo = ?,
                use_external_translator = ?,
                use_translation_cache = ?,
                only_fuzzy = ?,
                dry_run = ?,
                stats_only = ?,
                report_inconsistencies = ?,
                scan_source_strings = ?,
                generate_source_entries = ?,
                catalog_destination_override = ?,
                is_active = ?
            WHERE id = ?
        """
        delete_connection_statement = (
            "DELETE FROM site_remote_connections WHERE site_project_id = ?"
        )
        delete_rule_override_statement = (
            "DELETE FROM site_remote_sync_rule_overrides WHERE site_project_id = ?"
        )
        insert_connection_statement = """
            INSERT INTO site_remote_connections (
                id,
                site_project_id,
                connection_type,
                host,
                port,
                username,
                password_encrypted,
                remote_path,
                passive_mode,
                verify_host,
                use_adapter_sync_filters
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        try:
            with self._connect() as connection:
                cursor = connection.execute(
                    project_statement, _project_update_params(site.project)
                )
                if cursor.rowcount == 0:
                    msg = f"Unknown site id: {site.id}"
                    raise SiteRegistryNotFoundError(msg)
                connection.execute(delete_connection_statement, (site.id,))
                connection.execute(delete_rule_override_statement, (site.id,))
                if site.remote_connection is not None:
                    connection.execute(
                        insert_connection_statement,
                        _connection_params(site.remote_connection, self._secret_cipher),
                    )
                    _replace_sync_rule_overrides(connection, site.remote_connection)
        except sqlite3.IntegrityError as error:
            raise _map_integrity_error(site.name) from error
        except sqlite3.Error as error:
            msg = (
                f"SQLite site registry write failed at {self._location.database_path}."
            )
            raise SiteRegistryPersistenceError(msg) from error
        return site

    def delete_site(self, site_id: str) -> None:
        """Delete a site registry record.

        Args:
            self:
                Value supplied to this callable.
            site_id:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            SiteRegistryNotFoundError:
                Raised when this callable hits the corresponding error path.
            SiteRegistryPersistenceError:
                Raised when this callable hits the corresponding error path.
        """
        statement = "DELETE FROM site_registry WHERE id = ?"
        try:
            with self._connect() as connection:
                cursor = connection.execute(statement, (site_id,))
        except sqlite3.Error as error:
            msg = (
                f"SQLite site registry delete failed at {self._location.database_path}."
            )
            raise SiteRegistryPersistenceError(msg) from error
        if cursor.rowcount == 0:
            msg = f"Unknown site id: {site_id}"
            raise SiteRegistryNotFoundError(msg)

    def fetch_encrypted_password(self, site_id: str) -> str:
        """Return the stored encrypted password for integration tests.

        Args:
            self:
                Value supplied to this callable.
            site_id:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            SiteRegistryNotFoundError:
                Raised when this callable hits the corresponding error path.
            SiteRegistryPersistenceError:
                Raised when this callable hits the corresponding error path.
        """
        statement = """
            SELECT password_encrypted
            FROM site_remote_connections
            WHERE site_project_id = ?
        """
        try:
            with self._connect() as connection:
                row = connection.execute(statement, (site_id,)).fetchone()
        except sqlite3.Error as error:
            msg = f"SQLite site registry read failed at {self._location.database_path}."
            raise SiteRegistryPersistenceError(msg) from error
        if row is None:
            msg = f"Unknown site id: {site_id}"
            raise SiteRegistryNotFoundError(msg)
        return str(row["password_encrypted"])

    def _ensure_schema(self) -> None:
        """Handle ensure schema.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            SiteRegistryPersistenceError:
                Raised when this callable hits the corresponding error path.
        """
        try:
            self._location.directory.mkdir(parents=True, exist_ok=True)
            with self._connect() as connection:
                connection.execute("PRAGMA foreign_keys = ON")
                _ensure_project_table(connection)
                _ensure_remote_table(connection)
                _ensure_sync_rule_override_table(connection)
                _migrate_legacy_ftp_schema(connection)
        except sqlite3.Error as error:
            msg = (
                "SQLite schema initialization failed at "
                f"{self._location.database_path}."
            )
            raise SiteRegistryPersistenceError(msg) from error
        except OSError as error:
            msg = (
                f"SQLite directory could not be prepared at {self._location.directory}."
            )
            raise SiteRegistryPersistenceError(msg) from error

    def _connect(self) -> sqlite3.Connection:
        """Handle connect.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        connection = sqlite3.connect(self._location.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection


def _ensure_project_table(connection: sqlite3.Connection) -> None:
    """Handle ensure project table.

    Args:
        connection:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    connection.execute(
        """CREATE TABLE IF NOT EXISTS site_registry (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            framework_type TEXT NOT NULL,
            local_path TEXT NOT NULL UNIQUE,
            default_locale TEXT NOT NULL,
            compile_mo INTEGER NOT NULL CHECK (compile_mo IN (0, 1)) DEFAULT 1,
            use_external_translator INTEGER NOT NULL CHECK (
                use_external_translator IN (0, 1)
            ) DEFAULT 1,
            use_translation_cache INTEGER NOT NULL CHECK (
                use_translation_cache IN (0, 1)
            ) DEFAULT 1,
            only_fuzzy INTEGER NOT NULL CHECK (only_fuzzy IN (0, 1)) DEFAULT 0,
            dry_run INTEGER NOT NULL CHECK (dry_run IN (0, 1)) DEFAULT 0,
            stats_only INTEGER NOT NULL CHECK (stats_only IN (0, 1)) DEFAULT 0,
            report_inconsistencies INTEGER NOT NULL CHECK (
                report_inconsistencies IN (0, 1)
            ) DEFAULT 0,
            scan_source_strings INTEGER NOT NULL CHECK (
                scan_source_strings IN (0, 1)
            ) DEFAULT 0,
            generate_source_entries INTEGER NOT NULL CHECK (
                generate_source_entries IN (0, 1)
            ) DEFAULT 0,
            catalog_destination_override TEXT,
            is_active INTEGER NOT NULL CHECK (is_active IN (0, 1))
        )
        """
    )
    columns = _get_table_columns(connection, "site_registry")
    if "compile_mo" not in columns:
        connection.execute(
            """ALTER TABLE site_registry
            ADD COLUMN compile_mo INTEGER NOT NULL DEFAULT 1
            """
        )
    if "use_external_translator" not in columns:
        connection.execute(
            """ALTER TABLE site_registry
            ADD COLUMN use_external_translator INTEGER NOT NULL DEFAULT 1
            """
        )
    if "use_translation_cache" not in columns:
        connection.execute(
            """ALTER TABLE site_registry
            ADD COLUMN use_translation_cache INTEGER NOT NULL DEFAULT 1
            """
        )
    if "only_fuzzy" not in columns:
        connection.execute(
            """ALTER TABLE site_registry
            ADD COLUMN only_fuzzy INTEGER NOT NULL DEFAULT 0
            """
        )
    if "dry_run" not in columns:
        connection.execute(
            """ALTER TABLE site_registry
            ADD COLUMN dry_run INTEGER NOT NULL DEFAULT 0
            """
        )
    if "stats_only" not in columns:
        connection.execute(
            """ALTER TABLE site_registry
            ADD COLUMN stats_only INTEGER NOT NULL DEFAULT 0
            """
        )
    if "report_inconsistencies" not in columns:
        connection.execute(
            """ALTER TABLE site_registry
            ADD COLUMN report_inconsistencies INTEGER NOT NULL DEFAULT 0
            """
        )
    if "scan_source_strings" not in columns:
        connection.execute(
            """ALTER TABLE site_registry
            ADD COLUMN scan_source_strings INTEGER NOT NULL DEFAULT 0
            """
        )
    if "generate_source_entries" not in columns:
        connection.execute(
            """ALTER TABLE site_registry
            ADD COLUMN generate_source_entries INTEGER NOT NULL DEFAULT 0
            """
        )
    if "catalog_destination_override" not in columns:
        connection.execute(
            """ALTER TABLE site_registry
            ADD COLUMN catalog_destination_override TEXT
            """
        )


def _ensure_remote_table(connection: sqlite3.Connection) -> None:
    """Handle ensure remote table.

    Args:
        connection:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    connection.execute(
        """CREATE TABLE IF NOT EXISTS site_remote_connections (
            id TEXT PRIMARY KEY,
            site_project_id TEXT NOT NULL UNIQUE,
            connection_type TEXT NOT NULL,
            host TEXT NOT NULL,
            port INTEGER NOT NULL,
            username TEXT NOT NULL,
                password_encrypted TEXT NOT NULL,
                remote_path TEXT NOT NULL,
                passive_mode INTEGER NOT NULL CHECK (passive_mode IN (0, 1)),
                verify_host INTEGER NOT NULL CHECK (verify_host IN (0, 1)),
                use_adapter_sync_filters INTEGER NOT NULL CHECK (
                    use_adapter_sync_filters IN (0, 1)
                ) DEFAULT 0,
                FOREIGN KEY (site_project_id) REFERENCES site_registry(id)
                ON DELETE CASCADE
            )
            """
    )
    columns = _get_table_columns(connection, "site_remote_connections")
    if "use_adapter_sync_filters" not in columns:
        connection.execute(
            """ALTER TABLE site_remote_connections
            ADD COLUMN use_adapter_sync_filters INTEGER NOT NULL DEFAULT 0
            """
        )


def _ensure_sync_rule_override_table(connection: sqlite3.Connection) -> None:
    """Handle ensure sync rule override table.

    Args:
        connection:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    connection.execute(
        """CREATE TABLE IF NOT EXISTS site_remote_sync_rule_overrides (
            rule_key TEXT NOT NULL,
            site_project_id TEXT NOT NULL,
            target_rule_key TEXT,
            relative_path TEXT NOT NULL,
            filter_type TEXT NOT NULL,
            rule_behavior TEXT NOT NULL,
            is_enabled INTEGER NOT NULL CHECK (is_enabled IN (0, 1)),
            description TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (rule_key, site_project_id),
            FOREIGN KEY (site_project_id) REFERENCES site_registry(id) ON DELETE CASCADE
        )
        """
    )


def _migrate_legacy_ftp_schema(connection: sqlite3.Connection) -> None:
    """Handle migrate legacy ftp schema.

    Args:
        connection:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    columns = _get_table_columns(connection, "site_registry")
    legacy_columns = {
        "ftp_host",
        "ftp_port",
        "ftp_username",
        "ftp_password_encrypted",
        "ftp_remote_path",
    }
    if not legacy_columns.issubset(set(columns)):
        return
    connection.execute(
        """CREATE TEMP TABLE site_remote_connections_legacy_migration AS
        SELECT
            'remote-' || id AS id,
            id AS site_project_id,
            ? AS connection_type,
            ftp_host AS host,
            ftp_port AS port,
            ftp_username AS username,
            ftp_password_encrypted AS password_encrypted,
            ftp_remote_path AS remote_path,
            1 AS passive_mode,
            1 AS verify_host,
            0 AS use_adapter_sync_filters
        FROM site_registry
        WHERE TRIM(COALESCE(ftp_host, '')) != ''
        """,
        (BuiltinRemoteConnectionType.FTP.value,),
    )
    connection.execute(
        """CREATE TABLE IF NOT EXISTS site_registry_migrated (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            framework_type TEXT NOT NULL,
            local_path TEXT NOT NULL UNIQUE,
            default_locale TEXT NOT NULL,
            compile_mo INTEGER NOT NULL CHECK (compile_mo IN (0, 1)) DEFAULT 1,
            use_external_translator INTEGER NOT NULL CHECK (
                use_external_translator IN (0, 1)
            ) DEFAULT 1,
            use_translation_cache INTEGER NOT NULL CHECK (
                use_translation_cache IN (0, 1)
            ) DEFAULT 1,
            only_fuzzy INTEGER NOT NULL CHECK (only_fuzzy IN (0, 1)) DEFAULT 0,
            dry_run INTEGER NOT NULL CHECK (dry_run IN (0, 1)) DEFAULT 0,
            stats_only INTEGER NOT NULL CHECK (stats_only IN (0, 1)) DEFAULT 0,
            report_inconsistencies INTEGER NOT NULL CHECK (
                report_inconsistencies IN (0, 1)
            ) DEFAULT 0,
            scan_source_strings INTEGER NOT NULL CHECK (
                scan_source_strings IN (0, 1)
            ) DEFAULT 0,
            generate_source_entries INTEGER NOT NULL CHECK (
                generate_source_entries IN (0, 1)
            ) DEFAULT 0,
            catalog_destination_override TEXT,
            is_active INTEGER NOT NULL CHECK (is_active IN (0, 1))
        )
        """
    )
    connection.execute(
        """INSERT INTO site_registry_migrated (
            id,
            name,
            framework_type,
            local_path,
            default_locale,
            compile_mo,
            use_external_translator,
            use_translation_cache,
            only_fuzzy,
            dry_run,
            stats_only,
            report_inconsistencies,
            scan_source_strings,
            generate_source_entries,
            catalog_destination_override,
            is_active
        )
        SELECT
            id,
            name,
            framework_type,
            local_path,
            default_locale,
            1 AS compile_mo,
            1 AS use_external_translator,
            1 AS use_translation_cache,
            0 AS only_fuzzy,
            0 AS dry_run,
            0 AS stats_only,
            0 AS report_inconsistencies,
            0 AS scan_source_strings,
            0 AS generate_source_entries,
            NULL AS catalog_destination_override,
            is_active
        FROM site_registry
        """
    )
    connection.execute("DROP TABLE site_registry")
    connection.execute("ALTER TABLE site_registry_migrated RENAME TO site_registry")
    connection.execute(
        """INSERT INTO site_remote_connections (
            id,
            site_project_id,
            connection_type,
            host,
            port,
            username,
            password_encrypted,
            remote_path,
            passive_mode,
            verify_host,
            use_adapter_sync_filters
        )
        SELECT
            legacy.id,
            legacy.site_project_id,
            legacy.connection_type,
            legacy.host,
            legacy.port,
            legacy.username,
            legacy.password_encrypted,
            legacy.remote_path,
            legacy.passive_mode,
            legacy.verify_host,
            legacy.use_adapter_sync_filters
        FROM site_remote_connections_legacy_migration AS legacy
        WHERE NOT EXISTS (
            SELECT 1
            FROM site_remote_connections
            WHERE site_project_id = legacy.site_project_id
        )
        """
    )
    connection.execute("DROP TABLE site_remote_connections_legacy_migration")


def _get_table_columns(connection: sqlite3.Connection, table_name: str) -> list[str]:
    """Return table columns.

    Args:
        connection:
            Value supplied to this callable.
        table_name:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    rows = connection.execute(f"PRAGMA table_info({table_name})").fetchall()
    return [str(row["name"]) for row in rows]


def _project_params(project: SiteProject) -> tuple[object, ...]:
    """Handle project params.

    Args:
        project:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    return (
        project.id,
        project.name,
        project.framework_type,
        project.local_path,
        project.default_locale,
        int(project.compile_mo),
        int(project.use_external_translator),
        int(project.use_translation_cache),
        int(project.only_fuzzy),
        int(project.dry_run),
        int(project.stats_only),
        int(project.report_inconsistencies),
        int(project.scan_source_strings),
        int(project.generate_source_entries),
        _serialize_catalog_destination_policy(project.catalog_destination_override),
        int(project.is_active),
    )


def _project_update_params(project: SiteProject) -> tuple[object, ...]:
    """Handle project update params.

    Args:
        project:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    return (
        project.name,
        project.framework_type,
        project.local_path,
        project.default_locale,
        int(project.compile_mo),
        int(project.use_external_translator),
        int(project.use_translation_cache),
        int(project.only_fuzzy),
        int(project.dry_run),
        int(project.stats_only),
        int(project.report_inconsistencies),
        int(project.scan_source_strings),
        int(project.generate_source_entries),
        _serialize_catalog_destination_policy(project.catalog_destination_override),
        int(project.is_active),
        project.id,
    )


def _connection_params(
    connection: RemoteConnectionConfig,
    secret_cipher: LocalKeySiteSecretCipher,
) -> tuple[object, ...]:
    """Handle connection params.

    Args:
        connection:
            Value supplied to this callable.
        secret_cipher:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    return (
        connection.id,
        connection.site_project_id,
        connection.connection_type,
        connection.host,
        connection.port,
        connection.username,
        secret_cipher.encrypt(connection.password),
        connection.remote_path,
        int(connection.flags.passive_mode),
        int(connection.flags.verify_host),
        int(connection.flags.use_adapter_sync_filters),
    )


def _replace_sync_rule_overrides(
    connection: sqlite3.Connection,
    remote_connection: RemoteConnectionConfig,
) -> None:
    """Handle replace sync rule overrides.

    Args:
        connection:
            Value supplied to this callable.
        remote_connection:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    if remote_connection.flags.sync_rule_overrides == ():
        return
    connection.executemany(
        """INSERT INTO site_remote_sync_rule_overrides (
            rule_key,
            site_project_id,
            target_rule_key,
            relative_path,
            filter_type,
            rule_behavior,
            is_enabled,
            description
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                override.rule_key,
                remote_connection.site_project_id,
                override.target_rule_key,
                override.relative_path,
                override.filter_type.value,
                override.behavior.value,
                int(override.is_enabled),
                override.description,
            )
            for override in remote_connection.flags.sync_rule_overrides
        ],
    )


def _fetch_sync_rule_overrides(
    connection: sqlite3.Connection,
    *,
    site_ids: tuple[str, ...] | None = None,
) -> dict[str, tuple[ProjectSyncRuleOverride, ...]]:
    """Handle fetch sync rule overrides.

    Args:
        connection:
            Value supplied to this callable.
        site_ids:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    statement = """
        SELECT
            rule_key,
            site_project_id,
            target_rule_key,
            relative_path,
            filter_type,
            rule_behavior,
            is_enabled,
            description
        FROM site_remote_sync_rule_overrides
    """
    params: tuple[object, ...] = ()
    if site_ids:
        placeholders = ", ".join("?" for _ in site_ids)
        statement += f" WHERE site_project_id IN ({placeholders})"
        params = tuple(site_ids)
    rows = connection.execute(statement, params).fetchall()
    overrides_by_site: dict[str, list[ProjectSyncRuleOverride]] = {}
    for row in rows:
        site_project_id = str(row["site_project_id"])
        overrides_by_site.setdefault(site_project_id, []).append(
            ProjectSyncRuleOverride(
                rule_key=str(row["rule_key"]),
                target_rule_key=(
                    str(row["target_rule_key"])
                    if row["target_rule_key"] is not None
                    else None
                ),
                relative_path=str(row["relative_path"]),
                filter_type=SyncFilterType(str(row["filter_type"])),
                behavior=SyncRuleBehavior(str(row["rule_behavior"])),
                is_enabled=bool(row["is_enabled"]),
                description=str(row["description"]),
            )
        )
    return {
        site_project_id: tuple(overrides)
        for site_project_id, overrides in overrides_by_site.items()
    }


def _map_row_to_site(
    row: sqlite3.Row,
    secret_cipher: LocalKeySiteSecretCipher,
    sync_rule_overrides: tuple[ProjectSyncRuleOverride, ...],
) -> RegisteredSite:
    """Map row to site.

    Args:
        row:
            Value supplied to this callable.
        secret_cipher:
            Value supplied to this callable.
        sync_rule_overrides:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    project = SiteProject(
        id=str(row["id"]),
        name=str(row["name"]),
        framework_type=str(row["framework_type"]),
        local_path=str(row["local_path"]),
        default_locale=str(row["default_locale"]),
        compile_mo=bool(row["compile_mo"]),
        use_external_translator=bool(row["use_external_translator"]),
        use_translation_cache=bool(row["use_translation_cache"]),
        only_fuzzy=bool(row["only_fuzzy"]),
        dry_run=bool(row["dry_run"]),
        stats_only=bool(row["stats_only"]),
        report_inconsistencies=bool(row["report_inconsistencies"]),
        scan_source_strings=bool(row["scan_source_strings"]),
        generate_source_entries=bool(row["generate_source_entries"]),
        catalog_destination_override=_deserialize_catalog_destination_policy(
            row["catalog_destination_override"]
        ),
        is_active=bool(row["is_active"]),
    )
    remote_connection: RemoteConnectionConfig | None = None
    if row["remote_id"] is not None:
        remote_connection = RemoteConnectionConfig(
            id=str(row["remote_id"]),
            site_project_id=project.id,
            connection_type=str(row["connection_type"]),
            host=str(row["host"]),
            port=int(row["port"]),
            username=str(row["username"]),
            password=secret_cipher.decrypt(str(row["password_encrypted"])),
            remote_path=str(row["remote_path"]),
            flags=RemoteConnectionFlags(
                passive_mode=bool(row["passive_mode"]),
                verify_host=bool(row["verify_host"]),
                use_adapter_sync_filters=bool(row["use_adapter_sync_filters"]),
                sync_rule_overrides=sync_rule_overrides,
            ),
        )
    return RegisteredSite(project=project, remote_connection=remote_connection)


def _serialize_catalog_destination_policy(
    policy: POCatalogDestinationPolicy | None,
) -> str | None:
    """Serialize an optional project PO destination policy for SQLite.

    Args:
        policy:
            Optional typed project override.

    Returns:
        str | None:
            Stable JSON object or ``None`` when no override is configured.
    """
    if policy is None:
        return None
    return json.dumps(
        {
            "allow_create": policy.allow_create,
            "domain": policy.domain,
            "layout": policy.layout,
            "relative_path_template": policy.relative_path_template,
        },
        sort_keys=True,
    )


def _deserialize_catalog_destination_policy(
    raw_policy: object,
) -> POCatalogDestinationPolicy | None:
    """Deserialize an optional SQLite project PO destination policy.

    Args:
        raw_policy:
            SQLite value loaded from the project row.

    Returns:
        POCatalogDestinationPolicy | None:
            Typed project override or ``None``.

    Raises:
        SiteRegistryPersistenceError:
            Raised when persisted policy JSON is malformed.
    """
    if raw_policy is None:
        return None
    try:
        payload = json.loads(str(raw_policy))
    except json.JSONDecodeError as error:
        msg = "SQLite site registry contains an invalid PO destination policy."
        raise SiteRegistryPersistenceError(msg) from error
    if not isinstance(payload, dict):
        msg = "SQLite site registry PO destination policy must be a JSON object."
        raise SiteRegistryPersistenceError(msg)
    try:
        return build_catalog_destination_policy_from_mapping(payload)
    except (TypeError, ValueError) as error:
        msg = "SQLite site registry contains invalid PO destination policy fields."
        raise SiteRegistryPersistenceError(msg) from error


def _map_integrity_error(site_name: str) -> SiteRegistryConflictError:
    """Map integrity error.

    Args:
        site_name:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    msg = f"A site with the name '{site_name}' already exists."
    return SiteRegistryConflictError(msg)


class ConfiguredSqliteSiteRegistryRepository:
    """Resolve the SQLite location from app settings before each repository operation.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def __init__(self, settings_service: TomlSettingsService) -> None:
        """Defer repository construction until settings have resolved the database path.

        Args:
            self:
                Value supplied to this callable.
            settings_service:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self._settings_service = settings_service

    def create_site(self, site: RegisteredSite) -> RegisteredSite:
        """Create a site using the repository resolved from the current app settings.

        Args:
            self:
                Value supplied to this callable.
            site:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return self._build_repository().create_site(site)

    def list_sites(self) -> list[RegisteredSite]:
        """List sites using the repository resolved from the current app settings.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return self._build_repository().list_sites()

    def get_site(self, site_id: str) -> RegisteredSite:
        """Load one site using the repository resolved from the current app settings.

        Args:
            self:
                Value supplied to this callable.
            site_id:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return self._build_repository().get_site(site_id)

    def update_site(self, site: RegisteredSite) -> RegisteredSite:
        """Update a site using the repository resolved from the current app settings.

        Args:
            self:
                Value supplied to this callable.
            site:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return self._build_repository().update_site(site)

    def delete_site(self, site_id: str) -> None:
        """Delete a site using the repository resolved from the current app settings.

        Args:
            self:
                Value supplied to this callable.
            site_id:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self._build_repository().delete_site(site_id)

    def _build_repository(self) -> SqliteSiteRegistryRepository:
        """Build repository.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            SiteRegistryConfigurationError:
                Raised when this callable hits the corresponding error path.
        """
        try:
            settings_state = self._settings_service.load_settings()
            location = resolve_sqlite_database_location(settings_state.app_settings)
        except ControlledServiceError as error:
            raise SiteRegistryConfigurationError(str(error)) from error
        return SqliteSiteRegistryRepository(
            location=location,
            secret_cipher=LocalKeySiteSecretCipher(
                self._settings_service.settings_path.parent / "site_registry.key"
            ),
        )
