import type { ReferenceDesignRecord } from '@/features/agent/lib/engineering-agent';
import { SENSOR_MEASUREMENTS } from '@/features/agent/lib/sensor-measurements';
import { changeValueOriginChoice, currentValueOriginChoices, legacyValueOriginReviewRequired,
  valueOriginRows, type ValueOriginAction, type ValueOriginDraft, type OriginReferenceRecord } from '@/features/agent/lib/reference-value-origin-review';

const roleLabels: Record<string, string> = { MEASUREMENT: 'Messwert', COMMAND: 'Stellbefehl', FEEDBACK: 'Rückmeldung', STATUS: 'Gerätezustand', FUNCTION_OUTPUT: 'Funktionsausgabe' };
export function ReferenceValueOriginReview({ record, draft, disabled, onChange }: {
  record: ReferenceDesignRecord; draft: ValueOriginDraft; disabled: boolean; onChange: (draft: ValueOriginDraft) => void;
}) {
  if (record.status !== 'REVIEW_REQUIRED' && !legacyValueOriginReviewRequired(record as OriginReferenceRecord)) return null;
  const devices = new Map(record.proposal.devices.map(row => [row.id, row.name]));
  const ports = new Map(record.proposal.ports.map(row => [row.id, row]));
  const choices = currentValueOriginChoices(record, draft);
  const rows = valueOriginRows(record);
  if (!rows.length) return null;
  return <section className="agent-cluster-review" aria-label="Datenherkunft prüfen">
    <h4>Datenherkunft prüfen</h4>
    {record.value_origin_review_error && <p role="alert">Die gespeicherten Angaben zur Datenherkunft können gerade nicht vollständig geprüft werden. Lade den Entwurf erneut; falls er veraltet ist, erstelle den Geräteplan aus derselben Quelle neu.</p>}
    {draft.invalid && <p role="alert">Die gespeicherten Herkunftsentscheidungen sind beschädigt. Bitte die Herkunft ausdrücklich neu wählen; der ursprüngliche Geräteplan bleibt erhalten.</p>}
    <p>Prüfe, welcher konkrete Messwert oder eigenständig belegte Zusatzkanal übertragen wird. Eine Bezeichnung als Rückmeldung oder Status legt die Herkunft noch nicht fest.</p>
    {legacyValueOriginReviewRequired(record as OriginReferenceRecord) && <p role="status">Die Herkunft dieses gespeicherten Entwurfs muss erneut bestätigt werden. Bereits angelegte Modelldaten bleiben erhalten.</p>}
    {rows.map(row => {
      const choice = choices[row.id] ?? { action: '' as ValueOriginAction, sourceText: '', sourceName: '' };
      const primary = record.proposal.measurements.find(item => item.device_id === row.producer_device_id);
      const measurementLabel = SENSOR_MEASUREMENTS.find(item => item.id === primary?.measurement_id)?.label ?? 'noch nicht im Messgrößenkatalog verfügbar';
      const port = row.source_port_id ? ports.get(row.source_port_id) : undefined;
      const change = (patch: Partial<typeof choice>) => onChange(changeValueOriginChoice(record, draft, row.id, patch));
      return <fieldset key={row.id} className="agent-choice-group">
        <legend>{row.signal_name}</legend>
        <dl><div><dt>Sender</dt><dd>{devices.get(row.producer_device_id) ?? 'Noch nicht zugeordnet'}</dd></div>
          <div><dt>Anschluss</dt><dd>{port ? [port.technology, port.network_scope].join(' · ') : 'Noch offen'}</dd></div>
          <div><dt>Vorgeschlagene Datenart</dt><dd>{roleLabels[row.role ?? ''] ?? 'Noch offen'}</dd></div>
          <div><dt>Einheit</dt><dd>{String(row.encoding.unit ?? 'Noch offen')}</dd></div></dl>
        <label>Entscheidung zur Herkunft
          <select aria-label={'Datenherkunft für ' + row.signal_name} disabled={disabled} value={choice.action}
            onChange={event => change({ action: event.target.value as ValueOriginAction })}>
            <option value="">Vorhandenen Vorschlag unverändert prüfen</option>
            {primary && <option value="PRIMARY_MEASUREMENT">Als Messwert der ausgewählten Messgröße übernehmen ({measurementLabel})</option>}
            <option value="CONFIRM_ADDITIONAL">Zusätzlichen Kanal ausdrücklich belegen</option>
            <option value="DISCARD">Nicht angeforderte Zusatznachricht verwerfen</option>
          </select>
        </label>
        {choice.action === 'CONFIRM_ADDITIONAL' && <div>
          <p>Bestätige die angezeigte Nachricht für diesen Sender und Anschluss mit einer eigenen konkreten Quellenklärung. Fehlende Hardware- und Zeitnachweise bleiben offen.</p>
          <label>Bezeichnung der Quellenklärung<input disabled={disabled} value={choice.sourceName}
            onChange={event => change({ sourceName: event.target.value })} /></label>
          <label>Wörtliche Quellenklärung<textarea aria-label={'Quellenklärung für ' + row.signal_name} disabled={disabled} rows={4} value={choice.sourceText}
            onChange={event => change({ sourceText: event.target.value })} /></label>
        </div>}
        {choice.action === 'DISCARD' && <p>Die Zurückweisung betrifft nur diese vorgeschlagene Zusatznachricht. Erforderliche Messwerte und ursprüngliche Anforderungen bleiben verbindlich.</p>}
      </fieldset>;
    })}
    <p>Die Entscheidungen werden erst mit der ausdrücklichen Übernahme des geprüften Entwurfs gespeichert.</p>
  </section>;
}
