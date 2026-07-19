const ROMAN_NUMERALS = new Set(["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]);

const SMALL_WORDS = new Set([
  "a",
  "as",
  "com",
  "da",
  "das",
  "de",
  "do",
  "dos",
  "e",
  "em",
  "na",
  "nas",
  "no",
  "nos",
  "para",
  "por",
]);

const SUBJECT_REPLACEMENTS: Array<[RegExp, string]> = [
  [/\bC(?:\s+)?LCULO\b/g, "CALCULO"],
  [/\bCALCULO\b/g, "Cálculo"],
  [/\bANAL(?:\s+)?TIC[AO]?\b/g, "Analítica"],
  [/\bGEOMETRIA\b/g, "Geometria"],
  [/\bVETORIAL\b/g, "Vetorial"],
  [/\bCOMPUTADORES\b/g, "Computadores"],
  [/\bSOCIEDADE\b/g, "Sociedade"],
  [/\bARQUITETURA\b/g, "Arquitetura"],
  [/\bFUNDAMENTOS\b/g, "Fundamentos"],
  [/\bSOCIO\b/g, "Socio"],
  [/\bHIST(?:\s+)?RICOS\b/g, "Históricos"],
  [/\bANTROPOFILOS(?:\s+)?FICOS\b/g, "Antropofilosóficos"],
  [/\bEDUCA(?:\s+)+O\b/g, "Educação"],
  [/\bEDUCAO\b/g, "Educação"],
  [/\bDA E\b/g, "da Educação"],
];

function titleCaseToken(token: string, index: number): string {
  if (!token) return token;
  if (ROMAN_NUMERALS.has(token.toUpperCase())) return token.toUpperCase();

  const lower = token.toLowerCase();
  if (index > 0 && SMALL_WORDS.has(lower)) return lower;

  return lower.charAt(0).toUpperCase() + lower.slice(1);
}

function applySubjectCorrections(value: string): string {
  return SUBJECT_REPLACEMENTS.reduce(
    (current, [pattern, replacement]) => current.replace(pattern, replacement),
    value
  );
}

export function formatSubjectName(value: string): string {
  const compact = (value || "")
    .replace(/\.[a-z0-9]+$/i, "")
    .replace(/[_-]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();

  if (!compact) return "Matéria sem nome";

  const corrected = applySubjectCorrections(compact.toUpperCase());
  return corrected
    .split(" ")
    .map((token, index) => (/[áéíóúãõç]/i.test(token) ? token : titleCaseToken(token, index)))
    .join(" ")
    .replace(/\bE\b/g, "e")
    .replace(/\bDa\b/g, "da")
    .replace(/\bDe\b/g, "de")
    .replace(/\bDo\b/g, "do");
}

export function toSubjectApiKey(value: string): string {
  return (value || "").trim().replace(/\s+/g, "_");
}

export function formatFileName(value: string): string {
  const raw = (value || "").trim();
  if (!raw) return "Arquivo sem nome";

  const parts = raw.split(/[\\/]/);
  const base = parts[parts.length - 1];
  const extensionMatch = base.match(/(\.[a-z0-9]+)$/i);
  const extension = extensionMatch?.[1]?.toLowerCase() || "";
  const nameWithoutExtension = extension ? base.slice(0, -extension.length) : base;

  const segments = nameWithoutExtension
    .split("/")
    .join(" ")
    .replace(/_/g, " ")
    .replace(/-/g, " ")
    .replace(/\s+/g, " ")
    .trim();

  const formatted = segments
    .split(" ")
    .filter(Boolean)
    .map((token, index) => {
      if (/^vol$/i.test(token)) return "Vol.";
      if (/^\d+$/.test(token)) return token;
      return titleCaseToken(token, index);
    })
    .join(" ");

  return `${formatted || "Arquivo"}${extension}`;
}
