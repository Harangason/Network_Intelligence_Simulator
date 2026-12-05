"use client";

import { useEffect, useRef, useState } from "react";

type ShutdownMode = "app" | "full";
type Step = "choose" | "confirm-full";

function PowerIcon({ size = 14 }: { size?: number }) {
  return (
    <svg aria-hidden="true" fill="none" height={size} stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" viewBox="0 0 24 24" width={size}>
      <path d="M12 2v10" />
      <path d="M18.4 6.6a9 9 0 1 1-12.77.04" />
    </svg>
  );
}

/**
 * Aus-Schalter für die lokale NIS-Installation. "NIS beenden" stoppt den Container NetworkIS
 * (Oberfläche und Backend) und die Hosttelemetrie; die Datenbank läuft weiter.
 * "Vollständig beenden" (mit eigener Bestätigung) stoppt zusätzlich die Datenbank; die mit EIP
 * geteilte KI-Schicht nur, wenn EIP nicht läuft. Nur bei Aufruf über localhost sichtbar.
 */
export function NisShutdownButton() {
  const [local, setLocal] = useState(false);
  const [open, setOpen] = useState(false);
  const [step, setStep] = useState<Step>("choose");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<ShutdownMode | null>(null);
  const [error, setError] = useState("");
  const cancelRef = useRef<HTMLButtonElement>(null);

  useEffect(() => { setLocal(["localhost", "127.0.0.1", "[::1]"].includes(window.location.hostname)); }, []);
  useEffect(() => {
    if (!open) return;
    cancelRef.current?.focus();
    const onKey = (event: KeyboardEvent) => { if (event.key === "Escape" && !busy) setOpen(false); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, busy, step]);

  if (!local) return null;

  function openDialog() {
    setStep("choose");
    setError("");
    setOpen(true);
  }

  function changeStep(next: Step) {
    setError("");
    setStep(next);
  }

  async function shutdown(mode: ShutdownMode) {
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/nis-runtime/shutdown", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode }),
        cache: "no-store",
      });
      const body = await response.json().catch(() => ({})) as { message?: string };
      if (!response.ok) throw new Error(body.message || "NIS konnte nicht beendet werden.");
      setDone(mode);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "NIS konnte nicht beendet werden.");
      setBusy(false);
    }
  }

  const full = step === "confirm-full";

  return (
    <>
      <button aria-label="NIS beenden" className="topbar-command danger nis-shutdown-trigger" onClick={openDialog} title="NIS beenden (lokal)" type="button">
        <PowerIcon />
      </button>
      {open && !done && (
        <div className="nis-shutdown-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget && !busy) setOpen(false); }} role="presentation">
          <section aria-describedby="nis-shutdown-description" aria-labelledby="nis-shutdown-title" aria-modal="true" className="nis-shutdown-dialog" role="alertdialog">
            <header className="nis-shutdown-header">
              <span className="nis-shutdown-icon"><PowerIcon size={17} /></span>
              <div>
                <h2 id="nis-shutdown-title">{full ? "NIS vollständig beenden?" : "NIS beenden?"}</h2>
                <p>Betrifft nur die lokale Installation auf diesem Rechner.</p>
              </div>
              <button aria-label="Dialog schließen" className="nis-shutdown-close" disabled={busy} onClick={() => setOpen(false)} type="button">×</button>
            </header>
            <div className="nis-shutdown-body">
              {full ? (
                <>
                  <p id="nis-shutdown-description">Zusätzlich zu Oberfläche und Backend wird auch die <strong>Datenbank</strong> gestoppt. Laufende Simulationen und Agentenaufträge werden abgebrochen; nicht gespeicherte Änderungen gehen verloren.</p>
                  <p className="nis-shutdown-note critical">Gespeicherte Projekte bleiben erhalten. Die KI-Schicht (Ollama) wird nur mitgestoppt, wenn EIP nicht läuft. Neustart über das Desktop-Symbol „NIS“.</p>
                </>
              ) : (
                <>
                  <p id="nis-shutdown-description">Oberfläche, Backend und Hosttelemetrie werden gestoppt. Laufende Simulationen und Agentenaufträge werden abgebrochen; nicht gespeicherte Änderungen gehen verloren.</p>
                  <p className="nis-shutdown-note">Die Datenbank läuft weiter. Neustart über das Desktop-Symbol „NIS“. Mit „Vollständig beenden“ wird auch sie gestoppt.</p>
                </>
              )}
              {error && <p className="nis-shutdown-error" role="alert">{error}</p>}
            </div>
            {full ? (
              <footer className="nis-shutdown-footer end">
                <button className="button secondary" disabled={busy} onClick={() => changeStep("choose")} ref={cancelRef} type="button">Zurück</button>
                <button className="button nis-shutdown-confirm" disabled={busy} onClick={() => void shutdown("full")} type="button"><PowerIcon />{busy ? "Wird beendet …" : "Alles beenden"}</button>
              </footer>
            ) : (
              <footer className="nis-shutdown-footer">
                <button className="button danger" disabled={busy} onClick={() => changeStep("confirm-full")} type="button">Vollständig beenden</button>
                <div>
                  <button className="button secondary" disabled={busy} onClick={() => setOpen(false)} ref={cancelRef} type="button">Abbrechen</button>
                  <button className="button nis-shutdown-confirm" disabled={busy} onClick={() => void shutdown("app")} type="button"><PowerIcon />{busy ? "Wird beendet …" : "NIS beenden"}</button>
                </div>
              </footer>
            )}
          </section>
        </div>
      )}
      {done && (
        <div aria-live="polite" className="nis-shutdown-done" role="status">
          <div>
            <span className="nis-shutdown-icon large"><PowerIcon size={24} /></span>
            <h2>{done === "full" ? "NIS wird vollständig beendet" : "NIS wird beendet"}</h2>
            <p>{done === "full" ? "NetworkIS und die Datenbank werden gestoppt." : "Oberfläche und Backend werden gestoppt."} Dieses Fenster kann geschlossen werden. Zum erneuten Start das Desktop-Symbol „NIS“ verwenden.</p>
          </div>
        </div>
      )}
    </>
  );
}
