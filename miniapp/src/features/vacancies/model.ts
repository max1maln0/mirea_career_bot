export const kinds = { internship: "Стажировка", job: "Работа" };
export const modes = { office: "Офис", remote: "Удалённо", hybrid: "Гибрид" };

type Listing = {
  id: string; title: string; company: string; city: string; kind: keyof typeof kinds;
  mode: keyof typeof modes; salary: string; description: string; url: string;
};

export type Vacancy = Listing & { version: number; published: boolean; archived: boolean };
export type PublishedVacancy = Listing & { publishedAt: string; version?: number };

export function matches(item: Listing, query: string) {
  if (!query.trim()) return true;
  const text = [item.title, item.company, item.city, item.description].join(" ").toLowerCase().replaceAll("ё", "е");
  return query.toLowerCase().replaceAll("ё", "е").trim().split(/\s+/).every(word => text.includes(word));
}
