type Tone = "green" | "red" | "slate" | "blue";

export function toneFor(value: string): Tone {
  const v = value.toLowerCase();
  if (["critical", "high", "high_risk", "block", "alert", "open"].includes(v)) return "red";
  if (["medium", "suspicious", "warn", "acknowledged", "investigating"].includes(v)) return "blue";
  if (["resolved", "allow", "normal", "closed", "contained"].includes(v)) return "green";
  return "slate";
}
