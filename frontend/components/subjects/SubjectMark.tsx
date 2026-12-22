import { Atom, Binary, Boxes, BrainCircuit, Calculator, CodeXml, Database, Orbit } from "lucide-react";
import { getSubjectArtwork } from "@/lib/subject-art";

const marks: Record<string, typeof Orbit> = {
  python: CodeXml, databases: Database, mathematics: Calculator, oop: Boxes,
  "machine-learning": BrainCircuit, algorithms: Binary, physics: Atom,
};

export function SubjectMark({ name }: { name: string }) {
  const art = getSubjectArtwork(name).split("/").pop()!.split(".")[0];
  const Icon = marks[art] ?? Orbit;
  return <span className={`subject-mark mark-${art}`} aria-hidden><Icon size={22} strokeWidth={1.8} /></span>;
}
