const SUBJECT_ARTWORK: Array<{ matches: RegExp; image: string }> = [
  { matches: /\b(dsa|data structures?|algorithms?)\b/i, image: "/visuals/subjects/algorithms.svg" },
  { matches: /\b(database|databases|sql|data systems?)\b/i, image: "/visuals/subjects/databases.svg" },
  { matches: /\b(oop|object[ -]?oriented)\b/i, image: "/visuals/subjects/oop.svg" },
  { matches: /\b(machine[ -]?learning|neural networks?|artificial intelligence|ai)\b/i, image: "/visuals/subjects/machine-learning.svg" },
  { matches: /\b(python|programming|coding|software development)\b/i, image: "/visuals/subjects/python.svg" },
  { matches: /\b(mathematics?|math|algebra|geometry|calculus|statistics)\b/i, image: "/visuals/subjects/mathematics.svg" },
  { matches: /\b(physics|astronomy|space science|scientific concepts?)\b/i, image: "/visuals/subjects/physics.svg" },
];

export function getSubjectArtwork(subjectName: string): string {
  return SUBJECT_ARTWORK.find(({ matches }) => matches.test(subjectName))?.image ?? "/visuals/subjects/learning-orbit.svg";
}
