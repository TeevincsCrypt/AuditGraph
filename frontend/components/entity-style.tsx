import { Banknote, Building2, Landmark, FileText, Flag, MapPin, ShieldAlert, User, CalendarClock, Circle } from "lucide-react";

// Identity is carried by icon + label as well as color, so color is never the only channel.
export const TYPE_STYLE: Record<string, { color: string; icon: typeof Circle; label: string }> = {
  Company: { color: "#338ced", icon: Building2, label: "Company" },
  Person: { color: "#e76624", icon: User, label: "Person" },
  BankAccount: { color: "#00a888", icon: Banknote, label: "Bank account" },
  FinancialInstitution: { color: "#d28e05", icon: Landmark, label: "Financial institution" },
  RiskDisclosure: { color: "#e24d8b", icon: ShieldAlert, label: "Risk disclosure" },
  Filing: { color: "#9887ef", icon: FileText, label: "Filing" },
  CorporateEvent: { color: "#9887ef", icon: CalendarClock, label: "Corporate event" },
  Jurisdiction: { color: "#7d8590", icon: Flag, label: "Jurisdiction" },
  Address: { color: "#7d8590", icon: MapPin, label: "Address" },
};
export const typeStyle = (t: string) => TYPE_STYLE[t] ?? { color: "#7d8590", icon: Circle, label: t };

export function TypeIcon({ type, className = "size-3.5" }: { type: string; className?: string }) {
  const s = typeStyle(type);
  const I = s.icon;
  return <I className={className} style={{ color: s.color }} aria-label={s.label} />;
}
