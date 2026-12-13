import { Banknote, Building2, Landmark, FileText, Flag, MapPin, ShieldAlert, User, CalendarClock, Circle } from "lucide-react";

// Identity is carried by icon + label as well as color, so color is never the only channel.
export const TYPE_STYLE: Record<string, { color: string; icon: typeof Circle; label: string }> = {
  Company: { color: "#2b6cb0", icon: Building2, label: "Company" },
  Person: { color: "#c2541b", icon: User, label: "Person" },
  BankAccount: { color: "#00876d", icon: Banknote, label: "Bank account" },
  FinancialInstitution: { color: "#a86f00", icon: Landmark, label: "Financial institution" },
  RiskDisclosure: { color: "#c2366f", icon: ShieldAlert, label: "Risk disclosure" },
  Filing: { color: "#6d5bd0", icon: FileText, label: "Filing" },
  CorporateEvent: { color: "#6d5bd0", icon: CalendarClock, label: "Corporate event" },
  Jurisdiction: { color: "#6b7280", icon: Flag, label: "Jurisdiction" },
  Address: { color: "#6b7280", icon: MapPin, label: "Address" },
};
export const typeStyle = (t: string) => TYPE_STYLE[t] ?? { color: "#6b7280", icon: Circle, label: t };

export function TypeIcon({ type, className = "size-3.5" }: { type: string; className?: string }) {
  const s = typeStyle(type);
  const I = s.icon;
  return <I className={className} style={{ color: s.color }} aria-label={s.label} />;
}
