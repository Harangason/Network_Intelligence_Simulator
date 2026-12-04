// Only established domain fields are displayed; arbitrary persisted properties are not rendered.
type Field = { path: string; label: string; reference?: boolean; suffix?: string };
const common: Field[] = [{path:"name",label:"Name"},{path:"description",label:"Beschreibung"},{path:"domain",label:"Domäne"}];
const fields: Record<string, Field[]> = {
  HardwareNode:[{path:"device_type",label:"Gerätetyp"},{path:"identity.installation_zone",label:"Einbauort"}],
  Function:[{path:"hardware_node_id",label:"Zugeordnetes Gerät",reference:true}],
  Interface:[{path:"hardware_node_id",label:"Zugeordnetes Gerät",reference:true},{path:"function_id",label:"Funktion",reference:true},{path:"interface_type",label:"Technologie"}],
  Message:[{path:"interface_id",label:"Kommunikationsschnittstelle",reference:true},{path:"hardware_interface_id",label:"Physischer Bus",reference:true},{path:"message_id_hex",label:"Message-ID"},{path:"direction",label:"Richtung"},{path:"cycle_ms",label:"Zyklus",suffix:" ms"},{path:"dlc",label:"DLC"}],
  Signal:[{path:"message_id",label:"Nachricht",reference:true},{path:"display_name",label:"Anzeigename"},{path:"start_bit",label:"Start-Bit"},{path:"length_bits",label:"Länge",suffix:" Bit"},{path:"byte_order",label:"Byte-Reihenfolge"},{path:"data_type",label:"Datentyp"},{path:"factor",label:"Faktor"},{path:"offset_value",label:"Offset"},{path:"unit",label:"Einheit"},{path:"min_value",label:"Minimum"},{path:"max_value",label:"Maximum"}]
};
function at(value:unknown, path:string):unknown {
  return path.split(".").reduce<unknown>((current,key) => current && typeof current === "object" && !Array.isArray(current) ? (current as Record<string,unknown>)[key] : undefined, value);
}
function display(value:unknown, field:Field, names:Record<string,string>):string {
  if (value === null || value === undefined || value === "") return "Nicht angegeben";
  if (field.reference && typeof value === "string") return names[value] ?? `Nicht aufgelöst (${value})`;
  if (typeof value !== "string" && typeof value !== "number" && typeof value !== "boolean") return "Nicht darstellbar";
  return `${String(value)}${field.suffix ?? ""}`;
}
export function comparisonRows(type:string, before:unknown, after:unknown, names:Record<string,string> = {}) {
  if (!before || !after || typeof before !== "object" || typeof after !== "object" || Array.isArray(before) || Array.isArray(after)) return [];
  return [...common, ...(fields[type] ?? [])].flatMap(field => {
    const left=at(before,field.path), right=at(after,field.path);
    if (Object.is(left,right) || ((left === undefined || left === null) && (right === undefined || right === null))) return [];
    return [{label:field.label, before:display(left,field,names), after:display(right,field,names)}];
  });
}
