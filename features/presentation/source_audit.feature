Feature: Source audit for missing translations
  As an operator of the localization desktop application
  I want to scan project sources without modifying PO catalogs
  So that I can review missing translations and hardcoded visible text safely

  Scenario: Django reports gettext and gettext_lazy calls missing from PO catalogs
    Given the frontend shell is wired for source audit
    And a Django source project has gettext calls with one missing PO entry
    When the operator registers the source audit project
    And the operator starts the source audit workflow
    Then the source audit summary reports the missing gettext entry "translation test lazy"
    And the source audit summary does not report the existing gettext entry "translation test"

  Scenario: Django reports hardcoded verbose_name and help_text values
    Given the frontend shell is wired for source audit
    And a Django source project has hardcoded model metadata
    When the operator registers the source audit project
    And the operator starts the source audit workflow
    Then the source audit summary reports hardcoded text "Hardcoded title"
    And the source audit summary reports hardcoded text "Shown to operators"

  Scenario: WordPress reports PHP gettext calls and hardcoded template text
    Given the frontend shell is wired for source audit
    And a WordPress source project has gettext and hardcoded PHP text
    When the operator registers the source audit project
    And the operator starts the source audit workflow
    Then the source audit summary reports the missing gettext entry "Checkout label"
    And the source audit summary reports hardcoded text "Buy now"

  Scenario: Flask reports Python gettext and Jinja template strings
    Given the frontend shell is wired for source audit
    And a Flask source project has gettext and Jinja strings
    When the operator registers the source audit project
    And the operator starts the source audit workflow
    Then the source audit summary reports the missing gettext entry "Welcome message"
    And the source audit summary reports hardcoded text "Account overview"

  Scenario: JavaScript source audit skips technical false positives
    Given the frontend shell is wired for source audit
    And a JavaScript source file has visible and technical strings
    When the operator registers the JavaScript source audit project
    And the operator starts the source audit workflow
    Then the source audit summary reports hardcoded text "Confirm order"
    And the source audit summary does not report the technical string "https://example.com/api"
    And the source audit summary does not report the technical string "button-primary"

  Scenario: Source audit dry-run does not modify PO catalogs
    Given the frontend shell is wired for source audit
    And a Django source project has gettext calls with one missing PO entry
    When the operator records the source audit PO catalog contents
    And the operator registers the source audit project
    And the operator starts the source audit workflow
    Then the source audit PO catalog contents are unchanged

  Scenario: UI shows source audit summary without parsing source files
    Given the frontend shell is wired for source audit
    And a Django source project has hardcoded model metadata
    When the operator registers the source audit project
    And the operator starts the source audit workflow
    Then the audit panel shows a completed status
    And the source audit summary reports scanner origin "django"

  Scenario: Generate a missing PO entry from source audit findings
    Given the frontend shell is wired for source audit
    And a Django source project has gettext calls with one missing PO entry
    When the operator registers the source audit project for catalog generation
    And the operator generates PO entries from source audit findings
    Then the source audit PO catalog contains the generated entry "translation test lazy"
    And the source audit summary reports 1 generated PO entry

  Scenario: Source catalog generation does not duplicate existing entries
    Given the frontend shell is wired for source audit
    And a Django source project has gettext calls with one missing PO entry
    When the operator registers the source audit project for catalog generation
    And the operator generates PO entries from source audit findings
    And the operator generates PO entries from source audit findings
    Then the source audit PO catalog contains one entry "translation test lazy"

  Scenario: Source catalog generation dry-run does not modify PO catalogs
    Given the frontend shell is wired for source audit
    And a Django source project has gettext calls with one missing PO entry
    When the operator records the source audit PO catalog contents
    And the operator registers the source audit project for dry-run catalog generation
    And the operator generates PO entries from source audit findings
    Then the source audit PO catalog contents are unchanged
    And the source audit summary reports 1 planned PO entry

  Scenario: WordPress catalog generation does not run Django makemessages
    Given the frontend shell is wired for source audit
    And a WordPress source project has gettext and hardcoded PHP text
    When the operator registers the source audit project for catalog generation
    And the operator generates PO entries from source audit findings
    Then the source audit PO catalog contains the generated entry "Checkout label"
    And the source audit summary does not mention makemessages

  Scenario: Flask catalog generation does not run Django makemessages
    Given the frontend shell is wired for source audit
    And a Flask source project has gettext and Jinja strings
    When the operator registers the source audit project for catalog generation
    And the operator generates PO entries from source audit findings
    Then the source audit PO catalog contains the generated entry "Welcome message"
    And the source audit summary does not mention makemessages

  Scenario: WordPress creates a missing catalog only from an explicit project default
    Given the frontend shell is wired for source audit
    And a WordPress source project has gettext and hardcoded PHP text without a PO catalog
    And the source audit project defines catalog default "languages/{locale}.po"
    When the operator registers the source audit project for catalog generation
    And the operator generates PO entries from source audit findings
    Then the source audit PO catalog contains the generated entry "Checkout label"
    And the source audit summary reports catalog destination "languages/es_ES.po"

  Scenario: WordPress reports a structured error without a destination catalog
    Given the frontend shell is wired for source audit
    And a WordPress source project has gettext and hardcoded PHP text without a PO catalog
    When the operator registers the source audit project for catalog generation
    And the operator generates PO entries from source audit findings
    Then the source audit summary reports a missing destination catalog error

  Scenario: Flask creates a missing catalog only from an explicit project default
    Given the frontend shell is wired for source audit
    And a Flask source project has gettext and Jinja strings without a PO catalog
    And the source audit project defines catalog default "translations/{locale}/LC_MESSAGES/messages.po"
    When the operator registers the source audit project for catalog generation
    And the operator generates PO entries from source audit findings
    Then the source audit PO catalog contains the generated entry "Welcome message"
    And the source audit summary reports catalog destination "translations/es/LC_MESSAGES/messages.po"

  Scenario: Flask reports a structured error without a destination catalog
    Given the frontend shell is wired for source audit
    And a Flask source project has gettext and Jinja strings without a PO catalog
    When the operator registers the source audit project for catalog generation
    And the operator generates PO entries from source audit findings
    Then the source audit summary reports a missing destination catalog error

  Scenario: Project catalog default has priority over framework and global defaults
    Given the frontend shell is wired for source audit
    And a WordPress source project has gettext and hardcoded PHP text without a PO catalog
    And the source audit global catalog default is "global/{locale}.po"
    And the source audit framework "wordpress" catalog default is "framework/{locale}.po"
    And the source audit project defines catalog default "project/{locale}.po"
    When the operator registers the source audit project for catalog generation
    And the operator generates PO entries from source audit findings
    Then the source audit summary reports catalog destination "project/es_ES.po"

  Scenario: Framework catalog default has priority over the global default
    Given the frontend shell is wired for source audit
    And a WordPress source project has gettext and hardcoded PHP text without a PO catalog
    And the source audit global catalog default is "global/{locale}.po"
    And the source audit framework "wordpress" catalog default is "framework/{locale}.po"
    When the operator registers the source audit project for catalog generation
    And the operator generates PO entries from source audit findings
    Then the source audit summary reports catalog destination "framework/es_ES.po"

  Scenario: Dry-run previews an explicit catalog default without creating it
    Given the frontend shell is wired for source audit
    And a WordPress source project has gettext and hardcoded PHP text without a PO catalog
    And the source audit project defines catalog default "preview/{locale}.po"
    When the operator registers the source audit project for dry-run catalog generation
    And the operator generates PO entries from source audit findings
    Then the source audit PO catalog does not exist
    And the source audit summary reports catalog destination "preview/es_ES.po"

  Scenario: Django catalog generation runs makemessages for the configured locale
    Given the frontend shell is wired for source audit
    And a Django source project has gettext calls with one missing PO entry
    When the operator registers the source audit project for catalog generation
    And the operator generates PO entries from source audit findings
    Then the source audit summary reports 1 makemessages command

  Scenario: Django catalog generation dry-run does not run makemessages
    Given the frontend shell is wired for source audit
    And a Django source project has gettext calls with one missing PO entry
    When the operator registers the source audit project for dry-run catalog generation
    And the operator generates PO entries from source audit findings
    Then the source audit summary does not mention makemessages

  Scenario: Django makemessages failure is reported without aborting shared generation
    Given the frontend shell is wired for source audit
    And a Django source project has gettext calls with one missing PO entry
    And the Django makemessages command fails
    When the operator registers the source audit project for catalog generation
    And the operator generates PO entries from source audit findings
    Then the source audit PO catalog contains the generated entry "translation test lazy"
    And the source audit summary reports a makemessages failure

  Scenario: Generated PO entries reuse configured MO compilation
    Given the frontend shell is wired for source audit
    And a Django source project has gettext calls with one missing PO entry
    When the operator registers the source audit project with MO compilation
    And the operator generates PO entries from source audit findings
    Then the source audit summary reports 1 compiled MO file

  Scenario: Generated PO entries can be translated automatically when enabled
    Given the frontend shell is wired for source audit
    And a Django source project has gettext calls with one missing PO entry
    And the source audit translation provider translates "translation test lazy" as "prueba de traduccion diferida"
    When the operator registers the source audit project with automatic translation
    And the operator generates PO entries from source audit findings
    Then the source audit PO catalog translates "translation test lazy" as "prueba de traduccion diferida"
    And the source audit summary reports 1 provider translation

  Scenario: Generated PO entries stay empty when automatic translation is disabled
    Given the frontend shell is wired for source audit
    And a Django source project has gettext calls with one missing PO entry
    When the operator registers the source audit project for catalog generation
    And the operator generates PO entries from source audit findings
    Then the source audit PO catalog leaves the generated entry "translation test lazy" empty
    And the source audit summary reports 0 translated entries

  Scenario: Source audit automatic translation reuses the persistent cache
    Given the frontend shell is wired for source audit
    And a Django source project has gettext calls with one missing PO entry
    And the source audit translation cache stores "translation test lazy" as "traduccion desde cache"
    When the operator registers the source audit project with automatic translation
    And the operator generates PO entries from source audit findings
    Then the source audit PO catalog translates "translation test lazy" as "traduccion desde cache"
    And the source audit summary reports 1 cache translation
    And the source audit translation provider was not called

  Scenario: Source audit automatic translation reports a provider failure per item
    Given the frontend shell is wired for source audit
    And a Django source project has gettext calls with one missing PO entry
    And the source audit translation provider fails for "translation test lazy"
    When the operator registers the source audit project with automatic translation
    And the operator generates PO entries from source audit findings
    Then the source audit PO catalog leaves the generated entry "translation test lazy" empty
    And the source audit summary reports a translation failure for "translation test lazy"

  Scenario: Source audit automatic translation dry-run performs no writes
    Given the frontend shell is wired for source audit
    And a Django source project has gettext calls with one missing PO entry
    And the source audit translation provider translates "translation test lazy" as "prueba de traduccion diferida"
    When the operator records the source audit PO catalog contents
    And the operator registers the source audit project for dry-run automatic translation
    And the operator generates PO entries from source audit findings
    Then the source audit PO catalog contents are unchanged
    And the source audit translation provider was not called

  Scenario: Source audit automatic translation stats-only performs no writes
    Given the frontend shell is wired for source audit
    And a Django source project has gettext calls with one missing PO entry
    And the source audit translation provider translates "translation test lazy" as "prueba de traduccion diferida"
    When the operator records the source audit PO catalog contents
    And the operator registers the source audit project for stats-only automatic translation
    And the operator generates PO entries from source audit findings
    Then the source audit PO catalog contents are unchanged
    And the source audit translation provider was not called
    And the source audit summary reports stats-only enabled

  Scenario: Translate generates missing source entries when generation is enabled
    Given the frontend shell is wired for source audit
    And a Django source project has gettext calls with one missing PO entry
    When the operator registers the source audit project with translation source generation
    And the operator translates the source audit project
    Then the source audit PO catalog contains the generated entry "translation test lazy"
    And the translation summary reports source scan enabled
    And the translation summary reports 1 generated source PO entry

  Scenario: Translate skips source discovery when source scan is disabled
    Given the frontend shell is wired for source audit
    And a Django source project has gettext calls with one missing PO entry
    When the operator registers the source audit project for catalog generation
    And the operator translates the source audit project
    Then the source audit PO catalog does not contain the generated entry "translation test lazy"
    And the translation summary reports source scan disabled

  Scenario: Translate scans sources without generating PO entries
    Given the frontend shell is wired for source audit
    And a Django source project has gettext calls with one missing PO entry
    When the operator registers the source audit project with translation source scan
    And the operator translates the source audit project
    Then the source audit PO catalog does not contain the generated entry "translation test lazy"
    And the translation summary reports source scan enabled
    And the translation summary reports source generation disabled

  Scenario: Translate reports WordPress source scanning progress
    Given the frontend shell is wired for source audit
    And a WordPress source project has gettext and hardcoded PHP text
    When the operator registers the source audit project with translation source scan
    And the operator translates the source audit project while recording progress
    Then the translation progress reports scanned source file "wp-content/plugins/shop/widget.php"

  Scenario: Translate reports progress while scanning long WordPress source assets
    Given the frontend shell is wired for source audit
    And a WordPress source project has gettext and hardcoded PHP text
    And the WordPress source project has a long-line JavaScript asset
    When the operator registers the source audit project with translation source scan
    And the operator translates the source audit project while recording progress
    Then the translation progress reports scanned source file "wp-content/plugins/shop/assets/admin.js"
