import guide from "@contracts/directions.json";

const undergraduate: Record<string, string[]> = guide.undergraduate;
const masters: Record<string, string[]> = guide.masters;
const postgraduate = guide.postgraduate["Аспирантура"];
const all = new Set([...Object.values(undergraduate).flat(), ...Object.values(masters).flat(), ...postgraduate]);

export function studyLevel(course: string) {
  if (course === "Выпускник") return "graduate";
  if (!course) return "all";
  if (course === "Аспирантура") return "postgraduate";
  return course.startsWith("Магистратура") ? "masters" : "undergraduate";
}

export function programmes(institute: string, course: string) {
  if (!institute) return [];
  const level = studyLevel(course);
  if (level === "postgraduate") return postgraduate;
  const basic = undergraduate[institute] ?? [];
  const advanced = masters[institute] ?? [];
  if (level === "graduate") return [...basic, ...advanced, ...postgraduate];
  if (level === "all") return [...basic, ...advanced];
  return level === "masters" ? advanced : basic;
}

export function directionError(value: string, institute: string, course: string) {
  if (!value) return "Выбери направление обучения.";
  const match = value.match(/^(\d{2}\.\d{2}\.\d{2}|\d\.\d{1,2}\.\d{1,2})(?: |$)/);
  const title = value.slice(match?.[0].length ?? 0);
  if (value.length > 160 || (title && (!/^\p{L}[\p{L}\p{N} .,:()«»&/+-]*$/u.test(title)
      || (title.match(/\p{L}/gu)?.length ?? 0) < 3))) {
    return "Укажи код или полное название направления.";
  }
  const choices = programmes(institute, course);
  if (!choices.length || choices.includes(value)) return;
  const name = title.toLowerCase();
  let known = false;
  for (const label of all) {
    const sameName = label.slice(label.indexOf(" ") + 1).toLowerCase() === name;
    if (match ? !label.startsWith(match[1] + " ") : !sameName) continue;
    known = true;
    if (choices.includes(label) && (!title || sameName)) return;
  }
  if (known) return "Проверь институт и курс или выбери направление из списка.";
}
