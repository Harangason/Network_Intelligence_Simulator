import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1", "[::1]", "::1"]);

function requestHostname(request: Request): string {
  const header = request.headers.get("host")?.trim();
  if (!header) return new URL(request.url).hostname;
  try {
    return new URL(`http://${header}`).hostname;
  } catch {
    return "";
  }
}

/**
 * Fordert das Beenden der lokalen NIS-Installation an. Die Oberfläche stoppt nichts selbst: Sie legt
 * einen Auftrag im Steuerordner ab (NIS_CONTROL_DIR, eingebunden aus var\control). Der beim Start
 * mitgestartete Wächter auf dem Windows-Rechner (scripts\dev\nis-runtime-control.ps1 -Action watch)
 * stoppt daraufhin die Container.
 * Body { mode: "app" } (Standard): NetworkIS stoppen, Datenbank läuft weiter.
 * Body { mode: "full" }: zusätzlich die Datenbank; die KI-Schicht nur, wenn EIP nicht läuft.
 * Nur bei Aufruf über localhost und nur aus der eigenen Oberfläche (kein seitenfremder Aufruf).
 */
export async function POST(request: Request) {
  const controlDir = process.env.NIS_CONTROL_DIR;
  if (!controlDir || process.env.NIS_LOCAL_SHUTDOWN === "0") {
    return Response.json({ ok: false, error: "shutdown_disabled", message: "Das Beenden über die Oberfläche ist auf diesem System nicht freigeschaltet." }, { status: 403 });
  }
  if (!LOCAL_HOSTS.has(requestHostname(request))) {
    return Response.json({ ok: false, error: "shutdown_local_only", message: "NIS kann nur direkt auf diesem Rechner (localhost) beendet werden." }, { status: 403 });
  }
  const fetchSite = request.headers.get("sec-fetch-site");
  if (fetchSite && fetchSite !== "same-origin") {
    return Response.json({ ok: false, error: "shutdown_foreign_origin", message: "Beenden ist nur aus der NIS-Oberfläche möglich." }, { status: 403 });
  }
  const payload = await request.json().catch(() => ({})) as { mode?: unknown };
  const mode = payload?.mode === undefined ? "app" : payload.mode;
  if (mode !== "app" && mode !== "full") {
    return Response.json({ ok: false, error: "shutdown_mode_invalid", message: "Unbekannte Beenden-Variante." }, { status: 400 });
  }
  try {
    await mkdir(controlDir, { recursive: true });
    await writeFile(
      path.join(controlDir, "shutdown-request.json"),
      JSON.stringify({ requestedAt: new Date().toISOString(), mode }),
      { encoding: "utf8" },
    );
  } catch {
    return Response.json({ ok: false, error: "shutdown_request_failed", message: "Der Beenden-Auftrag konnte nicht abgelegt werden." }, { status: 500 });
  }
  return Response.json({ ok: true, mode, message: mode === "full" ? "NIS wird vollständig beendet." : "NIS wird beendet." });
}
