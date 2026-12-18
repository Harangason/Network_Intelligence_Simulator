# NIS Agenten verwenden

- `nis_technology_contracts`: TechnologyProfile, Kommunikationsmechanismen und physische Verträge. Beispiel: „Nutze nis_technology_contracts für die Prüfung einer neuen PHY-Parametrierung.“
- `nis_ui_logic`: NIS Fachlogik, Simulation und UI nach räumlichen und Kommunikationsverträgen. Beispiel: „Nutze nis_ui_logic, um eine branchenneutrale räumliche Gruppierung in der Simulation umzusetzen.“
- `nis_validation`: unabhängige read-only Validierung; isolierte SQL-Tests und vorgeschriebene Release Gates. Beispiel: „Nutze nis-validation, um diesen Stand anhand isolierter Testprotokolle und des vorgeschriebenen Release Gate zu prüfen.“

Profile liegen in `.claude/agents/` (hyphenierte Namen) und `.codex/agents/`. AGENTS.md und jeweilige Domänenverträge sind verbindlich. Claude-Prüferprofile beschränken Werkzeuge auf Read, Grep und Glob.
