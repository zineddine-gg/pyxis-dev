export type Severity = "Low" | "Medium" | "High" | "Critical";

export type Warning = {
  id: number;
  title: string;
  description: string;
  severity: Severity;
  verification: "verified" | "unverified";
  location: string;
  issuedAt: string;
  source: string;
  /** Position connue (territoire du plan ou de l'alerte) ; sinon déduite du nom du lieu. */
  position?: [number, number];
};
